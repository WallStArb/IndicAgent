#!/usr/bin/env python3
"""Split Feed Auditor: oneshot canary for splits Massive lists that ``corporate_action`` lacks
(todo 649, merged into 650).

Massive day files are unadjusted, so every split of a fed name needs a row. This job reads the
newest split capture on disk, maps each record with an execution date from
``infra.split_feed_auditor.earliest_ex_date`` to yesterday onto the name that held the ticker, and
judges it. There is no lookback: a split stays listed until a row exists.

- recorded: a current market split row of the same factor dated the last session before the
  ex-date (the one rule, ops_massive_split_gap.match_rows). Nothing to do.
- misdated: such a row only near that session (the Alpaca seam rows are). Warns for an active name.
- duplicate: a second row of the factor near a split already held; both divide the same prices.
  Fails the job for an active name.
- pending: active name, ex-date within `row_grace_days`. Warns, exits 0.
- overdue: active name, past the grace. Fails the job.
- review: active name, a ratio no board declares and not on the spin-off list. Warns; record it as
  a split or add it to config/corporate_actions/spin_off_exclusions.csv.
- held: an inactive mapped name. Listed in a file that is not for apply before the forward feed's
  part C; exits 0.
- held_member: the same, for a name in the newest built universe month, including a member whose
  ticker no span covers. Logged as a warning, exits 0.
- spin_off: on the operator's list. Never a split row.
- unmapped: no span held the ticker on the date. Those whose ticker is an instrument's are listed.
- unspanned_active: an unmapped ticker that is an active name's (the symbol before any `~`), so
  the name is fed and no span says whose split this is. Fails the job.

A capture that is missing, partial, truncated, empty or older than `max_capture_age_days` fails the job; it never
reads as "no splits". The job never writes `corporate_action`: it writes candidate files in the
`calendar_market` row format, and the witness, the review and the apply stay manual. Factor is
`split_to / split_from`.

Usage:
    python services/split_feed_auditor.py
    python services/split_feed_auditor.py --dry-run --out DIR   # no metrics
"""

from __future__ import annotations

import argparse
import csv
import sys
import time
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
import structlog

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from scripts.infrastructure.massive import massive_reference_capture as rc
from scripts.ops.bars import ops_massive_split_gap as split_gap
from services.batch_support.db import load_config_service_sync
from src.config.settings import Settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars.archive_end import resolve_archive_end
from src.intelligence.bars.corporate_actions import SplitRatioRule
from src.intelligence.bars.massive_splits import (
    ODD_RATIO,
    SPIN_OFF,
    MappedSplit,
    VendorSplitRecord,
    is_spin_off,
    map_splits,
    parse_record,
    split_kind,
)
from src.observability.metrics import JOB_COMPLETED_TOTAL, flush_and_shutdown_metrics, point_gauge
from src.observability.otel import OTelInitError, init_otel_providers

setup_service_logging("logs/split_feed_auditor.log")

_logger = structlog.get_logger(__name__)

_JOB = "split-feed-auditor"
SPLIT_FEED_SPLITS = point_gauge(
    "split_feed_auditor_splits",
    "Split records by class from a successful judge of split_feed_auditor: recorded, pending, "
    "overdue (fails the run), review, held (inactive names), held_member, spin_off, unmapped, "
    "misdated, duplicate (fails the run for an active name), unspanned_active (fails the run). A run that fails before judging sets nothing; liveness and failures are "
    "job_completed_total{job_name=split-feed-auditor}",
)
_REFERENCE_ROOT = project_root / "data" / "massive" / "reference"
_SPIN_OFFS = project_root / "config" / "corporate_actions" / "spin_off_exclusions.csv"
_CANDIDATE_DIR = project_root / "logs" / "split_candidates"
_CANDIDATE_COLUMNS = (
    "symbol",
    "effective_date",
    "factor",
    "unadjusted_routes",
    "calendar_adjusted_step",
    "reason",
    "evidence",
)

_KEY_RECORD_LOOKBACK = "infra.split_feed_auditor.record_lookback_days"
_KEY_GRACE = "infra.split_feed_auditor.row_grace_days"
_KEY_EARLIEST = "infra.split_feed_auditor.earliest_ex_date"
_KEY_MAX_AGE = "infra.split_feed_auditor.max_capture_age_days"

_INSTRUMENTS_SQL = (
    "SELECT symbol, is_active FROM instruments WHERE contract_details->>'asset_class' = 'equity'"
)
_MEMBERS_SQL = """
    SELECT symbol FROM universe_membership
    WHERE as_of = (SELECT max(as_of) FROM universe_membership_build)
"""
_SPANS_SQL = (
    "SELECT symbol, ticker, valid_from, valid_to FROM ticker_event "
    "WHERE vendor = 'massive' AND retired_at IS NULL"
)
_LISTING_END_SQL = """
    SELECT symbol, last_session FROM listing_end l
    WHERE NOT EXISTS (SELECT 1 FROM listing_end s WHERE s.supersedes = l.listing_end_id)
"""
_HAS_MASSIVE_SQL = """
    SELECT EXISTS (
        SELECT 1 FROM ohlcv_raw
        WHERE symbol = %s AND timeframe = '1d' AND vendor = 'massive'
          AND (timestamp AT TIME ZONE 'America/New_York')::date < %s
    )
"""


class AuditError(RuntimeError):
    """An input is too old or unusable to judge."""


@dataclass(frozen=True)
class Judgement:
    recorded: list[MappedSplit]
    pending: list[MappedSplit]
    overdue: list[MappedSplit]
    review: list[MappedSplit]
    held: list[MappedSplit]
    held_member: list[MappedSplit]
    spin_off: list[MappedSplit]
    misdated: list[MappedSplit]
    duplicate: list[MappedSplit]
    duplicate_active: list[MappedSplit]
    misdated_active: list[MappedSplit]
    unmapped: list[VendorSplitRecord]
    unmapped_named: list[VendorSplitRecord]
    unspanned_active: list[VendorSplitRecord]
    unspanned_member: list[VendorSplitRecord]

    @property
    def failed(self) -> bool:
        return bool(self.overdue or self.unspanned_active or self.duplicate_active)

    @property
    def warns(self) -> bool:
        return bool(self.pending or self.review or self.misdated_active)

    def counts(self) -> dict[str, int]:
        """Records per class, the one source of the judged log line and the gauge (todo 683)."""
        return {
            "recorded": len(self.recorded),
            "pending": len(self.pending),
            "overdue": len(self.overdue),
            "review": len(self.review),
            "held": len(self.held),
            "held_member": len(self.held_member) + len(self.unspanned_member),
            "spin_off": len(self.spin_off),
            "misdated": len(self.misdated),
            "duplicate": len(self.duplicate),
            "unmapped": len(self.unmapped),
            "unspanned_active": len(self.unspanned_active),
        }


def judge_splits(
    splits: list[MappedSplit],
    unmapped: list[VendorSplitRecord],
    instruments: dict[str, bool],
    members: set[str],
    recorded: dict[str, list[tuple[date, float]]],
    today: date,
    *,
    rule: SplitRatioRule,
    spin_offs: set[tuple[str, date]],
    window_start: date,
    record_lookback_days: int,
    row_grace_days: int,
) -> Judgement:
    """Classify the records from `window_start` on. Pure: the caller loads every input. Earlier
    records down to the lookback are matched too, so they take their own rows first."""
    floor = window_start - timedelta(days=record_lookback_days)
    unique = {
        (s.symbol, s.record.execution_date, round(s.record.factor, 6)): s
        for s in sorted(splits, key=lambda s: (s.record.execution_date, s.symbol))
        if s.record.execution_date >= floor
    }
    matched = split_gap.match_rows(
        [(s, s.symbol, s.record.execution_date, s.record.factor) for s in unique.values()],
        recorded,
    )
    out = Judgement([], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
    not_held = {id(s) for s, *_, status, _stored in matched if status != split_gap.DUPLICATE}
    out.recorded.extend(
        s
        for s in unique.values()
        if id(s) not in not_held and s.record.execution_date >= window_start
    )
    missing = []
    for split, symbol, day, _factor, status, _stored in matched:
        if day < window_start:
            continue
        active = instruments.get(symbol, False)
        if status == split_gap.UNRECORDED:
            missing.append(split)
        elif status == split_gap.MISDATED:
            out.misdated.append(split)
            if active:
                out.misdated_active.append(split)
        else:
            out.duplicate.append(split)
            if active:
                out.duplicate_active.append(split)
    for split in missing:
        day = split.record.execution_date
        kind = split_kind(split, rule, spin_offs)
        if kind == SPIN_OFF:
            out.spin_off.append(split)
        elif not instruments.get(split.symbol, False):
            (out.held_member if split.symbol in members else out.held).append(split)
        elif kind == ODD_RATIO:
            out.review.append(split)
        elif (today - day).days > row_grace_days:
            out.overdue.append(split)
        else:
            out.pending.append(split)

    named: dict[str, list[str]] = {}
    for symbol in instruments:
        named.setdefault(symbol.split("~")[0], []).append(symbol)
    for record in unmapped:
        if record.execution_date < window_start:
            continue
        out.unmapped.append(record)
        holders = named.get(record.ticker, [])
        if not holders:
            continue
        out.unmapped_named.append(record)
        listed = [s for s in holders if not is_spin_off(s, record.execution_date, spin_offs)]
        if any(instruments[s] for s in listed):
            out.unspanned_active.append(record)
        elif any(s in members for s in listed):
            out.unspanned_member.append(record)
    return out


def check_capture_age(captured_on: date, today: date, max_age_days: int) -> None:
    age = (today - captured_on).days
    if age > max_age_days:
        raise AuditError(
            f"newest split capture is {captured_on} ({age} days old, limit {max_age_days}): "
            "capture the splits before judging"
        )


def candidate_rows(
    splits: list[MappedSplit],
    fed: Collection[tuple[str, date]],
    archive_end: date,
    note: str = "",
    odd: Collection[MappedSplit] = (),
) -> list[dict[str, str]]:
    """Rows in the calendar_market format, dated the last session before the ex-date (the gap
    script's rule). Blank, with the route blank, when the name has no Massive 1d bar before it
    (``fed``). The witness and the level step are left to the reviewer."""
    rows = []
    for split in splits:
        record = split.record
        day = record.execution_date
        session = split_gap.last_session_before(day) if (split.symbol, day) in fed else None
        if session is None:
            basis = "no stored massive 1d session: route unknown"
        else:
            basis = "effective date is the last session before the ex-date"
            if session >= archive_end:
                basis += (
                    f"; canonical is Alpaca from {archive_end}: its old-scale bars through this "
                    "date need an alpaca/sip_rth route row of their own (as SITM, todo 649)"
                )
        rows.append(
            {
                "symbol": split.symbol,
                "effective_date": session.isoformat() if session else "",
                "factor": f"{record.factor:.12g}",
                "unadjusted_routes": "massive/sip_flat" if session else "",
                "calendar_adjusted_step": "",
                "reason": (
                    f"{record.split_from:g}-to-{record.split_to:g} "
                    f"{record.adjustment_type or 'split'} per the Massive split capture, ex-date "
                    f"{day.isoformat()}"
                ),
                "evidence": note
                + ("RATIO NO BOARD DECLARES, possibly a spin-off; " if split in odd else "")
                + "vendor list only, witness and level check pending; "
                + basis,
            }
        )
    return rows


def write_candidates(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=_CANDIDATE_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def read_spin_offs(path: Path) -> set[tuple[str, date]]:
    with path.open(newline="") as handle:
        return {(r["symbol"], date.fromisoformat(r["date"])) for r in csv.DictReader(handle)}


def newest_splits(reference_root: Path, since: date) -> tuple[date, list[VendorSplitRecord]]:
    """(capture date, records from ``since``) of the newest split capture, through the capture
    tool's loader: a partial, truncated or empty list raises."""
    captured_on = rc.newest_list_capture(reference_root, "splits").fetched_on
    rows = split_gap.captured_splits(reference_root, since)
    return captured_on, [parse_record(row) for row in rows]


def _fed(cur: psycopg.Cursor, splits: list[MappedSplit]) -> set[tuple[str, date]]:
    out = set()
    for split in splits:
        day = split.record.execution_date
        cur.execute(_HAS_MASSIVE_SQL, (split.symbol, day))
        if cur.fetchone()[0]:
            out.add((split.symbol, day))
    return out


def _describe(splits: list[MappedSplit]) -> list[str]:
    return [
        f"{s.symbol} {s.record.execution_date.isoformat()} factor {s.record.factor:g}"
        for s in splits
    ]


def _describe_records(records: list[VendorSplitRecord]) -> list[str]:
    return [f"{r.ticker} {r.execution_date.isoformat()} factor {r.factor:g}" for r in records]


def report_counts(judgement: Judgement) -> None:
    """The judged log line and one class gauge point per class, from the same counts."""
    counts = judgement.counts()
    _logger.info("split_feed_auditor.judged", **{f"n_{k}": v for k, v in counts.items()})
    for split_class, n in counts.items():
        SPLIT_FEED_SPLITS.set(n, {"class": split_class})


def audit(conn: psycopg.Connection, reference_root: Path, out_dir: Path, today: date) -> Judgement:
    """Read the inputs, judge, and write the candidate files under ``out_dir``."""
    cfg = load_config_service_sync(conn)
    record_lookback = int(cfg.get_sync(_KEY_RECORD_LOOKBACK, 7))
    grace = int(cfg.get_sync(_KEY_GRACE, 2))
    max_age = int(cfg.get_sync(_KEY_MAX_AGE, 3))
    start = date.fromisoformat(str(cfg.get_sync(_KEY_EARLIEST, "2026-11-16")))
    rule = SplitRatioRule(
        max_numerator=int(cfg.get_sync("infra.backfill.split_ratio_max_numerator", 1000)),
        max_denominator=int(cfg.get_sync("infra.backfill.split_ratio_max_denominator", 4)),
        rel_tol=float(cfg.get_sync("infra.backfill.split_ratio_rel_tol", 0.002)),
    )

    floor = start - timedelta(days=record_lookback)
    captured_on, records = newest_splits(reference_root, floor)
    check_capture_age(captured_on, today, max_age)
    _logger.info(
        "split_feed_auditor.capture_read",
        captured_on=str(captured_on),
        n_splits=len(records),
        start=str(start),
    )
    window = [r for r in records if r.execution_date < today]

    with conn.cursor() as cur:
        cur.execute(_SPANS_SQL)
        spans = cur.fetchall()
        cur.execute(_LISTING_END_SQL)
        last_sessions = dict(cur.fetchall())
        cur.execute(_INSTRUMENTS_SQL)
        instruments = dict(cur.fetchall())
        cur.execute(_MEMBERS_SQL)
        members = {r[0] for r in cur.fetchall()}
        recorded = split_gap.market_split_rows(conn)

        mapped, unmapped = map_splits(window, spans, last_sessions)
        judgement = judge_splits(
            mapped,
            unmapped,
            instruments,
            members,
            recorded,
            today,
            rule=rule,
            spin_offs=read_spin_offs(_SPIN_OFFS),
            window_start=start,
            record_lookback_days=record_lookback,
            row_grace_days=grace,
        )
        proposed = judgement.pending + judgement.overdue + judgement.review
        held_names = judgement.held_member + judgement.held
        fed = _fed(cur, proposed + held_names)

    for name, splits, note in (
        ("split_candidates", proposed, ""),
        ("split_held_part_c", held_names, "NOT FOR APPLY BEFORE PART C; "),
    ):
        if splits:
            path = out_dir / f"{name}_{today.isoformat()}.csv"
            odd = [s for s in splits if split_kind(s, rule, set()) == ODD_RATIO]
            write_candidates(path, candidate_rows(splits, fed, resolve_archive_end(), note, odd))
            _logger.info("split_feed_auditor.file_written", path=str(path), rows=len(splits))
    return judgement


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Judge Massive's split list")
    parser.add_argument("--dry-run", action="store_true", help="no metrics, no job counter")
    parser.add_argument("--reference-root", type=Path, default=_REFERENCE_ROOT)
    parser.add_argument("--out", type=Path, default=_CANDIDATE_DIR)
    args = parser.parse_args(argv)
    if not args.dry_run:
        try:
            init_otel_providers(service_name=_JOB)
        except OTelInitError as error:
            _logger.warning("split_feed_auditor.otel_init_failed", error=str(error))

    t0 = time.monotonic()
    status = "success"
    exit_code = 0
    conn = None
    try:
        settings = Settings()
        conn = psycopg.connect(
            settings.database_url, options="-c idle_in_transaction_session_timeout=0"
        )
        conn.autocommit = True
        judgement = audit(conn, args.reference_root, args.out, datetime.now(UTC).date())
        if args.dry_run:
            _logger.info("split_feed_auditor.judged", **judgement.counts())
        else:
            report_counts(judgement)
        if judgement.unmapped_named:
            _logger.info(
                "split_feed_auditor.unmapped_instruments",
                records=_describe_records(judgement.unmapped_named),
            )
        if judgement.held_member or judgement.unspanned_member:
            _logger.warning(
                "split_feed_auditor.held_members",
                held_member=_describe(judgement.held_member),
                unspanned_member=_describe_records(judgement.unspanned_member),
            )
        if judgement.warns:
            _logger.warning(
                "split_feed_auditor.candidates",
                pending=_describe(judgement.pending),
                review=_describe(judgement.review),
                note="active names without a corporate_action row; witness, then apply by hand "
                "or add a spin-off to the exclusions. This job never writes corporate_action.",
            )
            status = "candidates"
        if judgement.misdated or judgement.duplicate:
            _logger.warning(
                "split_feed_auditor.misdated_rows",
                misdated=_describe(judgement.misdated),
                duplicate=_describe(judgement.duplicate),
            )
        if judgement.failed:
            _logger.error(
                "split_feed_auditor.gap_found",
                overdue=_describe(judgement.overdue),
                unspanned_active=_describe_records(judgement.unspanned_active),
                duplicate_active=_describe(judgement.duplicate_active),
                note="active-name splits past the grace days with no corporate_action row, or "
                "on an active name no span covers",
            )
            status = "gap_found"
            exit_code = 1
        _logger.info(
            "split_feed_auditor.complete", elapsed_s=round(time.monotonic() - t0, 2), status=status
        )
    except Exception as error:
        _logger.error("split_feed_auditor.run_failed", error=str(error), exc_info=True)
        status = "failure"
        exit_code = 1
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        if not args.dry_run:
            JOB_COMPLETED_TOTAL.add(1, {"job": _JOB, "status": status})
            flush_and_shutdown_metrics()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Split Feed Auditor: oneshot canary for splits Massive lists that ``corporate_action`` lacks
(todo 649, merged into 650).

Massive day files are unadjusted, so every split of a fed name needs a row. This job reads the
newest split capture on disk, maps each record with an execution date from
``infra.split_feed_auditor.earliest_ex_date`` to yesterday onto the name that held the ticker, and
judges it. There is no lookback: a split stays listed until a row exists.

- recorded: a current `corporate_action` split row on the name with the same factor, dated within
  `record_lookback_days` of the window. Nothing to do.
- pending: active name, ex-date within `row_grace_days`. Warns, exits 0.
- overdue: active name, past the grace. Fails the job.
- review: active name, a ratio no board declares and not on the spin-off list. Warns; record it as
  a split or add it to config/corporate_actions/spin_off_exclusions.csv.
- held: an inactive mapped name. Listed in a file that is not for apply before the forward feed's
  part C; exits 0.
- spin_off: on the operator's list. Never a split row.
- unmapped: no span held the ticker on the date.

A capture that is missing, partial or older than `max_capture_age_days` fails the job; it never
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
import math
import sys
import time
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg
import structlog

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from services.batch_support.db import load_config_service_sync
from src.config.settings import Settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars.archive_end import resolve_archive_end
from src.intelligence.bars.corporate_actions import SplitRatioRule
from src.intelligence.bars.massive_splits import (
    ODD_RATIO,
    SPIN_OFF,
    MappedSplit,
    load_split_capture,
    map_splits,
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
    "overdue (fails the run), review, held (inactive names), spin_off, unmapped. A run that fails "
    "before judging sets nothing; liveness and failures are "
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
_KEY_REL_TOL = "infra.split_feed_auditor.factor_rel_tol"
_KEY_MAX_AGE = "infra.split_feed_auditor.max_capture_age_days"

_ACTIVE_SQL = "SELECT symbol FROM instruments WHERE is_active"
_SPANS_SQL = (
    "SELECT symbol, ticker, valid_from, valid_to FROM ticker_event "
    "WHERE vendor = 'massive' AND retired_at IS NULL"
)
_LISTING_END_SQL = """
    SELECT symbol, last_session FROM listing_end l
    WHERE NOT EXISTS (SELECT 1 FROM listing_end s WHERE s.supersedes = l.listing_end_id)
"""
_RECORDED_SQL = """
    SELECT symbol, factor, effective_date
    FROM corporate_action_current
    WHERE action_type IN ('split', 'reverse_split')
"""
# The last session still on the old scale: the last stored Massive 1d session before the ex-date,
# bounded at the archive end while canonical takes Massive no further (drop the bound at part C).
_LAST_OLD_SCALE_SQL = """
    SELECT max((timestamp AT TIME ZONE 'America/New_York')::date)
    FROM ohlcv_raw
    WHERE symbol = %s AND timeframe = '1d' AND vendor = 'massive'
      AND (timestamp AT TIME ZONE 'America/New_York')::date < %s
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
    spin_off: list[MappedSplit]
    n_unmapped: int

    @property
    def failed(self) -> bool:
        return bool(self.overdue)

    @property
    def warns(self) -> bool:
        return bool(self.pending or self.review)

    def counts(self) -> dict[str, int]:
        """Records per class, the one source of the judged log line and the gauge (todo 683)."""
        return {
            "recorded": len(self.recorded),
            "pending": len(self.pending),
            "overdue": len(self.overdue),
            "review": len(self.review),
            "held": len(self.held),
            "spin_off": len(self.spin_off),
            "unmapped": self.n_unmapped,
        }


def judge_splits(
    splits: list[MappedSplit],
    n_unmapped: int,
    active: set[str],
    recorded: dict[str, list[tuple[date, float]]],
    today: date,
    *,
    rule: SplitRatioRule,
    spin_offs: set[tuple[str, date]],
    window_start: date,
    record_lookback_days: int,
    row_grace_days: int,
    rel_tol: float,
) -> Judgement:
    """Classify each mapped record. Pure: the caller loads every input."""
    out = Judgement([], [], [], [], [], [], n_unmapped)
    floor = window_start - timedelta(days=record_lookback_days)
    for split in splits:
        day, factor = split.record.execution_date, split.record.factor
        ceiling = day + timedelta(days=record_lookback_days)
        if any(
            floor <= effective <= ceiling and math.isclose(have, factor, rel_tol=rel_tol)
            for effective, have in recorded.get(split.symbol, ())
        ):
            out.recorded.append(split)
            continue
        kind = split_kind(split, rule, spin_offs)
        if kind == SPIN_OFF:
            out.spin_off.append(split)
        elif split.symbol not in active:
            out.held.append(split)
        elif kind == ODD_RATIO:
            out.review.append(split)
        elif (today - day).days > row_grace_days:
            out.overdue.append(split)
        else:
            out.pending.append(split)
    return out


def check_capture_age(captured_on: date, today: date, max_age_days: int) -> None:
    age = (today - captured_on).days
    if age > max_age_days:
        raise AuditError(
            f"newest split capture is {captured_on} ({age} days old, limit {max_age_days}): "
            "capture the splits before judging"
        )


def candidate_rows(
    splits: list[MappedSplit], last_old_scale: dict[tuple[str, date], date | None], note: str = ""
) -> list[dict[str, str]]:
    """Rows in the calendar_market format. The effective date is the last stored Massive 1d session
    before the ex-date (blank, with the route blank, when the name has none); the witness and the
    level step are left to the reviewer."""
    rows = []
    for split in splits:
        record = split.record
        session = last_old_scale.get((split.symbol, record.execution_date))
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
                    f"{record.execution_date.isoformat()}"
                ),
                "evidence": note
                + "vendor list only, witness and level check pending; "
                + (
                    "effective date is the last stored massive/sip_flat 1d session before the "
                    "ex-date"
                    if session
                    else "no stored massive 1d session: route unknown"
                ),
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


def _last_old_scale(
    cur: psycopg.Cursor, splits: list[MappedSplit], archive_end: date
) -> dict[tuple[str, date], date | None]:
    out: dict[tuple[str, date], date | None] = {}
    for split in splits:
        day = split.record.execution_date
        cur.execute(_LAST_OLD_SCALE_SQL, (split.symbol, min(day, archive_end)))
        out[(split.symbol, day)] = cur.fetchone()[0]
    return out


def _describe(splits: list[MappedSplit]) -> list[str]:
    return [
        f"{s.symbol} {s.record.execution_date.isoformat()} factor {s.record.factor:g}"
        for s in splits
    ]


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
    rel_tol = float(cfg.get_sync(_KEY_REL_TOL, 0.02))
    max_age = int(cfg.get_sync(_KEY_MAX_AGE, 3))
    start = date.fromisoformat(str(cfg.get_sync(_KEY_EARLIEST, "2026-11-16")))
    rule = SplitRatioRule(
        max_numerator=int(cfg.get_sync("infra.backfill.split_ratio_max_numerator", 1000)),
        max_denominator=int(cfg.get_sync("infra.backfill.split_ratio_max_denominator", 4)),
        rel_tol=float(cfg.get_sync("infra.backfill.split_ratio_rel_tol", 0.002)),
    )

    capture = load_split_capture(reference_root)
    check_capture_age(capture.captured_on, today, max_age)
    _logger.info(
        "split_feed_auditor.capture_read",
        manifest=capture.manifest,
        captured_on=str(capture.captured_on),
        n_splits=len(capture.splits),
        start=str(start),
    )
    window = [r for r in capture.splits if start <= r.execution_date < today]

    with conn.cursor() as cur:
        cur.execute(_SPANS_SQL)
        spans = cur.fetchall()
        cur.execute(_LISTING_END_SQL)
        last_sessions = dict(cur.fetchall())
        cur.execute(_ACTIVE_SQL)
        active = {r[0] for r in cur.fetchall()}
        cur.execute(_RECORDED_SQL)
        recorded: dict[str, list[tuple[date, float]]] = {}
        for symbol, factor, effective in cur.fetchall():
            recorded.setdefault(symbol, []).append((effective, float(factor)))

        mapped, unmapped = map_splits(window, spans, last_sessions)
        judgement = judge_splits(
            mapped,
            len(unmapped),
            active,
            recorded,
            today,
            rule=rule,
            spin_offs=read_spin_offs(_SPIN_OFFS),
            window_start=start,
            record_lookback_days=record_lookback,
            row_grace_days=grace,
            rel_tol=rel_tol,
        )
        proposed = judgement.pending + judgement.overdue + judgement.review
        last_old = _last_old_scale(cur, proposed + judgement.held, resolve_archive_end())

    for name, splits, note in (
        ("split_candidates", proposed, ""),
        ("split_held_part_c", judgement.held, "NOT FOR APPLY BEFORE PART C; "),
    ):
        if splits:
            path = out_dir / f"{name}_{today.isoformat()}.csv"
            write_candidates(path, candidate_rows(splits, last_old, note))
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
        if judgement.warns:
            _logger.warning(
                "split_feed_auditor.candidates",
                pending=_describe(judgement.pending),
                review=_describe(judgement.review),
                note="active names without a corporate_action row; witness, then apply by hand "
                "or add a spin-off to the exclusions. This job never writes corporate_action.",
            )
            status = "candidates"
        if judgement.failed:
            _logger.error(
                "split_feed_auditor.gap_found",
                overdue=_describe(judgement.overdue),
                note="active-name splits past the grace days with no corporate_action row",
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

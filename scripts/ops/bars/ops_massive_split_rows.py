"""Turn an ops_massive_split_gap CSV into the rows file of ops_split_calendar_audit --apply-massive
(todo 650 T5). Read only: it writes three CSVs and never the database.

``--apply-massive`` is the writer because it never reads canonical, so it takes a split whose
new-scale bars are only in Massive raw. ``--apply-rows`` cannot: its Massive route re-judges the
stored canonical step (``_judge_massive_row``), which does not exist before the switch.

  proposed_rows.csv  unrecorded splits a stored splits page lists and the Massive day files (or the
                     witnessed list) confirm, in PROPOSED_COLUMNS
  blocked.csv        every other unrecorded split, with its reason
  misdated.csv       the misdated and duplicate rows with the current action(s) on their
                     recorded date (never proposed again here)

Evidence is never filled in: a split no page in reference_raw lists is blocked until a newer splits
capture is loaded (services/reference_raw_writer.py), and an odd ratio needs a line in
split_gap_witnessed.csv. Every gap split executes after alpha.validation.oos_start, whose prices
ops_split_record_gap never reads, so the two closes around a split are read only under
``--read-tape``, which needs the owner's recorded ruling and a ledger disclosure; without it those
rows are blocked as ``tape_not_read``. A split no page served on or after its execution date is
``announced`` and blocked before any close is read (split_reconciliation.reconcile's rule): it
waits for a newer splits capture. A current split row within ``record_window_days`` blocks too,
since a second row could adjust history twice.

    python -m scripts.ops.bars.ops_massive_split_rows --gap split_gap.csv --out-dir DIR [--read-tape]
"""

from __future__ import annotations

import argparse
import math
import sys
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from types import MappingProxyType, SimpleNamespace
from typing import Any

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

import psycopg  # noqa: E402

from scripts.ops.bars import ops_massive_split_audit as audit  # noqa: E402
from scripts.ops.bars import ops_massive_split_gap as split_gap  # noqa: E402
from scripts.ops.bars import ops_split_calendar_audit as writer  # noqa: E402
from scripts.ops.bars import ops_split_record_gap as record_gap  # noqa: E402
from src.config.apr_read import read_apr  # noqa: E402
from src.config.settings import Settings  # noqa: E402
from src.intelligence.bars import split_record_gap as gap  # noqa: E402
from src.intelligence.bars.corporate_actions import (  # noqa: E402
    SplitRatioRule,
    recognised_split_ratio,
)
from src.intelligence.bars.massive_flat import read_day_file  # noqa: E402
from src.intelligence.bars.sessions import nyse_sessions  # noqa: E402
from src.intelligence.bars.split_reconciliation import (  # noqa: E402
    VendorSplit,
    merge_split_families,
)

DEFAULT_DAY_FILES = _PROJECT_ROOT / "data/massive/files/day_aggs_v1"
ATTRIBUTION = "ticker_event_span"  # ops_massive_split_gap's own attribution of ticker to symbol
BLOCKED_COLUMNS = (*split_gap.FIELDS, "reason")
MISDATED_COLUMNS = (*split_gap.FIELDS, "action_id", "inferred_by", "effective_date", "route")

Closes = Callable[[str, date], "tuple[tuple[date, float] | None, tuple[date, float] | None]"]


class DayFileCloses:
    """(last close before, first close on or after) an execution date from the Massive day files,
    looking no further than ``reach`` calendar days either side."""

    def __init__(self, root: Path, reach: int) -> None:
        self._files = {date.fromisoformat(p.name[:10]): p for p in root.rglob("*.csv.gz")}
        if not self._files:  # every split would read as no_bar
            raise ValueError(f"no day files under {root}")
        self._reach = timedelta(days=reach)
        self._read: dict[date, dict[str, float]] = {}

    def _day(self, day: date) -> dict[str, float]:
        if day not in self._read:
            bars = read_day_file(self._files[day])
            self._read[day] = {
                str(bars.tickers[i]): float(c)
                for i, c in zip(bars.ticker_index, bars.close, strict=True)
            }
        return self._read[day]

    def _first(self, ticker: str, days: Sequence[date]) -> tuple[date, float] | None:
        for day in days:
            if day in self._files and ticker in self._day(day):
                return day, self._day(day)[ticker]
        return None

    def __call__(
        self, ticker: str, execution: date
    ) -> tuple[tuple[date, float] | None, tuple[date, float] | None]:
        before = sorted(nyse_sessions(execution - self._reach, execution - timedelta(days=1)))
        after = sorted(nyse_sessions(execution, execution + self._reach))
        return self._first(ticker, before[::-1]), self._first(ticker, after)


def vendor_match(row: Mapping[str, str], splits: Sequence[VendorSplit]) -> VendorSplit | str:
    """The one stored vendor split of a gap row (ticker, execution date, factor), or why not."""
    execution, factor = date.fromisoformat(row["execution_date"]), float(row["factor"])
    found = [
        s
        for s in splits
        if s.execution_date == execution
        and row["ticker"] in (s.v3_ticker, s.bulk_ticker)
        and math.isclose(s.factor, factor, rel_tol=1e-6)
    ]
    if len(found) == 1:
        return found[0]
    return "no_stored_reference_page" if not found else "several_stored_events"


def build(
    rows: Sequence[Mapping[str, str]],
    splits: Sequence[VendorSplit],
    served_at: Mapping[str, datetime],
    closes: Closes | None,
    *,
    params: gap.GapParams,
    rule: SplitRatioRule,
    witnessed: Mapping[tuple[str, date], float],
    dispositions: Collection[tuple[str, date]] = (),
    spin_offs: Collection[tuple[str, date]] = (),
    recorded: Mapping[str, Sequence[date]] = MappingProxyType({}),
    issuer: Collection[tuple[str, date]] = (),
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(proposed lines, blocked rows) over the unrecorded gap rows; the branches are
    ops_split_record_gap.proposed_rows' on the unadjusted tape."""
    proposed: list[dict[str, Any]] = []
    blocked: list[dict[str, Any]] = []
    for row in rows:
        if row["status"] != split_gap.UNRECORDED:
            continue
        symbol, execution = row["symbol"], date.fromisoformat(row["execution_date"])

        def refuse(reason: str, row: Mapping[str, str] = row) -> None:
            blocked.append({**row, "reason": reason})

        if (symbol, execution) in dispositions:
            refuse("dispositioned")
            continue
        if writer.listed_spin_off(symbol, execution, spin_offs):
            refuse("listed_spin_off")
            continue
        if gap.has_record(recorded.get(symbol, ()), execution, params):
            refuse("recorded_nearby")
            continue
        vendor = vendor_match(row, splits)
        if isinstance(vendor, str):
            refuse(vendor)
            continue
        served = max(served_at[e].astimezone(audit.SESSION_ZONE).date() for e in vendor.evidence)
        if execution > served:
            refuse("announced")
            continue
        seen = witnessed.get((symbol, execution))
        named = seen is not None and math.isclose(
            seen, vendor.factor, rel_tol=writer._WITNESS_FACTOR_TOL
        )
        match = SimpleNamespace(
            symbol=symbol,
            vendor=vendor,
            vendor_effective_date=split_gap.last_session_before(execution),
            attribution=ATTRIBUTION,
        )
        small = max(vendor.factor, 1.0 / vendor.factor) < params.min_ratio
        if small and named and (symbol, execution) in issuer:  # the declaration is the witness
            line = audit.proposed_line(
                match, served_at, {"tape": "issuer_witness", "tape_level_step": ""}
            )
            proposed.append(line | {"status": "proposed", "guard_skip": ""})
            continue
        if closes is None:
            refuse("tape_not_read")
            continue
        before, after = closes(row["ticker"], execution)
        if before is None or after is None:
            refuse("no_bar")
            continue
        verdict = gap.classify_step(vendor.factor, before, after, params, witnessed=named)
        step = math.log(after[1] / before[1])
        ratio = recognised_split_ratio(vendor.factor, rule)
        if verdict not in gap.VISIBLE:
            refuse(f"tape_{verdict}")
            continue
        if verdict == "confirmed" and ratio is not None:
            tape = "level_step"
        elif named:
            tape, ratio = "yahoo_witness", vendor.factor
        elif vendor.factor < 1 and gap.within_residual(
            step + math.log(vendor.factor), params.reverse_residual_ratio
        ):
            tape, ratio = "tape_vendor", vendor.factor
        else:
            refuse("needs_witnessed_entry")
            continue
        line = audit.proposed_line(match, served_at, {"tape": tape, "tape_level_step": step})
        proposed.append(line | {"factor": ratio, "status": "proposed", "guard_skip": ""})
    return proposed, blocked


def stored_splits(conn: Any) -> tuple[list[VendorSplit], dict[str, datetime]]:
    """The vendor splits reference_raw holds, with each page's serve time."""
    rows, served = [], {}
    for raw_id, endpoint, served_at, body in conn.execute(
        audit._SPLITS_SQL, (list(audit._FAMILY_OF_ENDPOINT),)
    ):
        if body.get("status") != "OK":
            raise ValueError(f"splits page {raw_id} ({endpoint}) answered {body.get('status')!r}")
        served[raw_id] = served_at
        rows.extend((audit._FAMILY_OF_ENDPOINT[endpoint], raw_id, r) for r in body["results"])
    return merge_split_families(rows)[0], served


def recorded_split_dates(conn: Any) -> dict[str, list[date]]:
    """Effective dates of the current split rows of every symbol."""
    out: dict[str, list[date]] = {}
    for symbol, effective in conn.execute(
        "SELECT symbol, effective_date FROM corporate_action_current "
        "WHERE action_type ILIKE '%split%'"
    ):
        out.setdefault(symbol, []).append(effective)
    return out


def misdated_rows(conn: Any, rows: Sequence[Mapping[str, str]]) -> list[dict[str, Any]]:
    """Each misdated or duplicate gap row beside the current corporate_action row(s) on its recorded date."""
    out = []
    for row in rows:
        if row["status"] not in (split_gap.MISDATED, split_gap.DUPLICATE):
            continue
        current = conn.execute(
            "SELECT action_id::text, inferred_by, effective_date, "
            "coalesce(detail->'canonical_route', detail->'unadjusted_routes')::text "
            "FROM corporate_action_current "
            "WHERE symbol = %s AND effective_date = %s AND action_type ILIKE '%%split%%'",
            (row["symbol"], date.fromisoformat(row["recorded_date"])),
        ).fetchall()
        for action_id, inferred_by, effective, route in current or [("", "", "", "")]:
            out.append(
                {
                    **row,
                    "action_id": action_id,
                    "inferred_by": inferred_by,
                    "effective_date": effective,
                    "route": route,
                }
            )
    return out


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--gap", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--day-files", type=Path, default=DEFAULT_DAY_FILES)
    parser.add_argument(
        "--read-tape",
        action="store_true",
        help="read the two forward-span closes around each split (module docstring)",
    )
    args = parser.parse_args(argv)
    *_, rows = split_gap.read_gap(args.gap)
    with psycopg.connect(
        Settings().database_url, options="-c default_transaction_read_only=on"
    ) as conn:
        with conn.cursor() as cur:
            apr = read_apr(cur, patterns=[gap.APR_PREFIX + "%"])
        rule = writer._apr(conn).rule
        params = gap.params_from_apr(apr)
        splits, served = stored_splits(conn)
        closes = (
            DayFileCloses(args.day_files, params.visible_max_gap_days) if args.read_tape else None
        )
        proposed, blocked = build(
            rows,
            splits,
            served,
            closes,
            params=params,
            rule=rule,
            witnessed=writer.witnessed_splits(writer.WITNESSED_SPLITS),
            dispositions=writer.operator_list(record_gap.DISPOSITIONS),
            spin_offs=writer.operator_list(writer.SPIN_OFF_EXCLUSIONS),
            recorded=recorded_split_dates(conn),
            issuer=writer.issuer_declarations(writer.WITNESSED_SPLITS),
        )
        misdated = misdated_rows(conn, rows)
        args.out_dir.mkdir(parents=True, exist_ok=True)
        out = args.out_dir / "proposed_rows.csv"
        audit.write_csv(out, proposed, audit.PROPOSED_COLUMNS)
        audit.write_csv(args.out_dir / "blocked.csv", blocked, BLOCKED_COLUMNS)
        audit.write_csv(args.out_dir / "misdated.csv", misdated, MISDATED_COLUMNS)
        # the writer's own row, page and existing-row checks, SELECT only
        inserts = record_gap.preview(conn, out, rule, params.reverse_residual_ratio)
    n_recorded = sum(r["status"] in (split_gap.MISDATED, split_gap.DUPLICATE) for r in rows)
    if len(proposed) + len(blocked) + n_recorded != len(rows):
        raise ValueError("gap rows lost: proposed + blocked + recorded is not the gap")
    print(
        f"{len(rows)} gap rows: {len(proposed)} proposed ({len(inserts)} would insert), "
        f"{len(blocked)} blocked, {n_recorded} misdated or duplicate; wrote {args.out_dir}"
    )
    print(dict(Counter(r["reason"] for r in blocked)))
    print("active blocked:", [(r["symbol"], r["reason"]) for r in blocked if r["active"] == "True"])
    return 0


if __name__ == "__main__":
    sys.exit(main())

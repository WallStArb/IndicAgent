#!/usr/bin/env python3
"""The narrow Massive dividend load before 442 (todo 846 T7), run once by hand.

From the saved output of the v2 planner (`plan.pkl`) it inserts the events v2 finds that are not
stored, replaces a stored event whose v2 yield is higher (a same-size second payment was dropped)
and opens the Massive claim on each inserted day v2
knows. Every other stored row stays, including those v2 cannot assign to a company. It claims no
zero: days it opens between are `unproven_group` holes (migration 696).

Dry run by default (read only). `--apply` refuses unless the three tables still hold exactly the
saved rows, so the saved copy is a true restore point; `--restore` puts them back. A second dry run
after `--apply` reports no change.

`dividend_narrow_withdrawn.csv` names inserts proven another company's after the load: they are
never inserted, a stored one is removed (only if the saved copy does not hold it) and its day is
left unknown.

    python -m scripts.ops.ops_dividend_narrow_load --work DIR [--apply]
    python -m scripts.ops.ops_dividend_narrow_load --work DIR --restore

DIR holds plan.pkl (our own file: never point this at a pickle from elsewhere) and the exports
`<table>.massive.csv`.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import pickle
import sys
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import psycopg

from services.dividend_event_writer import (
    _MASSIVE_BODY_SQL,
    _MASSIVE_PAGES_SQL,
    NARROW_RULE_ID,
    massive_capture,
)
from src.config.settings import Settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars import massive_dividends, massive_dividends_v2

TABLES = ("dividend_events", "dividend_event_coverage", "dividend_event_coverage_gap")
_ONE_DAY = timedelta(days=1)
WITHDRAWN = Path(__file__).with_name("dividend_narrow_withdrawn.csv")
_COMPUTE_VERSION = f"massive-2.0.0+{massive_dividends_v2.RULE_ID}"

Key = tuple[str, date]
Interval = tuple[date, date]
Gap = tuple[date, date, tuple[str, ...]]
Claim = tuple[date, date, tuple[Gap, ...]]


@dataclass(frozen=True)
class Event:
    amount: float
    prev_close: float
    declared_on: date | None
    record_ids: tuple[str, ...]


@dataclass(frozen=True)
class NarrowPlan:
    delete: list[Key]
    replace: list[Key]
    insert: list[Key]
    claims: dict[str, Claim]  # only the claims that change


def knows(claim: Claim | None, day: date) -> bool:
    if claim is None:
        return False
    first, last, gaps = claim
    return first <= day <= last and not any(a <= day <= b for a, b, _ in gaps)


def open_days(claim: Claim | None, days: Iterable[date]) -> Claim:
    """`claim` with each day of `days` known and nothing else newly known: a hole around a day is
    split, and the span between the old claim and a day outside it is an `unproven_group` hole."""
    wanted = sorted(set(days))
    if claim is None:
        first, last = wanted[0], wanted[-1]
        gaps: list[Gap] = [
            (a + _ONE_DAY, b - _ONE_DAY, (massive_dividends_v2.GAP_UNPROVEN,))
            for a, b in zip(wanted, wanted[1:], strict=False)
            if (b - a).days > 1
        ]
        return first, last, tuple(gaps)
    first, last, held = claim
    gaps = list(held)
    for day in wanted:
        if day < first:
            if (first - day).days > 1:
                gaps.append(
                    (day + _ONE_DAY, first - _ONE_DAY, (massive_dividends_v2.GAP_UNPROVEN,))
                )
            first = day
        elif day > last:
            if (day - last).days > 1:
                gaps.append((last + _ONE_DAY, day - _ONE_DAY, (massive_dividends_v2.GAP_UNPROVEN,)))
            last = day
        else:
            split: list[Gap] = []
            for a, b, reasons in gaps:
                if not a <= day <= b:
                    split.append((a, b, reasons))
                    continue
                if a < day:
                    split.append((a, day - _ONE_DAY, reasons))
                if day < b:
                    split.append((day + _ONE_DAY, b, reasons))
            gaps = split
    return first, last, tuple(sorted(gaps))


def close_days(claim: Claim, days: Iterable[date]) -> Claim:
    """`claim` with each known day of `days` made an `ambiguous_owner` hole: a withdrawn row must
    leave its day unknown, never a known day without a dividend."""
    first, last, gaps = claim
    added = tuple(
        (day, day, (massive_dividends_v2.GAP_AMBIGUOUS,))
        for day in sorted(set(days))
        if knows(claim, day)
    )
    return first, last, tuple(sorted(gaps + added))


def plan_narrow(
    stored: Mapping[Key, Event],
    planned: Mapping[Key, Event],
    withdrawn: Collection[Key],
    claims: Mapping[str, Claim],
    v2_claims: Mapping[str, Claim],
) -> NarrowPlan:
    """What the narrow load changes. A withdrawn key is never inserted; a stored one is removed."""
    wanted = {k: e for k, e in planned.items() if k not in set(withdrawn)}
    replace = sorted(
        k
        for k, e in wanted.items()
        if k in stored
        and e.amount / e.prev_close > stored[k].amount / stored[k].prev_close * (1 + 1e-9)
    )
    insert = sorted(set(wanted) - set(stored))
    opened: dict[str, list[date]] = {}
    for symbol, day in insert:
        if knows(v2_claims.get(symbol), day) and not knows(claims.get(symbol), day):
            opened.setdefault(symbol, []).append(day)
    changed = {s: open_days(claims.get(s), days) for s, days in opened.items()}
    deleted = sorted(set(withdrawn) & set(stored))
    closed: dict[str, list[date]] = {}
    for symbol, day in deleted:
        if knows(changed.get(symbol, claims.get(symbol)), day):
            closed.setdefault(symbol, []).append(day)
    for symbol, days in closed.items():
        changed[symbol] = close_days(changed.get(symbol, claims[symbol]), days)
    return NarrowPlan(delete=deleted, replace=replace, insert=insert, claims=changed)


def read_keys(path: Path) -> set[Key]:
    with path.open(newline="") as handle:
        return {(r["symbol"], date.fromisoformat(r["ex_date"])) for r in csv.DictReader(handle)}


def read_planned(path: Path) -> tuple[dict[Key, Event], dict[str, Claim]]:
    with path.open("rb") as handle:
        saved = pickle.load(handle)
    events = {
        (s, day): Event(amount, close, declared, tuple(ids))
        for s, day, amount, close, declared, ids in saved["events"]
    }
    claims = {
        s: (first, last, tuple((a, b, tuple(r)) for a, b, r in gaps))
        for s, (first, last, gaps) in saved["claims"].items()
    }
    return events, claims


def read_stored(conn: psycopg.Connection) -> tuple[dict[Key, Event], dict[str, Claim]]:
    events = {
        (s, day): Event(amount, close, declared, tuple(ids))
        for s, day, amount, close, declared, ids in conn.execute(
            "SELECT symbol, ex_date, amount, prev_close, declared_on, vendor_record_ids "
            "FROM dividend_events WHERE source = 'massive'"
        )
    }
    gaps: dict[str, list[Gap]] = {}
    for symbol, a, b, reasons in conn.execute(
        "SELECT symbol, gap_from, gap_to, reasons FROM dividend_event_coverage_gap "
        "WHERE source = 'massive' ORDER BY symbol, gap_from"
    ):
        gaps.setdefault(symbol, []).append((a, b, tuple(reasons)))
    claims = {
        s: (first, last, tuple(gaps.get(s, ())))
        for s, first, last in conn.execute(
            "SELECT symbol, covered_from, covered_to FROM dividend_event_coverage "
            "WHERE source = 'massive'"
        )
    }
    return events, claims


def record_pages(conn: psycopg.Connection) -> tuple[str, dict[str, object]]:
    """(manifest path, {vendor record id: reference_raw_id}) of the latest dividend capture."""
    cursor = conn.cursor(row_factory=psycopg.rows.dict_row)
    capture = massive_capture(cursor.execute(_MASSIVE_PAGES_SQL).fetchall())
    pages: dict[str, object] = {}
    body_sql = _MASSIVE_BODY_SQL.replace("$1", "%s")
    for page, raw_id in sorted(capture.page_ids.items()):
        body = json.loads(conn.execute(body_sql, (raw_id,)).fetchall()[0][0])
        for record in massive_dividends.parse_page(body, page):
            pages[record.record_id] = raw_id
    return capture.manifest_path, pages


def verify_saved(work: Path) -> None:
    """The exports are the bytes `massive_rows.sha256` recorded, or nothing is touched: a file cut
    short would otherwise restore as a smaller table and check out against itself."""
    recorded = dict(
        reversed(line.split()) for line in (work / "massive_rows.sha256").read_text().splitlines()
    )
    for table in TABLES:
        name = f"{table}.massive.csv"
        if hashlib.sha256((work / name).read_bytes()).hexdigest() != recorded.get(name):
            raise RuntimeError(f"{work / name} does not match massive_rows.sha256")


def differences_from_saved(conn: psycopg.Connection, work: Path) -> dict[str, int]:
    """Rows by which each table's massive rows differ from the saved export, either way."""
    out = {}
    for table in TABLES:
        saved = f"saved_{table}"
        conn.execute(f"DROP TABLE IF EXISTS {saved}")
        conn.execute(f"CREATE TEMP TABLE {saved} (LIKE {table}) ON COMMIT DROP")
        with (
            conn.cursor().copy(f"COPY {saved} FROM STDIN WITH (FORMAT csv, HEADER)") as copy,
            (work / f"{table}.massive.csv").open("rb") as handle,
        ):
            while chunk := handle.read(1 << 20):
                copy.write(chunk)
        live = f"SELECT * FROM {table} WHERE source = 'massive'"
        out[table] = conn.execute(
            f"SELECT (SELECT count(*) FROM (SELECT * FROM {saved} EXCEPT {live}) a)"
            f" + (SELECT count(*) FROM ({live} EXCEPT SELECT * FROM {saved}) b)"
        ).fetchall()[0][0]
    return out


def write(
    conn: psycopg.Connection,
    plan: NarrowPlan,
    planned: Mapping[Key, Event],
    manifest: str,
    pages: Mapping[str, object],
) -> None:
    """Apply `plan` in the caller's transaction."""
    gone = plan.delete + plan.replace
    with conn.cursor() as cur:
        cur.executemany(
            "DELETE FROM dividend_events WHERE source = 'massive' AND symbol = %s AND ex_date = %s",
            gone,
        )
        if gone and cur.rowcount != len(gone):
            raise RuntimeError(f"deleted {cur.rowcount} events, expected {len(gone)}")
        cur.executemany(
            "INSERT INTO dividend_events (symbol, ex_date, source, amount, prev_close, "
            "compute_version, declared_on, vendor_record_ids, reference_raw_ids) "
            "VALUES (%s, %s, 'massive', %s, %s, %s, %s, %s, %s)",
            [
                (
                    symbol,
                    day,
                    e.amount,
                    e.prev_close,
                    _COMPUTE_VERSION,
                    e.declared_on,
                    list(e.record_ids),
                    sorted({pages[i] for i in e.record_ids}, key=str),
                )
                for symbol, day in sorted(plan.replace + plan.insert)
                for e in (planned[symbol, day],)
            ],
        )
        cur.executemany(
            "INSERT INTO dividend_event_coverage (symbol, source, covered_from, covered_to, "
            "checked_at, reference_capture, rule_id) VALUES (%s, 'massive', %s, %s, now(), %s, %s) "
            "ON CONFLICT (symbol, source) DO UPDATE SET covered_from = EXCLUDED.covered_from, "
            "covered_to = EXCLUDED.covered_to, checked_at = EXCLUDED.checked_at, "
            "reference_capture = EXCLUDED.reference_capture, rule_id = EXCLUDED.rule_id",
            [
                (s, first, last, manifest, NARROW_RULE_ID)
                for s, (first, last, _) in plan.claims.items()
            ],
        )
        cur.executemany(
            "DELETE FROM dividend_event_coverage_gap WHERE source = 'massive' AND symbol = %s",
            [(s,) for s in plan.claims],
        )
        cur.executemany(
            "INSERT INTO dividend_event_coverage_gap (symbol, source, gap_from, gap_to, reasons) "
            "VALUES (%s, 'massive', %s, %s, %s)",
            [(s, a, b, list(r)) for s, (_, _, gaps) in plan.claims.items() for a, b, r in gaps],
        )


def restore(conn: psycopg.Connection, work: Path) -> None:
    """Put the saved massive rows back, in the caller's transaction. Anything written to them
    since the save is dropped."""
    verify_saved(work)
    # gap rows go with their claim (ON DELETE CASCADE)
    conn.execute("DELETE FROM dividend_events WHERE source = 'massive'")
    conn.execute("DELETE FROM dividend_event_coverage WHERE source = 'massive'")
    for table in TABLES:
        with (
            conn.cursor().copy(f"COPY {table} FROM STDIN WITH (FORMAT csv, HEADER)") as copy,
            (work / f"{table}.massive.csv").open("rb") as handle,
        ):
            while chunk := handle.read(1 << 20):
                copy.write(chunk)
    if any(diff := differences_from_saved(conn, work).values()):
        raise RuntimeError(f"restored rows differ from the saved files: {diff}")


def _summary(plan: NarrowPlan) -> str:
    counts: Sequence[tuple[str, int]] = (
        ("delete", len(plan.delete)),
        ("replace", len(plan.replace)),
        ("insert", len(plan.insert)),
        ("claims_changed", len(plan.claims)),
    )
    return " ".join(f"{name}={n}" for name, n in counts)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--work", type=Path, required=True, help="plan.pkl and the saved exports")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--restore", action="store_true")
    args = parser.parse_args(argv)
    setup_service_logging("logs/ops_dividend_narrow_load.log")
    with psycopg.connect(Settings().database_url) as conn:
        conn.read_only = not (args.apply or args.restore)
        if args.apply or args.restore:
            conn.execute("LOCK TABLE " + ", ".join(TABLES) + " IN SHARE ROW EXCLUSIVE MODE")
        if args.restore:
            restore(conn, args.work)
            print("restored the saved massive rows")
            return 0
        stored, claims = read_stored(conn)
        planned, v2_claims = read_planned(args.work / "plan.pkl")
        withdrawn = read_keys(WITHDRAWN)
        plan = plan_narrow(stored, planned, withdrawn, claims, v2_claims)
        print(_summary(plan))
        if not args.apply:
            print("dry run: nothing written")
            return 0
        verify_saved(args.work)
        with (args.work / "dividend_events.massive.csv").open(newline="") as handle:
            saved_keys = {
                (r["symbol"], date.fromisoformat(r["ex_date"])) for r in csv.DictReader(handle)
            }
        if held := sorted(set(plan.delete) & saved_keys):
            raise RuntimeError(
                f"withdrawn rows the saved copy holds are not ours to remove: {held}"
            )
        # the first apply starts from the saved rows; a later one may only remove withdrawn inserts
        if (plan.replace or plan.insert) and any(
            diff := differences_from_saved(conn, args.work).values()
        ):
            raise RuntimeError(
                f"tables differ from the saved export: {diff}. Find out why; never overwrite the "
                "saved files after an apply, they are the restore point"
            )
        write(conn, plan, planned, *record_pages(conn))
        stored, claims = read_stored(conn)
        after = plan_narrow(stored, planned, withdrawn, claims, v2_claims)
        if after.delete or after.replace or after.insert or after.claims:
            raise RuntimeError(f"a second pass would still change rows: {_summary(after)}")
        print("applied; a second pass changes nothing")
    return 0


if __name__ == "__main__":
    sys.exit(main())

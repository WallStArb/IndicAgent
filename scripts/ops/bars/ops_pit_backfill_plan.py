"""Write the todo 851 dry plan (``src/intelligence/bars/ticker_entity_map_backfill.py``): which pit
spans would start earlier, and why each other one stops. Read-only: SELECTs, the captured
snapshots and day files in; CSV and a summary out. Nothing is written to the database.

    .venv/bin/python -m scripts.ops.bars.ops_pit_backfill_plan --out DIR

With ``--dropped-runs ACCOUNTING_CSV --symbols A,B`` it writes ``spans.csv`` instead: the spans the
map dropped as ``already_live`` for those instruments (todos 848 and 851), also read-only.
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import fields
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path

import psycopg

from scripts.ops.bars.ops_massive_identity_check import GAP_SESSIONS, PRICE_JUMP
from src.config.settings import Settings
from src.intelligence.bars.ticker_entity_map_backfill import (
    NAME_DIFFERS,
    OLDER_HOLDER,
    DroppedRun,
    Extension,
    RunSpan,
    extend,
    run_spans,
    trading_floor,
)
from src.intelligence.bars.ticker_entity_map_pit import (
    ALREADY_LIVE,
    MASSIVE_ARCHIVE_START,
    MAX_SNAPSHOT_GAP_DAYS,
    PitPlanError,
    pit_record,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
_WHEN_ISSUED = re.compile(r"[A-Z.]+w")
_PAGE = re.compile(r"(\d{4}-\d\d-\d\d)%40active__p\d+\.json\.gz")

_SPANS_SQL = (
    "SELECT symbol, ticker, valid_from, valid_to, evidence->>'anchor' "
    "FROM ticker_event_current WHERE vendor = 'massive'"
)
_SPLITS_SQL = "SELECT symbol, effective_date FROM corporate_action WHERE action_type = 'split'"
_MEMBERS_SQL = "SELECT DISTINCT symbol FROM universe_membership"


def snapshot_pages(root: Path) -> dict[date, list[Path]]:
    """Each month-end's active pages from the newest capture that holds it: a later capture holds
    only the months added since. Refuses a hole between months (``PitPlanError``)."""
    months: dict[date, list[Path]] = {}
    for capture in sorted(root.glob("*/")):
        found: dict[date, list[Path]] = defaultdict(list)
        for page in sorted(capture.glob("*.json.gz")):
            if match := _PAGE.fullmatch(page.name):
                found[date.fromisoformat(match[1])].append(page)
        months.update(found)
    ordered = sorted(months)
    for older, newer in pairwise(ordered):
        if (newer - older).days > MAX_SNAPSHOT_GAP_DAYS:
            raise PitPlanError(f"a month-end is missing between {older} and {newer}")
    return {month: months[month] for month in ordered}


def read_snapshots(pages: dict[date, list[Path]], tickers: set[str]) -> dict:
    """``{ticker: {month_end: [active records]}}`` for the wanted tickers."""
    records: dict[str, dict] = defaultdict(lambda: defaultdict(list))
    for month, paths in pages.items():
        for page in paths:
            with gzip.open(page, "rt") as handle:
                for result in json.load(handle)["results"]:
                    if result.get("ticker") in tickers:
                        records[result["ticker"]][month].append(pit_record(result, ""))
    return records


def read_closes(files_root: Path, tickers: set[str]) -> tuple[list[date], dict]:
    """``(sessions, {ticker: {session: close}})`` over every day file, traded rows only."""
    sessions, closes = [], defaultdict(dict)
    for path in sorted(files_root.rglob("*.csv.gz"), key=lambda p: p.name):
        day = date.fromisoformat(path.name.removesuffix(".csv.gz"))
        sessions.append(day)
        with gzip.open(path, "rt", newline="") as handle:
            for row in csv.DictReader(handle):
                if row["ticker"] in tickers and float(row["volume"]) > 0:
                    closes[row["ticker"]][day] = float(row["close"])
    return sessions, closes


def write(out: Path, plan: list[tuple[Extension, int, bool]]) -> dict:
    """``plan`` rows are ``(extension, traded sessions it adds, ever a member)``."""
    out.mkdir(parents=True)
    names = [f.name for f in fields(Extension)]
    for filename, keep in (
        ("plan.csv", lambda e: e.months),
        ("refused.csv", lambda e: not e.months),
        ("reviewed_names.csv", lambda e: e.stop in (NAME_DIFFERS, OLDER_HOLDER)),
    ):
        with (out / filename).open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow([*names, "sessions", "member"])
            for e, sessions, member in plan:
                if keep(e):
                    row = [e.symbol, e.ticker, e.old_start, e.new_start, e.months, e.stop]
                    writer.writerow(
                        [*row, e.other_name, e.anchor_name, e.weakest, sessions, member]
                    )
    added = [(e, n, m) for e, n, m in plan if e.months]
    summary = {
        "gap_sessions": GAP_SESSIONS,
        "price_jump": PRICE_JUMP,
        # pit spans whose ticker traded before them: mostly ordinary listings, which then
        # refuse as absent from the active list
        "candidates": len(plan),
        "extended": len(added),
        "extended_sessions": sum(n for _, n, _ in added),
        "extended_members": sum(m for _, _, m in added),
        "extended_member_sessions": sum(n for _, n, m in added if m),
        "refused_by_reason": dict(Counter(e.stop for e, _, _ in plan if not e.months)),
        "stop_after_extension": dict(Counter(e.stop for e, _, _ in added)),
    }
    (out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    return summary


def read_dropped_runs(path: Path, symbols: set[str]) -> list[DroppedRun]:
    """The accounting file's ``already_live`` runs whose note names one of ``symbols``."""
    with path.open(newline="") as handle:
        return [
            DroppedRun(
                r["reason"].rsplit(" ", 1)[1],
                r["ticker"],
                date.fromisoformat(r["valid_from"]),
                date.fromisoformat(r["valid_to"]),
            )
            for r in csv.DictReader(handle)
            if r["kind"] == "pit_run"
            and r["disposition"] == ALREADY_LIVE
            and r["reason"].rsplit(" ", 1)[1] in symbols
        ]


def plan_dropped(args: argparse.Namespace, month_ends: list[date]) -> int:
    symbols = set(args.symbols.split(","))
    runs = read_dropped_runs(args.dropped_runs, symbols)
    with args.dropped_runs.open(newline="") as handle:
        rows = [r for r in csv.DictReader(handle) if r["kind"] == "pit_run"]
    # the map's own snapshots: a month captured since would bound its newest runs
    newest = max(date.fromisoformat(r["valid_to"]) for r in rows)
    month_ends = [m for m in month_ends if m <= newest]
    # a when-issued line is a different instrument from the regular-way one (lead 2026-12-25)
    refused = [r for r in runs if _WHEN_ISSUED.fullmatch(r.ticker)]
    runs = [r for r in runs if r not in refused]
    with connect() as conn:
        rows = conn.execute(_SPANS_SQL).fetchall()
    spans: dict[str, list] = defaultdict(list)
    for symbol, ticker, start, end, _ in rows:
        spans[symbol].append((ticker, start, end))
    sessions, closes = read_closes(
        args.data_root / "files" / "day_aggs_v1", {r.ticker for r in runs}
    )
    if not sessions:
        print("REFUSING: no day file read", file=sys.stderr)
        return 2
    planned = run_spans(
        runs,
        month_ends=month_ends,
        traded={t: sorted(days) for t, days in closes.items()},
        sessions=sessions,
        spans=spans,
    )
    args.out.mkdir(parents=True)
    with (args.out / "spans.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow([f.name for f in fields(RunSpan)])
        for s in planned:
            writer.writerow([s.symbol, s.ticker, s.start, s.end or "", s.sessions, s.longest_gap])
    with (args.out / "refused.csv").open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["symbol", "ticker", "first", "last", "reason"])
        for r in refused:
            writer.writerow([r.symbol, r.ticker, r.first, r.last, "when_issued"])
    placed = {s.symbol for s in planned}
    summary = {
        "accounting": str(args.dropped_runs),
        "symbols": len(symbols),
        "placed": len(placed),
        "spans": len(planned),
        "sessions": sum(s.sessions for s in planned),
        "nothing_to_add": sorted(symbols - placed),
    }
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1) + "\n")
    print(json.dumps(summary, indent=1))
    return 0


def connect() -> psycopg.Connection:
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    return psycopg.connect(dsn, autocommit=True, options="-c default_transaction_read_only=on")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, default=REPO_ROOT / "data" / "massive")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dropped-runs", type=Path, help="a map's span_accounting.csv")
    parser.add_argument("--symbols", help="--dropped-runs: the instruments, comma separated")
    args = parser.parse_args(argv)
    if bool(args.dropped_runs) != bool(args.symbols):
        parser.error("--dropped-runs and --symbols go together")
    if args.out.exists():
        print(f"REFUSING: {args.out} exists; a plan is never overwritten", file=sys.stderr)
        return 2
    pages = snapshot_pages(args.data_root / "reference" / "pit_snapshots")
    if not pages or min(pages) > MASSIVE_ARCHIVE_START + timedelta(days=MAX_SNAPSHOT_GAP_DAYS):
        print(f"REFUSING: the pit snapshots under {args.data_root} do not start at the archive")
        return 2
    if args.dropped_runs:
        return plan_dropped(args, list(pages))
    with connect() as conn:
        spans = conn.execute(_SPANS_SQL).fetchall()
        splits: dict[str, set[date]] = defaultdict(set)
        for symbol, day in conn.execute(_SPLITS_SQL).fetchall():
            splits[symbol].add(day)
        members = {r[0] for r in conn.execute(_MEMBERS_SQL).fetchall()}

    tickers = {ticker for _, ticker, _, _, anchor in spans if anchor == "pit_snapshots"}
    month_ends = list(pages)
    records = read_snapshots(pages, tickers)
    sessions, closes = read_closes(args.data_root / "files" / "day_aggs_v1", tickers)
    if not sessions:
        print("REFUSING: no day file read", file=sys.stderr)
        return 2

    by_ticker: dict[str, list] = defaultdict(list)
    by_symbol: dict[str, list] = defaultdict(list)
    for symbol, ticker, start, end, _ in spans:
        by_ticker[ticker].append((symbol, start, end))
        by_symbol[symbol].append((ticker, start, end))

    plan = []
    for symbol, ticker, start, _, anchor in sorted(spans, key=lambda s: (s[0], s[2])):
        if anchor != "pit_snapshots" or start not in month_ends or start == month_ends[0]:
            continue
        floor, why = trading_floor(
            closes.get(ticker, {}),
            sessions,
            start,
            gap_sessions=GAP_SESSIONS,
            price_jump=PRICE_JUMP,
            split_days=splits.get(symbol, ()),
        )
        if floor is None and why == "first_trade":
            continue  # it did not trade before the span: nothing is missing
        held = [(a, b) for s, a, b in by_ticker[ticker] if (s, a) != (symbol, start)]
        held += [(a, b) for t, a, b in by_symbol[symbol] if (t, a) != (ticker, start)]
        e = extend(
            symbol,
            ticker,
            start,
            month_ends=month_ends,
            records=records.get(ticker, {}),
            floor=floor or start,
            floor_reason=why,
            held=held,
        )
        added = sum(e.new_start <= d < start for d in closes.get(ticker, {}))
        plan.append((e, added, symbol in members))

    print(json.dumps(write(args.out, plan), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())

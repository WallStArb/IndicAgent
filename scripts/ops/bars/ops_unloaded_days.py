"""Count, per name, the sessions that traded in the Massive day files and have no canonical 1d bar,
and fail on a rise (todo 843). Read-only: files and SELECTs.

Every traded (ticker, day) is a canonical bar or counted under a written reason
(``src/intelligence/bars/unloaded_days.py``). The run exits 1 when any row is unexplained, when a
day or a name is unloaded that ``--baseline`` did not record, or when an NYSE session that is due
has no usable day file; 2 when it cannot judge.

    # full pass, first time: record the baseline
    .venv/bin/python -m scripts.ops.bars.ops_unloaded_days --out OUT.csv --write-baseline BASE.gz
    # later, full or from a date (new days only)
    .venv/bin/python -m scripts.ops.bars.ops_unloaded_days --baseline BASE.gz [--since DATE]
"""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import sys
import zlib
from collections import Counter
from collections.abc import Iterator
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import psycopg

from src.config.settings import Settings
from src.intelligence.bars.massive_flat import served_misstamped_rows
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.unloaded_days import UNEXPLAINED, Tally, classify, rises

REPO_ROOT = Path(__file__).resolve().parents[3]

_SPANS_SQL = (
    "SELECT ticker, valid_from, valid_to, symbol FROM ticker_event_current WHERE vendor = 'massive'"
)
_HOLDS_SQL = (
    "SELECT symbol, first_affected_date, last_affected_date + 1 FROM bar_hold_current "
    "WHERE timeframe = '1d'"
)
_POLICY_SQL = (
    "SELECT symbol, valid_from, valid_to FROM bar_source_policy WHERE timeframe = '1d' "
    "AND symbol IS NOT NULL AND primary_source <> 'massive' AND retired_at IS NULL"
)
_QUARANTINE_SQL = (
    "SELECT (timestamp AT TIME ZONE 'UTC')::date AS day, array_agg(DISTINCT symbol) "
    "FROM bar_quality_flag WHERE timeframe = '1d' AND quarantine GROUP BY 1"
)
# a day's file is posted the next calendar day; two days later it is due
FILE_DUE_AFTER = timedelta(days=2)
_LOADED_SQL = (
    "SELECT (timestamp AT TIME ZONE 'UTC')::date AS day, array_agg(symbol) "
    "FROM market_data_ohlcv_tradeable "
    "WHERE timeframe = '1d' AND timestamp >= %s AND timestamp < %s GROUP BY 1 ORDER BY 1"
)


def traded_tickers(path: Path) -> list[str]:
    """The tickers with volume in one day file."""
    with gzip.open(path, "rt", newline="") as handle:
        return [r["ticker"] for r in csv.DictReader(handle) if float(r["volume"]) > 0]


def day_files(root: Path, since: date | None) -> dict[date, Path]:
    found = {
        date.fromisoformat(p.name.removesuffix(".csv.gz")): p
        for p in (root / "files" / "day_aggs_v1").rglob("*.csv.gz")
    }
    return {d: p for d, p in sorted(found.items()) if since is None or d >= since}


def missing_sessions(days: list[date], first: date, last: date) -> list[date]:
    """NYSE sessions in [first, last] with no file: unknown, never zero."""
    return sorted(set(nyse_sessions(first, last)) - set(days))


def excluded_symbols(path: Path) -> set[str]:
    """The loader's ``--exclude-file``: ``SYMBOL  # reason`` lines."""
    if not path.exists():
        return set()
    lines = (line.split("#", 1)[0].strip() for line in path.read_text().splitlines())
    return {line for line in lines if line}


def _periods(cur: psycopg.Cursor, sql: str) -> dict[str, list[tuple]]:
    out: dict[str, list[tuple]] = {}
    for symbol, start, end in cur.execute(sql):
        out.setdefault(symbol, []).append((start or date.min, end))
    return out


def loaded_by_day(conn: psycopg.Connection, first: date, last: date) -> Iterator[tuple]:
    """``(day, symbols with a canonical 1d bar)``, one short query per year: the connection is in
    autocommit, so a long pass over the files never holds a transaction open."""
    for year in range(first.year, last.year + 1):
        lo = max(first, date(year, 1, 1))
        hi = min(last + timedelta(days=1), date(year + 1, 1, 1))
        for day, symbols in conn.execute(_LOADED_SQL, (lo, hi)).fetchall():
            yield day, set(symbols)


def count(
    conn: psycopg.Connection, files: dict[date, Path], excluded: set[str]
) -> tuple[Tally, list[date]]:
    """The tally, and the files that hold no traded row (never read as "nothing traded")."""
    with conn.cursor() as cur:
        spans: dict[str, list[tuple]] = {}
        for ticker, start, end, symbol in cur.execute(_SPANS_SQL):
            spans.setdefault(ticker, []).append((start, end, symbol))
        held = _periods(cur, _HOLDS_SQL)
        policy = _periods(cur, _POLICY_SQL)
        quarantined = {day: set(symbols) for day, symbols in cur.execute(_QUARANTINE_SQL)}
    days = list(files)
    loaded = loaded_by_day(conn, days[0], days[-1])
    at, symbols = next(loaded, (None, set()))
    tally, empty = Tally(), []
    for day in days:
        while at is not None and at < day:
            at, symbols = next(loaded, (None, set()))
        here = symbols if at == day else set()
        traded = traded_tickers(files[day])
        if not traded:
            empty.append(day)
        misstamped = {r["ticker"] for r in served_misstamped_rows(files[day], day)}
        for ticker in traded:
            key = classify(
                day,
                ticker,
                spans=spans,
                loaded=here,
                held=held,
                policy=policy,
                quarantined=quarantined.get(day, frozenset()),
                excluded=excluded,
                misstamped=ticker in misstamped,
            )
            if key is not None:
                tally.add(day, key)
    return tally, empty


def write_csv(path: Path, gaps: dict) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["name", "reason", "sessions", "first", "last"])
        for (name, reason), days in sorted(gaps.items(), key=lambda kv: -len(kv[1])):
            writer.writerow(
                [name, reason, len(days), date.fromordinal(days[0]), date.fromordinal(days[-1])]
            )


def write_baseline(path: Path, days: list[date], gaps: dict) -> None:
    record = {
        "first": str(days[0]),
        "through": str(days[-1]),
        "gaps": [[n, r, list(d)] for (n, r), d in sorted(gaps.items())],
    }
    with gzip.open(path, "xt") as handle:
        json.dump(record, handle)


def read_baseline(path: Path) -> tuple[date, date, dict[tuple[str, str], list[int]]]:
    with gzip.open(path, "rt") as handle:
        saved = json.load(handle)
    gaps = {(n, r): d for n, r, d in saved["gaps"]}
    return date.fromisoformat(saved["first"]), date.fromisoformat(saved["through"]), gaps


def judge(args: argparse.Namespace) -> int:
    first = through = baseline = None
    if args.baseline:
        first, through, baseline = read_baseline(args.baseline)
    files = day_files(args.data_root, args.since)
    if not files:
        print(f"REFUSING: no day file to judge under {args.data_root}", file=sys.stderr)
        return 2
    excluded = excluded_symbols(args.data_root / "manifest" / "identity_excluded.txt")
    dsn = Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    with psycopg.connect(
        dsn, autocommit=True, options="-c default_transaction_read_only=on"
    ) as conn:
        tally, empty = count(conn, files, excluded)

    days = list(files)
    sessions: Counter[str] = Counter()
    names: Counter[str] = Counter()
    for (_, reason), gap in tally.gaps.items():
        kind = reason.split(":", 1)[0]
        sessions[kind] += len(gap)
        names[kind] += 1
    print(f"unloaded days {days[0]}..{days[-1]}, {len(days)} day files")
    for reason, n in sessions.most_common():
        print(f"  {reason}: {n} sessions, {names[reason]} names")
    if args.out:
        write_csv(args.out, tally.gaps)

    failed = 0
    start = args.since or first or days[0]
    end = max(days[-1], through or days[-1], datetime.now(UTC).date() - FILE_DUE_AFTER)
    if gone := missing_sessions(days, start, end):
        print(f"FAILED: {len(gone)} NYSE sessions have no day file: {gone[:5]} .. {gone[-1]}")
        failed = 1
    if empty:
        print(f"FAILED: {len(empty)} day files hold no traded row: {empty[:10]}")
        failed = 1
    if n := sessions[UNEXPLAINED]:
        print(f"FAILED: {n} unexplained sessions in {names[UNEXPLAINED]} names")
        failed = 1
    if baseline is not None:
        if rose := rises(tally.gaps, baseline, through):
            print(f"FAILED: {len(rose)} name and reason keys rose over {args.baseline}")
            for name, reason, n, ordinal in rose[:20]:
                print(f"  {name} {reason}: {n} new, from {date.fromordinal(ordinal)}")
            failed = 1
    if args.write_baseline and failed and baseline is not None:
        print("NOT WRITTEN: a failing run does not replace the baseline it failed against")
    elif args.write_baseline:
        write_baseline(args.write_baseline, days, tally.gaps)
    return failed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-root", type=Path, default=REPO_ROOT / "data" / "massive")
    parser.add_argument("--since", type=date.fromisoformat, help="judge only files from this day")
    parser.add_argument("--out", type=Path, help="per-name CSV")
    parser.add_argument("--baseline", type=Path, help="fail on a rise over this record")
    parser.add_argument("--write-baseline", type=Path, help="record this full pass")
    args = parser.parse_args(argv)
    if not args.baseline and not args.write_baseline:
        print("REFUSING: give --baseline or --write-baseline", file=sys.stderr)
        return 2
    if args.write_baseline and (args.since or args.write_baseline.exists()):
        print("REFUSING: a baseline is a full pass and is never overwritten", file=sys.stderr)
        return 2
    try:
        return judge(args)
    except (OSError, EOFError, zlib.error, ValueError, KeyError, psycopg.Error) as error:
        print(f"CANNOT JUDGE: {type(error).__name__}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

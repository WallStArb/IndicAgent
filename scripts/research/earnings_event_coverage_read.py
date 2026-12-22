"""Read-only: share of universe name-quarters with an item 2.02 event (the no-look coverage rule).

The rule of the earnings premium preregistration draft (section 6): item 2.02 events for at least
80 percent of universe name-quarters in the held years. Numerator: the events parsed from the held
8-K files; denominator: `universe_membership` name-quarters. Two plain SELECTs in a read-only
transaction (`universe_membership`, `ticker_event_current`); no write, no return, no bar.

- Name-quarter: a symbol that is a member at the last month-end before the calendar quarter starts
  (decided from data known then) and the quarter's first day not later than the day before
  `--oos-start`; filings from `--oos-start` on are never read.
- An event is joined to a symbol by its ticker string and `filing_date` through the Massive ticker
  spans (`ticker_event_current`), the join `short_interest_current` uses. An event whose ticker has
  no span on its filing date is counted as unresolved, not guessed.
- A name-quarter is covered when at least one resolved event falls in the quarter.

Not run before 05:00Z on 2026-12-22 (database read blackout). Run:

    .venv/bin/python -m scripts.research.earnings_event_coverage_read \
        data/massive/reference/filings_8k_text/20261219 --oos-start YYYY-MM-DD \
        --years 2010 2011 2012 2020 2021 2022 2023 2024 2025
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.intelligence.earnings_event import (  # noqa: E402
    EarningsEvent,
    earnings_events,
    records_from_page_bytes,
)

MEMBERS_SQL = "SELECT as_of, symbol FROM universe_membership WHERE as_of >= $1 AND as_of < $2"
SPANS_SQL = (
    "SELECT ticker, symbol, valid_from, valid_to FROM ticker_event_current WHERE vendor = 'massive'"
)

Quarter = tuple[int, int]


def quarter_of(day: date) -> Quarter:
    return day.year, (day.month - 1) // 3 + 1


def quarter_start(quarter: Quarter) -> date:
    return date(quarter[0], 3 * (quarter[1] - 1) + 1, 1)


def scored_quarters(years: Iterable[int], oos_start: date) -> list[Quarter]:
    """Calendar quarters of `years` that start before `oos_start`."""
    return [
        (year, q)
        for year in sorted(set(years))
        for q in (1, 2, 3, 4)
        if quarter_start((year, q)) < oos_start
    ]


def events_from_capture(directory: Path, before: date) -> list[EarningsEvent]:
    """Item 2.02 events of the capture filed before `before`, one per (accession, cik)."""
    seen: dict[tuple[str, str], EarningsEvent] = {}
    for path in sorted(directory.glob("*.json.gz")):
        for event in earnings_events(records_from_page_bytes(path.read_bytes())):
            if event.filing_date < before:
                seen.setdefault((event.accession_number, event.cik), event)
    return list(seen.values())


def resolve_symbol(
    spans: Mapping[str, Sequence[tuple[str, date, date | None]]], ticker: str | None, day: date
) -> str | None:
    """The symbol whose Massive span for `ticker` holds `day` ([valid_from, valid_to)), or None."""
    for symbol, valid_from, valid_to in spans.get(ticker or "", ()):
        if valid_from <= day and (valid_to is None or day < valid_to):
            return symbol
    return None


def coverage(
    quarters: Sequence[Quarter],
    members: Mapping[date, set[str]],
    spans: Mapping[str, Sequence[tuple[str, date, date | None]]],
    events: Iterable[EarningsEvent],
) -> dict:
    """Per quarter and overall: name-quarters, those with an event, and the unresolved events."""
    month_ends = sorted(members)
    covered: dict[Quarter, set[str]] = defaultdict(set)
    unresolved: dict[Quarter, int] = defaultdict(int)
    for event in events:
        quarter = quarter_of(event.filing_date)
        symbol = resolve_symbol(spans, event.ticker, event.filing_date)
        if symbol is None:
            unresolved[quarter] += 1
        else:
            covered[quarter].add(symbol)
    rows = {}
    total = hit = 0
    for quarter in quarters:
        start = quarter_start(quarter)
        prior = [d for d in month_ends if d < start]
        names = members[prior[-1]] if prior else set()
        n_hit = len(names & covered[quarter])
        total += len(names)
        hit += n_hit
        rows[f"{quarter[0]}Q{quarter[1]}"] = {
            "name_quarters": len(names),
            "with_event": n_hit,
            "share": round(n_hit / len(names), 4) if names else None,
            "unresolved_events": unresolved[quarter],
        }
    return {
        "name_quarters": total,
        "with_event": hit,
        "share": round(hit / total, 4) if total else None,
        "quarters": rows,
    }


async def _read(dsn: str, first: date, oos_start: date):
    from src.core.database_manager import connect_with_codecs

    conn = await connect_with_codecs(dsn)
    try:
        async with conn.transaction(readonly=True):
            member_rows = await conn.fetch(MEMBERS_SQL, first - timedelta(days=100), oos_start)
            span_rows = await conn.fetch(SPANS_SQL)
    finally:
        await conn.close()
    members: dict[date, set[str]] = defaultdict(set)
    for row in member_rows:
        members[row["as_of"]].add(row["symbol"])
    spans: dict[str, list[tuple[str, date, date | None]]] = defaultdict(list)
    for row in span_rows:
        spans[row["ticker"]].append((row["symbol"], row["valid_from"], row["valid_to"]))
    return members, spans


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("capture", type=Path)
    parser.add_argument("--oos-start", type=date.fromisoformat, required=True)
    parser.add_argument("--years", type=int, nargs="+", required=True)
    parser.add_argument("--floor", type=float, default=0.80)
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args(argv)
    if not args.capture.is_dir():
        print(f"not a directory: {args.capture}", file=sys.stderr)
        return 2
    from src.config.settings import Settings

    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    quarters = scored_quarters(args.years, args.oos_start)
    members, spans = asyncio.run(_read(dsn, quarter_start(quarters[0]), args.oos_start))
    events = events_from_capture(args.capture, args.oos_start)
    result = coverage(quarters, members, spans, events)
    result["floor"] = args.floor
    result["passes"] = result["share"] is not None and result["share"] >= args.floor
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

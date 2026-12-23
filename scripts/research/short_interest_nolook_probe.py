"""Read-only no-look probes of the short interest family (todo 736, draft section 6 item 3 a to c).

Two plain SELECTs in a read-only transaction (`universe_membership`, `short_interest_current`);
no write, no return, no bar. Run only after the writer's `--apply` has loaded the captures (the
table held 0 rows on 2026-12-22) and after E17 has launched (no database statement over 30
seconds before it). The view serves the latest version per (ticker, settlement date); the
captures held 0 changed values (todo 736), so the latest version is also the first.

- (a) coverage: of the universe name-months (a symbol that is a member on a month's last
  `as_of`), the share with a figure at that day. A figure is visible when its `available_at` is at
  or before the end of the day and its settlement date is within `--max-age-days` calendar days
  of the next calendar day (the draft's 45 days to the open of session d+1; the next calendar day
  stands in for the next session, which differs by up to two days after a Friday). Floor 0.70.
- (b) finite share per member and year: S1 (days to cover) needs a visible figure; S2 (relative
  change) also needs the previous settlement date's visible figure, positive. Floor 0.50 in every
  year from 2019.
- (c) ratio check: the served `days_to_cover` against `short_interest / avg_daily_volume`
  clipped to FINRA's floor of 1.00 and cap of 999.99 (zero short interest is served as 0); counts of the rows within `--tolerance`
  and the largest gap. `--tolerance` is the draft's "within rounding", fixed before the run.

The members read the computed ratio, unfloored and uncapped (lead ruling 2026-12-23), so (a) and
(b) do too; a figure with no or zero `avg_daily_volume` is missing.
- tied keys: (symbol, settlement date) pairs served by more than one ticker (todo 736 item b).

Probe (d), the rank correlation with the selected sweep cells, reads `feature_vectors` and is a
separate script.

    .venv/bin/python -m scripts.research.short_interest_nolook_probe --first 2018-03-01 \
        --oos-start YYYY-MM-DD --tolerance 0.0051
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

MEMBERS_SQL = "SELECT as_of, symbol FROM universe_membership WHERE as_of >= $1 AND as_of < $2"
FIGURES_SQL = (
    "SELECT ticker, symbol, settlement_date, available_at, short_interest, avg_daily_volume, "
    "days_to_cover FROM short_interest_current WHERE symbol IS NOT NULL "
    "AND available_at < $1::date ORDER BY symbol, settlement_date"
)

NEW_YORK = ZoneInfo("America/New_York")
FINRA_FLOOR, FINRA_CAP = 1.0, 999.99  # the bounds FINRA puts on the served days to cover

# (settlement_date, available_at date, computed days to cover, NaN without volume): one figure
Figure = tuple[date, date, float]


def computed_days_to_cover(short_interest: int, avg_daily_volume: int | None) -> float:
    return short_interest / avg_daily_volume if avg_daily_volume else math.nan


def served_days_to_cover(ratio: float) -> float:
    """What Massive serves for a computed ratio: floored and capped, except that zero short
    interest is served as 0."""
    return min(max(ratio, FINRA_FLOOR), FINRA_CAP) if ratio else 0.0


def figures_by_symbol(rows: Sequence[Mapping]) -> dict[str, list[Figure]]:
    """FIGURES_SQL rows as figures per symbol, carrying the computed ratio, never the served one."""
    by_symbol: dict[str, list[Figure]] = defaultdict(list)
    for row in rows:
        ratio = computed_days_to_cover(row["short_interest"], row["avg_daily_volume"])
        available = row["available_at"].astimezone(NEW_YORK).date()
        by_symbol[row["symbol"]].append((row["settlement_date"], available, ratio))
    return by_symbol


def month_end_members(members: Mapping[date, set[str]]) -> dict[date, set[str]]:
    """Each calendar month's last `as_of` day mapped to its member symbols."""
    last: dict[tuple[int, int], date] = {}
    for day in members:
        key = (day.year, day.month)
        if key not in last or day > last[key]:
            last[key] = day
    return {day: members[day] for day in sorted(last.values())}


def visible(figures: Sequence[Figure], day: date, max_age_days: int) -> list[Figure]:
    """Figures a row at `day` may read: available by the end of `day`, settled at most
    `max_age_days` calendar days before the next calendar day. `figures` is sorted by settlement
    date; availability is the end of the publication day, so a figure whose available date is
    `day + 1` or earlier is visible (`available_at` midnight New York = the next day's 00:00).
    """
    decision = day + timedelta(days=1)
    return [
        fig for fig in figures if fig[1] <= decision and (decision - fig[0]).days <= max_age_days
    ]


def member_values(figures: Sequence[Figure], day: date, max_age_days: int) -> tuple[bool, bool]:
    """(S1 finite, S2 finite) for one name at `day`."""
    seen = visible(figures, day, max_age_days)
    if not seen:
        return False, False
    latest = seen[-1]
    previous_pool = [
        fig for fig in figures if fig[0] < latest[0] and fig[1] <= day + timedelta(days=1)
    ]
    previous = previous_pool[-1] if previous_pool else None
    if not math.isfinite(latest[2]):
        return False, False
    # the kernel's rule: a previous figure more than max_age_days before the latest gives no change
    return True, (
        previous is not None and (latest[0] - previous[0]).days <= max_age_days and previous[2] > 0
    )


def coverage(
    members: Mapping[date, set[str]],
    by_symbol: Mapping[str, Sequence[Figure]],
    max_age_days: int,
) -> dict:
    rows: dict[int, list[int]] = defaultdict(lambda: [0, 0, 0])
    for day, symbols in month_end_members(members).items():
        for symbol in symbols:
            s1, s2 = member_values(by_symbol.get(symbol, ()), day, max_age_days)
            tally = rows[day.year]
            tally[0] += 1
            tally[1] += s1
            tally[2] += s2
    years = {
        str(year): {
            "name_months": t[0],
            "s1_share": round(t[1] / t[0], 4),
            "s2_share": round(t[2] / t[0], 4),
        }
        for year, t in sorted(rows.items())
    }
    total = sum(t[0] for t in rows.values())
    covered = sum(t[1] for t in rows.values())
    return {
        "name_months": total,
        "s1_share": round(covered / total, 4) if total else None,
        "years": years,
    }


def ratio_check(rows: Sequence[tuple[int, int, float]], tolerance: float) -> dict:
    """Rows of (short_interest, avg_daily_volume, days_to_cover): the gap to the ratio."""
    ratios = [(computed_days_to_cover(si, adv), dtc) for si, adv, dtc in rows if adv]
    gaps = [abs(dtc - served_days_to_cover(ratio)) for ratio, dtc in ratios]
    return {
        "rows_below_floor": sum(ratio < FINRA_FLOOR for ratio, _ in ratios),
        "rows_with_volume": len(gaps),
        "rows_zero_volume": len(rows) - len(gaps),
        "within_tolerance": sum(gap <= tolerance for gap in gaps),
        "tolerance": tolerance,
        "largest_gap": round(max(gaps), 6) if gaps else None,
    }


def tied_keys(keys: Sequence[tuple[str, date, str]]) -> int:
    """(symbol, settlement_date) pairs served by more than one ticker."""
    seen: dict[tuple[str, date], set[str]] = defaultdict(set)
    for symbol, settlement, ticker in keys:
        seen[(symbol, settlement)].add(ticker)
    return sum(len(tickers) > 1 for tickers in seen.values())


async def _read(dsn: str, first: date, oos_start: date):
    from src.core.database_manager import connect_with_codecs

    conn = await connect_with_codecs(dsn)
    try:
        async with conn.transaction(readonly=True):
            member_rows = await conn.fetch(MEMBERS_SQL, first, oos_start)
            figure_rows = await conn.fetch(FIGURES_SQL, oos_start)
    finally:
        await conn.close()
    members: dict[date, set[str]] = defaultdict(set)
    for row in member_rows:
        members[row["as_of"]].add(row["symbol"])
    return members, figure_rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--first", type=date.fromisoformat, required=True)
    parser.add_argument("--oos-start", type=date.fromisoformat, required=True)
    parser.add_argument("--max-age-days", type=int, default=45)
    parser.add_argument("--tolerance", type=float, required=True)
    parser.add_argument("--dsn", default=None)
    args = parser.parse_args(argv)
    from src.config.settings import Settings

    dsn = args.dsn or Settings().database_url.replace("postgresql+asyncpg://", "postgresql://")
    members, figure_rows = asyncio.run(_read(dsn, args.first, args.oos_start))
    by_symbol = figures_by_symbol(figure_rows)
    ratio_rows = []
    keys = []
    for row in figure_rows:
        keys.append((row["symbol"], row["settlement_date"], row["ticker"]))
        ratio_rows.append((row["short_interest"], row["avg_daily_volume"], row["days_to_cover"]))
    result = {
        "coverage": coverage(members, by_symbol, args.max_age_days),
        "ratio": ratio_check(ratio_rows, args.tolerance),
        "tied_keys": tied_keys(keys),
    }
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

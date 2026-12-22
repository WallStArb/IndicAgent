"""Checks over minute_bar_cache (read only): split continuity and day-against-minute closes.

1. Split continuity: for every split or reverse split in force since --since on a cached name, the
   last cached close before the effective date and the first after differ by less than
   ``--split-tol`` (relative). A raw ratio equal to the factor would show here as a jump.
2. Day against minute: for a sample of sessions per name, the last regular-session minute close
   equals the stored 1d close and the stored 15m close of the same session within ``--close-tol``.
Exit 1 on any failure and print the names; 0 otherwise. Tolerances are check arguments (a check
is not a model parameter), defaults named below.
"""

from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import date
from typing import Any

import psycopg

from src.config.settings import get_settings
from src.intelligence.bars.minute_adjust import ActionRow, effective_actions

#: Check tolerance: max relative close change across a split date (a missed split moves it by the
#: factor, at least 2x or 0.5x; a real overnight move past 20 percent is flagged for a look).
SPLIT_TOL_DEFAULT = 0.20
#: Check tolerance: max relative gap between minute and stored 1d or 15m closes of one session
#: (admission design 8a uses 1 percent of names; per bar this is looser than a rounding error).
CLOSE_TOL_DEFAULT = 0.01
_SAMPLE_DEFAULT = 5


def relative_change(before: float, after: float) -> float:
    return abs(after / before - 1.0)


def split_failure(before: float | None, after: float | None, tol: float) -> str | None:
    if before is None or after is None:
        return "no bar on one side of the split"
    if relative_change(before, after) >= tol:
        return f"close {before:g} -> {after:g}"
    return None


def close_failure(minute: float, other: float | None, tol: float, label: str) -> str | None:
    if other is None:
        return None
    if abs(minute / other - 1.0) > tol:
        return f"{label} {other:g} vs minute {minute:g}"
    return None


def sample_days(days: list[date], n: int) -> list[date]:
    """n days spread evenly over ``days`` (all of them when fewer)."""
    if len(days) <= n:
        return days
    return [days[round(i * (len(days) - 1) / (n - 1))] for i in range(n)] if n > 1 else days[:1]


def split_dates(cur: Any, since: date) -> dict[str, list[date]]:
    cur.execute(
        "SELECT ca.action_id::text, ca.symbol, ca.action_type, ca.effective_date, ca.factor, "
        "ca.supersedes::text FROM corporate_action ca JOIN instruments i USING (symbol) "
        "WHERE i.is_active AND i.compute_eligible AND ca.effective_date >= %s",
        (since,),
    )
    by: dict[str, list[ActionRow]] = defaultdict(list)
    for aid, sym, kind, eff, factor, sup in cur.fetchall():
        by[sym].append(ActionRow(aid, kind, eff, float(factor), sup))
    return {s: [a.effective_date for a in effective_actions(r)] for s, r in by.items()}


def _one(cur: Any, sql: str, params: tuple[Any, ...]) -> float | None:
    cur.execute(sql, params)
    row = cur.fetchone()
    return None if row is None else float(row[0])


def check_splits(cur: Any, dates: dict[str, list[date]], tol: float) -> list[str]:
    failures = []
    for sym, days in sorted(dates.items()):
        for eff in days:
            before = _one(
                cur,
                "SELECT close FROM minute_bar_cache WHERE symbol=%s AND is_regular "
                "AND (ts AT TIME ZONE 'America/New_York')::date <= %s ORDER BY ts DESC LIMIT 1",
                (sym, eff),
            )
            after = _one(
                cur,
                "SELECT close FROM minute_bar_cache WHERE symbol=%s AND is_regular "
                "AND (ts AT TIME ZONE 'America/New_York')::date > %s ORDER BY ts LIMIT 1",
                (sym, eff),
            )
            why = split_failure(before, after, tol)
            print(f"split {sym} {eff}: {why or 'ok'}")
            if why:
                failures.append(f"{sym} split {eff}: {why}")
    return failures


def check_days(cur: Any, symbols: list[str], n: int, tol: float) -> list[str]:
    failures = []
    for sym in symbols:
        cur.execute(
            "SELECT DISTINCT (ts AT TIME ZONE 'America/New_York')::date d FROM minute_bar_cache "
            "WHERE symbol=%s AND is_regular ORDER BY 1",
            (sym,),
        )
        for day in sample_days([r[0] for r in cur.fetchall()], n):
            minute = _one(
                cur,
                "SELECT close FROM minute_bar_cache WHERE symbol=%s AND is_regular "
                "AND (ts AT TIME ZONE 'America/New_York')::date = %s ORDER BY ts DESC LIMIT 1",
                (sym, day),
            )
            if minute is None:
                continue
            one_d = _one(
                cur,
                "SELECT close FROM market_data_ohlcv_tradeable WHERE symbol=%s AND "
                "timeframe='1d' AND (timestamp AT TIME ZONE 'UTC')::date = %s LIMIT 1",
                (sym, day),
            )
            fifteen = _one(
                cur,
                "SELECT close FROM market_data_ohlcv_tradeable WHERE symbol=%s AND "
                "timeframe='15m' AND (timestamp AT TIME ZONE 'America/New_York')::date = %s "
                "ORDER BY timestamp DESC LIMIT 1",
                (sym, day),
            )
            for label, other in (("1d", one_d), ("15m", fifteen)):
                why = close_failure(minute, other, tol, label)
                if why:
                    failures.append(f"{sym} {day}: {why}")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", type=date.fromisoformat, default=date(2025, 9, 29))
    parser.add_argument("--split-tol", type=float, default=SPLIT_TOL_DEFAULT)
    parser.add_argument("--close-tol", type=float, default=CLOSE_TOL_DEFAULT)
    parser.add_argument("--sample-days", type=int, default=_SAMPLE_DEFAULT)
    args = parser.parse_args(argv)
    with psycopg.connect(get_settings().database_url) as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SELECT DISTINCT symbol FROM minute_bar_cache ORDER BY 1")
        symbols = [r[0] for r in cur.fetchall()]
        failures = check_splits(cur, split_dates(cur, args.since), args.split_tol)
        failures += check_days(cur, symbols, args.sample_days, args.close_tol)
    for line in failures:
        print("FAIL", line)
    print(f"{len(symbols)} names, {len(failures)} failures")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

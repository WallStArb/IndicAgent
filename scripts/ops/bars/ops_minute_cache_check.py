"""Checks over minute_bar_cache (read only): split continuity and day-against-minute closes.

1. Split continuity: for every split or reverse split in force since --since on a cached name, the
   last cached close before the effective date and the first after differ by less than
   ``--split-tol`` (relative). A raw ratio equal to the factor would show here as a jump.
2. Day against minute: for a sample of sessions per name, the last regular-session minute close
   equals the stored 1d close and the stored 15m close of the same session within ``--close-tol``.
3. Raw ratio: rebuilt raw closes (close * adjustment_factor) around each split differ by the
   action's factor within ``--split-tol`` (relative).
4. CTVA stays unadjusted: every cached CTVA bar has adjustment_factor 1 (its split row is void).
5. Coverage: every NYSE session from --since to the last day file has a file, and each eligible name
   holds, per session, the bar count and volume the loader's own rules give from that file (the day
   files are read again; a name with no ticker that day fails).
A comparison with no stored bar to compare to is skipped and counted, never silent.
Exit 1 on any failure and print the names; 0 otherwise. Tolerances are check arguments (a check
is not a model parameter), defaults named below.
"""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg

from scripts.ops.bars import ops_minute_cache_load as load
from services.bar_selection import read_split_rows
from services.batch_support.pool import make_worker_pool
from src.config.settings import get_settings
from src.intelligence.bars.massive_flat import extended_bounds_ns
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.split_rescale import splits_known_at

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


def split_dates(cur: Any, since: date) -> dict[str, list[tuple[date, float]]]:
    """The market splits the loader applies, from `since`, of the eligible names."""
    cur.execute("SELECT symbol FROM instruments WHERE is_active AND compute_eligible ORDER BY 1")
    horizon = datetime.now(UTC)
    out: dict[str, list[tuple[date, float]]] = {}
    for (sym,) in cur.fetchall():
        known = splits_known_at(read_split_rows(cur, sym), horizon)
        if found := [(s.effective_date, s.factor) for s in known if s.effective_date >= since]:
            out[sym] = found
    return out


def _one(cur: Any, sql: str, params: tuple[Any, ...]) -> float | None:
    cur.execute(sql, params)
    row = cur.fetchone()
    return None if row is None else float(row[0])


def raw_ratio_failure(raw_before: float, raw_after: float, factor: float, tol: float) -> str | None:
    """The unadjusted close ratio across a split equals the action's factor within ``tol``."""
    ratio = raw_before / raw_after
    if relative_change(factor, ratio) >= tol:
        return f"raw ratio {ratio:g} vs factor {factor:g}"
    return None


def check_splits(
    cur: Any, dates: dict[str, list[tuple[date, float]]], tol: float, skipped: list[str]
) -> list[str]:
    failures = []
    for sym, actions in sorted(dates.items()):
        for eff, factor in actions:
            cur.execute(
                "SELECT close, adjustment_factor FROM minute_bar_cache WHERE symbol=%s AND "
                "is_regular AND (ts AT TIME ZONE 'America/New_York')::date <= %s "
                "ORDER BY ts DESC LIMIT 1",
                (sym, eff),
            )
            before = cur.fetchone()
            cur.execute(
                "SELECT close, adjustment_factor FROM minute_bar_cache WHERE symbol=%s AND "
                "is_regular AND (ts AT TIME ZONE 'America/New_York')::date > %s "
                "ORDER BY ts LIMIT 1",
                (sym, eff),
            )
            after = cur.fetchone()
            why = split_failure(
                None if before is None else float(before[0]),
                None if after is None else float(after[0]),
                tol,
            )
            if why is None and before is not None and after is not None:
                why = raw_ratio_failure(
                    float(before[0]) * float(before[1]),
                    float(after[0]) * float(after[1]),
                    factor,
                    tol,
                )
            elif before is None or after is None:
                skipped.append(f"{sym} split {eff}")
            print(f"split {sym} {eff}: {why or 'ok'}")
            if why:
                failures.append(f"{sym} split {eff}: {why}")
    return failures


def check_unadjusted(cur: Any, symbol: str = "CTVA") -> list[str]:
    """Every cached bar of ``symbol`` is on the as-traded basis (factor 1)."""
    cur.execute(
        "SELECT count(*) FILTER (WHERE adjustment_factor <> 1), count(*) "
        "FROM minute_bar_cache WHERE symbol=%s",
        (symbol,),
    )
    bad, total = cur.fetchone()
    print(f"{symbol}: {total} bars, {bad} adjusted")
    return [f"{symbol}: {bad} bars carry an adjustment_factor other than 1"] if bad else []


def check_days(cur: Any, symbols: list[str], n: int, tol: float, skipped: list[str]) -> list[str]:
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
                if other is None:
                    skipped.append(f"{sym} {day} {label}")
                why = close_failure(minute, other, tol, label)
                if why:
                    failures.append(f"{sym} {day}: {why}")
    return failures


def coverage_failure(
    day: date,
    expected: dict[str, tuple[int, int]],
    cached: dict[str, tuple[int, int]],
    unmapped: set[str],
) -> str | None:
    """One line for a day whose cached (bars, volume) per name differ from the file's."""
    wrong = sorted(
        {s for s in expected.keys() | cached.keys() if expected.get(s) != cached.get(s)} | unmapped
    )
    if not wrong:
        return None
    shown = ", ".join(
        f"{s} file {expected.get(s)} cache {cached.get(s)}"
        + (" (no ticker)" if s in unmapped else "")
        for s in wrong[:5]
    )
    return f"coverage {day}: {len(wrong)} names differ: {shown}"


def check_coverage(cur: Any, root: Path, start: date, workers: int) -> list[str]:
    symbols = load.read_eligible(cur)
    splits = load.read_splits(cur, symbols, datetime.now(UTC))
    spans = load.read_spans(cur)
    ends = load.read_listing_end(cur, symbols)
    files = load.day_files(root, start, None)
    if not files:
        return ["coverage: no minute files in the span"]
    absent = sorted(set(nyse_sessions(start, files[-1][0])) - {d for d, _ in files})
    failures = [f"coverage {d}: a session with no minute file" for d in absent]
    wanted = frozenset(symbols) | frozenset(s.ticker for s in spans if s.symbol in set(symbols))
    jobs = [(d, p, wanted) for d, p in files]
    with make_worker_pool(workers, 1) as pool:
        for day, rows in load.bounded_map(pool, load._read_day, jobs, 2 * workers):
            unmapped: set[str] = set()
            blocks = load.day_blocks(
                day, rows, symbols, spans, splits, ends, load.Balance(), unmapped
            )
            first_ns, last_ns = extended_bounds_ns(day)
            cur.execute(
                "SELECT symbol, count(*), sum(volume) FROM minute_bar_cache "
                "WHERE ts >= %s AND ts <= %s GROUP BY symbol",
                (load._stamp(first_ns), load._stamp(last_ns)),
            )
            cached = {s: (int(n), int(v)) for s, n, v in cur.fetchall()}
            expected = {s: (len(b.t_ns), int(b.volume.sum())) for s, b in blocks.items()}
            if why := coverage_failure(day, expected, cached, unmapped):
                failures.append(why)
    print(f"coverage: {len(files)} files, {len(symbols)} eligible names, {len(failures)} failures")
    return failures


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--since", type=date.fromisoformat, default=date(2025, 9, 29))
    parser.add_argument("--split-tol", type=float, default=SPLIT_TOL_DEFAULT)
    parser.add_argument("--close-tol", type=float, default=CLOSE_TOL_DEFAULT)
    parser.add_argument("--sample-days", type=int, default=_SAMPLE_DEFAULT)
    parser.add_argument("--root", type=Path, default=load._ROOT, help="minute_aggs_v1 directory")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args(argv)
    with psycopg.connect(get_settings().database_url) as conn, conn.cursor() as cur:
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SELECT DISTINCT symbol FROM minute_bar_cache ORDER BY 1")
        symbols = [r[0] for r in cur.fetchall()]
        skipped: list[str] = []
        failures = check_splits(cur, split_dates(cur, args.since), args.split_tol, skipped)
        failures += check_days(cur, symbols, args.sample_days, args.close_tol, skipped)
        failures += check_unadjusted(cur)
        failures += check_coverage(cur, args.root, args.since, args.workers)
    for line in failures:
        print("FAIL", line)
    print(f"{len(symbols)} names, {len(failures)} failures, {len(skipped)} comparisons skipped")
    if skipped:
        print("skipped:", skipped[:20])
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())

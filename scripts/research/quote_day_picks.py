"""The calm and the stressed quote day of each year, by the rule of ledger 2027-01-01a and nothing else.

A session's volatility is the sample standard deviation of SPY's last 21 close-to-close log returns, its own
return included, from the vendor's day files as first held. In each year the full session with the lowest is the calm day, the one
with the highest the stressed day; a tie goes to the earlier session. The next four of each order are written too: they stand in, in
turn, for a day the vendor does not serve. Nothing at or after ``alpha.validation.oos_start`` is read.

    python -m scripts.research.quote_day_picks --data-root <checkout> --out picks.json
"""

from __future__ import annotations

import argparse
import datetime as dt
import gzip
import json
import sys
from collections.abc import Mapping
from pathlib import Path

import numpy as np

from src.intelligence.bars.sessions import nyse_sessions

FIRST_YEAR, LAST_YEAR = 2004, 2025
WINDOW = 21
RANKED = 5
OOS_START = dt.date(2025, 12, 24)  # alpha.validation.oos_start, write-once; never an argument
FULL_DAY = dt.timedelta(hours=6.5)
ARCHIVE_START = dt.date(2003, 9, 10)


def spy_close(path: Path) -> float:
    with gzip.open(path, "rt") as rows:
        at = next(rows).strip().split(",").index("close")
        for row in rows:
            if row.startswith("SPY,"):
                return float(row.split(",")[at])
    raise ValueError(f"{path}: no SPY row")


def volatility(closes: Mapping[dt.date, float]) -> dict[dt.date, float]:
    """{session: sample sd of the WINDOW log returns ending there}, from the first full window on."""
    days = sorted(closes)
    returns = np.diff(np.log([closes[d] for d in days]))
    return {
        days[i]: float(np.std(returns[i - WINDOW : i], ddof=1)) for i in range(WINDOW, len(days))
    }


def picks(vol: Mapping[dt.date, float], full: set[dt.date]) -> dict[int, dict[str, list[dt.date]]]:
    """{year: {kind: its first RANKED sessions, the day to use first}}."""
    if max(vol, default=dt.date.min) >= OOS_START:
        raise ValueError("a held-out session was read")
    out = {}
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        days = sorted(d for d in vol if d.year == year and d in full)
        if not days:
            raise ValueError(f"{year}: no full session")
        out[year] = {
            "calm": sorted(days, key=lambda d: (vol[d], d))[:RANKED],
            "stressed": sorted(days, key=lambda d: (-vol[d], d))[:RANKED],
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    sessions = nyse_sessions(ARCHIVE_START, OOS_START - dt.timedelta(days=1))
    files = args.data_root / "data/massive/files/day_aggs_v1"
    closes = {d: spy_close(files / f"{d:%Y/%m}" / f"{d}.csv.gz") for d in sorted(sessions)}
    full = {d for d, (opened, closed) in sessions.items() if closed - opened == FULL_DAY}
    chosen = picks(volatility(closes), full)
    args.out.write_text(
        json.dumps(
            {
                y: {k: [str(d) for d in ranked] for k, ranked in p.items()}
                for y, p in chosen.items()
            },
            indent=1,
        )
    )
    print(f"{2 * len(chosen)} days from {len(closes)} sessions, last {max(closes)}: {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Half-spread of the open, the mid-session window and the close, by dollar-volume bucket (todo 442).

Reads the per-name files of quote_half_spread.py and universe_membership, and writes aggregates
only: no name, no price. Costs only: no return is read. A name's half-spread over a window is its
spread x seconds over its valid seconds; a figure is the mean of the three days' quantiles across
names. The JSON has the shape SpreadCalibrationSpec reads; its bands are measured, not assumed.

    PYTHONPATH=. python scripts/research/window_spread_table.py \
        --quotes data/quote_spread_20261231 --out docs/research/window-half-spread-2026-12-31.json
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import psycopg

from scripts.research.quote_half_spread import DAYS, EDGES
from src.config.settings import Settings

STOCKS = ("CS", "ADRC")
WEIGHTS_BEFORE = "2025-12-22"
# 5-minute slots from 09:30
WINDOWS = {
    "open": slice(0, 6),
    "mid_session": slice(6, 72),
    "close": slice(72, 78),
    "all_day": slice(0, 78),
}
QUANTILES = (0.25, 0.5, 0.75)


def bucket(volume: float) -> int:
    return sum(volume >= edge for edge in EDGES)


def weighted_quantile(values: np.ndarray, weights: np.ndarray, q: float) -> float:
    order = np.argsort(values)
    total = np.cumsum(weights[order])
    return float(values[order][np.searchsorted(total, q * total[-1])])


def day_table(quotes: Path, day: str, conn) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    """(bucket of each sampled stock, its half-spread by window) of one quote day."""
    with np.load(quotes / f"q_{day}.npz", allow_pickle=False) as held:
        names, weighted, seconds = held["tick"], held["NUM"], held["DEN"]
    as_of = json.loads((quotes / "qsample.json").read_text())[DAYS[day]]["as_of"]
    volumes = dict(
        conn.execute(
            "SELECT symbol, median_dollar_volume FROM universe_membership "
            "WHERE as_of = %s AND security_type = ANY(%s)",
            (as_of, list(STOCKS)),
        ).fetchall()
    )
    rows = [i for i, name in enumerate(names) if name in volumes]
    buckets = np.array([bucket(float(volumes[names[i]])) for i in rows])
    spreads = {}
    for window, slots in WINDOWS.items():
        time = seconds[rows, slots].sum(axis=1)
        cost = weighted[rows, slots].sum(axis=1)
        spreads[window] = np.divide(cost, time, out=np.full(len(rows), np.nan), where=time > 0)
    return buckets, spreads


def summarize(days: list[tuple[np.ndarray, dict[str, np.ndarray]]], counts: np.ndarray) -> dict:
    """Per window: the quantiles of each bucket, and across names weighted by `counts` (a day's
    quantiles, then their mean over the days)."""
    out = {}
    for window in WINDOWS:
        per_bucket, across = [], []
        for buckets, spreads in days:
            seen = np.isfinite(spreads[window])
            values, of = spreads[window][seen], buckets[seen]
            per_bucket.append(
                [np.quantile(values[of == b], QUANTILES) for b in range(len(EDGES) + 1)]
            )
            weights = counts[of].astype(float)
            across.append([weighted_quantile(values, weights, q) for q in QUANTILES])
        level = np.mean(per_bucket, axis=0)
        out[window] = {
            "band_assumed": False,
            "buckets": [
                {str(q): round(float(v), 3) for q, v in zip(QUANTILES, row, strict=True)}
                for row in level
            ],
            "name_weighted": {
                str(q): round(float(v), 3)
                for q, v in zip(QUANTILES, np.mean(across, axis=0), strict=True)
            },
        }
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quotes", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    counts = np.zeros(len(EDGES) + 1, dtype=int)
    with psycopg.connect(Settings().database_url) as conn:
        days = [day_table(args.quotes, day, conn) for day in sorted(DAYS)]
        for (volume,) in conn.execute(
            "SELECT median_dollar_volume FROM universe_membership WHERE security_type = ANY(%s) "
            "AND as_of = (SELECT max(as_of) FROM universe_membership WHERE as_of <= %s)",
            (list(STOCKS), WEIGHTS_BEFORE),
        ):
            counts[bucket(float(volume))] += 1
    table = {
        "provenance": (
            f"Massive quoted half-spread, bp, common stock and ADR; mean over {sorted(DAYS)} of "
            "each day's across-name quantiles. Windows, New York: open 09:30-10:00, mid_session "
            "10:00-15:30, close 15:30-16:00, all_day 09:30-16:00. Scripts: "
            "scripts/research/quote_half_spread.py and window_spread_table.py."
        ),
        "bucket_edges_usd": list(EDGES),
        "names_by_bucket": counts.tolist(),
        "names_measured_by_day": {
            day: len(buckets) for day, (buckets, _) in zip(sorted(DAYS), days, strict=True)
        },
        "windows": summarize(days, counts),
    }
    args.out.write_text(json.dumps(table, indent=1) + "\n")
    print(json.dumps(table, indent=1))


if __name__ == "__main__":
    main()

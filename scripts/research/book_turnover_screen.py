"""Turnover and cost of the tradeable form of a daily book, on synthetic scores (todo 847).

No database and no market data. The book statistic scores each session's weights against the
horizon-h forward return (`src/intelligence/research/timing.py`), so the traded book that matches it
is h overlapping cohorts: the mean of the last h target books. Scores are AR(1) with day-to-day
correlation rho, ranked into a $1 long, $1 short book. Half-spreads are the unweighted mean over
the four dollar-volume buckets above $25M in the ledger 2026-12-19a calibration, at the median and
p75 name (the open and close bands there are assumed). Rank weights ignore the vol-neutral tilt;
auction impact and borrow are not costed. Run:

    .venv/bin/python -m scripts.research.book_turnover_screen
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

SESSIONS_PER_YEAR = 252
CALIBRATION = Path(__file__).resolve().parents[2] / (
    "docs/research/trading-cost-calibration-2026-12-19.json"
)
FLOOR_USD = 25_000_000.0


def traded_per_session(
    rho: float, cohorts: int, rows: int = 3000, names: int = 1000, burn: int = 500, seed: int = 852
) -> float:
    """Dollars traded per session per $1 long and $1 short."""
    rng = np.random.default_rng(seed)
    score = rng.standard_normal(names)
    scores = np.empty((rows, names))
    for t in range(rows):
        score = rho * score + np.sqrt(1.0 - rho**2) * rng.standard_normal(names)
        scores[t] = score
    target = scores.argsort(1).argsort(1) - (names - 1) / 2
    target *= 2.0 / np.abs(target).sum(1, keepdims=True)
    total = np.cumsum(np.vstack([np.zeros((1, names)), target]), axis=0)
    held = (total[cohorts:] - total[:-cohorts]) / cohorts
    book = held[burn:] * (2.0 / np.abs(held[burn:]).sum(1, keepdims=True))
    return float(np.abs(np.diff(book, axis=0)).sum(1).mean())


def half_spread_bp(window: str, quantile: str) -> float:
    data = json.loads(CALIBRATION.read_text())
    first = data["bucket_edges_usd"].index(FLOOR_USD) + 1
    buckets = data["windows"][window]["buckets"][first:]
    return float(np.mean([b[quantile] for b in buckets]))


def annual_cost_pct(traded: float, half_spread: float) -> float:
    """Each dollar traded pays the half-spread (bp); percent of one side's capital per year."""
    return SESSIONS_PER_YEAR * traded * half_spread / 100.0


def main() -> int:
    spreads = {(w, q): half_spread_bp(w, q) for w in ("open", "close") for q in ("0.5", "0.75")}
    print({f"{w} p{float(q) * 100:.0f}": round(v, 1) for (w, q), v in spreads.items()})
    print("rho cohorts traded/day " + " ".join(f"{w}_p{float(q) * 100:.0f}" for w, q in spreads))
    for rho in (0.0, 0.8, 0.95, 0.99):
        for cohorts in (1, 5):
            traded = traded_per_session(rho, cohorts)
            costs = " ".join(f"{annual_cost_pct(traded, v):6.1f}" for v in spreads.values())
            print(f"{rho:4.2f} {cohorts} {traded:6.3f} {costs}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Power and cost screen for a price-only daily book, synthetic inputs only (todo 847).

No database, no market data, no real return. Member strengths, persistences and correlations are
assumptions written below; the output is only as good as they are. The pass rule was fixed before
the first run: power of at least 0.5 and positive net at the p75 open half-spread.

    OMP_NUM_THREADS=1 .venv/bin/python -m scripts.research.price_book_screen
"""

from __future__ import annotations

import json

import numpy as np

from scripts.research.book_power_screen import estimated_sharpe, power
from scripts.research.book_turnover_screen import (
    CALIBRATION,
    annual_cost_pct,
    half_spread_bp,
)
from scripts.research.earnings_premium_power import bar

# name: (annual Sharpe at half the published effect, score correlation from one day to the next)
# All strengths are recalled or judged, not computed from a paper's t-statistic.
MEMBERS = {
    "residual_momentum_12_1": (0.45, 0.99),
    "same_month_seasonality": (0.40, 0.98),
    "high_52_week": (0.20, 0.98),
    "high_volume_premium": (0.30, 0.80),
    "low_risk": (0.20, 0.99),
}
CLOSE_PAIR = ("residual_momentum_12_1", "high_52_week", 0.6)  # both are past-year strength
# Tested years are estimates from the longest member history plus the combiner's training reach:
# seasonality needs 1,403 sessions of slot history (research/specs/seasonality_h5.yaml).
SETS = {
    "all five, from about 2017": (tuple(MEMBERS), 9.0),
    "without seasonality": (tuple(m for m in MEMBERS if m != "same_month_seasonality"), 17.0),
}
LOOKS = 1898  # 1,896 counted, the 442 book, this one
BOOK_VOL = 0.06  # assumed annual volatility of a $1 long, $1 short book


def half_spread_bp_top(quantile: str) -> float:
    data = json.loads(CALIBRATION.read_text())
    return float(data["windows"]["open"]["buckets"][-1][quantile])


def correlation(names: tuple[str, ...], rho: float) -> np.ndarray:
    c = np.full((len(names), len(names)), rho)
    np.fill_diagonal(c, 1.0)
    first, second, value = CLOSE_PAIR
    if first in names and second in names:
        i, j = names.index(first), names.index(second)
        c[i, j] = c[j, i] = value
    return c


def book_sharpe(weights: np.ndarray, sharpes: np.ndarray, corr: np.ndarray) -> float:
    return float(weights @ sharpes / np.sqrt(weights @ corr @ weights))


def traded_per_session(
    persist: np.ndarray, weights: np.ndarray, rows: int = 2500, names: int = 600, burn: int = 500
) -> float:
    """Dollars traded per session by the five-cohort book of the weighted member scores."""
    rng = np.random.default_rng(852)
    score = rng.standard_normal((len(persist), names))
    combined = np.empty((rows, names))
    for t in range(rows):
        noise = rng.standard_normal(score.shape)
        score = persist[:, None] * score + np.sqrt(1.0 - persist[:, None] ** 2) * noise
        combined[t] = weights @ score
    target = combined.argsort(1).argsort(1) - (names - 1) / 2
    target *= 2.0 / np.abs(target).sum(1, keepdims=True)
    total = np.cumsum(np.vstack([np.zeros((1, names)), target]), axis=0)
    held = (total[5:] - total[:-5]) / 5
    book = held[burn:] * (2.0 / np.abs(held[burn:]).sum(1, keepdims=True))
    return float(np.abs(np.diff(book, axis=0)).sum(1).mean())


def main() -> int:
    critical = bar(LOOKS, 0.05, 0, estimated_sd=False)
    spreads = {q: half_spread_bp("open", q) for q in ("0.5", "0.75")}
    print(
        f"bar z {critical:.2f}; open half-spread bp p50 {spreads['0.5']:.1f}, p75 {spreads['0.75']:.1f}"
    )
    for label, (names, years) in SETS.items():
        sharpes = np.array([MEMBERS[n][0] for n in names])
        persist = np.array([MEMBERS[n][1] for n in names])
        print(f"\n{label} ({years} years)")
        print(
            "rho  weights    sharpe power  fitted_1y_power  traded/day  cost%p50 cost%p75 gross% net%p75"
        )
        for rho in (0.05, 0.1, 0.2):
            corr = correlation(names, rho)
            ideal = np.linalg.solve(corr, sharpes)
            for kind, weights in (("ideal", ideal), ("equal-sign", np.ones(len(names)))):
                sharpe = book_sharpe(weights, sharpes, corr)
                fitted = estimated_sharpe(sharpe, len(names), 1.0)
                traded = traded_per_session(persist, weights)
                cost = [annual_cost_pct(traded, s) for s in spreads.values()]
                gross = 100 * sharpe * BOOK_VOL
                print(
                    f"{rho:.2f} {kind:10s} {sharpe:6.2f} {power(sharpe, years, critical):5.2f}"
                    f"  {power(fitted, years, critical):5.2f}           {traded:6.3f}"
                    f"     {cost[0]:6.1f}   {cost[1]:6.1f}  {gross:5.1f}  {gross - cost[1]:6.1f}"
                )
    top = half_spread_bp_top("0.75")
    names, _ = SETS["all five, from about 2017"]
    print(f"\nnames above $250M a day only, open p75 {top:.1f} bp, rho 0.1, ideal weights")
    for keep in (names, tuple(n for n in names if n != "high_volume_premium")):
        sharpes = np.array([MEMBERS[n][0] for n in keep])
        weights = np.linalg.solve(correlation(keep, 0.1), sharpes)
        traded = traded_per_session(np.array([MEMBERS[n][1] for n in keep]), weights)
        gross = 100 * book_sharpe(weights, sharpes, correlation(keep, 0.1)) * BOOK_VOL
        print(f"{len(keep)} members: gross {gross:.1f}% cost {annual_cost_pct(traded, top):.1f}%")
    for _, years in SETS.values():
        print(f"Sharpe needed for power 0.5 at {years} years: {critical / np.sqrt(years):.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

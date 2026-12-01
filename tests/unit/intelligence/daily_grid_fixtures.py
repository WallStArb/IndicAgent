"""Inputs for the daily-grid kernels (186-15).

`cross_asset_daily`, `factor_beta_daily` and the item-8 daily families (market residual,
distribution, dividend yield) run on a daily reference grid: one row per date. On
an intraday row grid several rows share a date, and a builder keyed by date would see the later
rows of the same date, so the causality probe runs these kernels on this grid instead. Not a
test module.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np

from src.intelligence.features.kernels.macro import (
    BASKET_EQUITY_SYMBOL,
    BASKET_LONG_RATE_SYMBOL,
    MACRO_ROLES,
    close_external,
)
from tests.unit.intelligence import kernel_parity_reference as ref
from tests.unit.intelligence.macro_basket_fixture import SEEDED_BASKET

DAILY_GRID_KERNELS = frozenset(
    {
        "cross_asset_daily",
        "factor_beta_daily",
        "market_residual_daily",
        "distribution_daily",
        "dividend_yield_daily",
    }
)
_CLOSE_COLUMNS = (*(close_external(role) for role in MACRO_ROLES), "ref_sym_close")


RAGGED_START_ROWS = {
    close_external("inflation_linked"): 200,
    close_external("high_yield"): 320,
    close_external("investment_grade"): 450,
}
RAGGED_HOLE_EVERY = 37


def daily_grid_inputs(n: int, seed: int = 21, *, ragged: bool = False) -> dict[str, np.ndarray]:
    """n consecutive calendar dates, seven positive random-walk closes and the symbol.

    `ragged`: TIP, HYG and LQD start later (NaN until `RAGGED_START_ROWS`, as they entered the
    universe after SPY/TLT/SHY) and each has NaN holes (every `RAGGED_HOLE_EVERY` rows, offset per
    symbol), so the cross-asset coverage-guard branches run."""
    rng = np.random.default_rng(seed)
    start = datetime(2015, 1, 5, tzinfo=UTC)
    ts = np.array(
        [ref.dt_to_ns(start + timedelta(days=i)) for i in range(n)],
        dtype=np.int64,
    )
    inputs: dict[str, np.ndarray] = {
        "ts": ts,
        "symbol": np.array(["QQQ"] * n, dtype=object),
        BASKET_EQUITY_SYMBOL: np.array([SEEDED_BASKET.equity] * n, dtype=object),
        BASKET_LONG_RATE_SYMBOL: np.array([SEEDED_BASKET.long_rate] * n, dtype=object),
    }
    for name in _CLOSE_COLUMNS:
        inputs[name] = np.cumprod(1.0 + rng.normal(0.0, 0.01, n)) * 100.0
    # The reconciled dividend amount: unknown (NaN) outside coverage, 0.0 on covered dates, an
    # event every 40th row.
    dividend = np.where(np.arange(n) % 40 == 0, 0.5, 0.0)
    dividend[:30] = np.nan
    inputs["ref_dividend_amount"] = dividend
    if ragged:
        for offset, (name, start) in enumerate(RAGGED_START_ROWS.items()):
            inputs[name][:start] = np.nan
            inputs[name][start + offset :: RAGGED_HOLE_EVERY] = np.nan
    return inputs


def intraday_kernels(kernels) -> tuple:
    """The kernels probed on the intraday synthetic grid: neither daily-grid nor regime (the
    regime kernels have their own probe series, regime_kernel_fixtures.regime_probe_case)."""
    return tuple(k for k in kernels if k.name not in DAILY_GRID_KERNELS and k.origin != "regime")


def daily_grid_kernels(kernels) -> tuple:
    return tuple(k for k in kernels if k.name in DAILY_GRID_KERNELS)

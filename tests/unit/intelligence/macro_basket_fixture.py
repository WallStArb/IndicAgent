"""The seeded macro basket (migration 641) for tests: the six instruments the builders read, by role.

Production reads the basket from ITR at the builder edge (`features.macro_basket`); tests that call
a builder or a kernel directly pass this one, so the role-to-ticker map is stated in one place."""

from __future__ import annotations

from src.intelligence.features.kernels.macro import MacroBasket

SEEDED_BASKET = MacroBasket("SPY", "TLT", "SHY", "TIP", "HYG", "LQD")
CROSS_ASSET_SYMBOLS: tuple[str, ...] = SEEDED_BASKET.symbols()
BETA_SYMBOLS: tuple[str, str] = (SEEDED_BASKET.equity, SEEDED_BASKET.long_rate)


def basket_constants(n: int):
    """The two constant-per-series externals a daily-grid kernel reads, `n` rows each."""
    import numpy as np

    from src.intelligence.features.kernels.macro import (
        BASKET_EQUITY_SYMBOL,
        BASKET_LONG_RATE_SYMBOL,
    )

    return {
        BASKET_EQUITY_SYMBOL: np.array([SEEDED_BASKET.equity] * n, dtype=object),
        BASKET_LONG_RATE_SYMBOL: np.array([SEEDED_BASKET.long_rate] * n, dtype=object),
    }

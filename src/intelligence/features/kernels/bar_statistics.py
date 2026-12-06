"""Daily-source bar statistics: hurst, shannon, garch_ratio, hma_slope_z and adx (todo 44 group 3).

These five used to be one refresh kernel that recomputed them every `regime_cache_refresh_bars`
rows counted from row 0, so a stored value depended on where the series started and on the
timeframe's row grid. They are now daily-grain statistics, computed on the symbol's own daily
bars like the return-distribution family (`kernels.distribution`) and broadcast to every
timeframe by date: a record dated d is available from d's close (the `DAILY_ASOF_CLOSE`
alignment). Each value is a function of the last `hurst_window + 1` daily bars (the window the
refresh used) and nothing earlier, so the column declares that reach and the research member
path admits it on a 1d source; an intraday source stays refused (its reach is in daily bars,
todo 674).

- hurst: R/S estimate of the window's log returns (`_hurst_rs`).
- shannon: normalised entropy of the window's log-return histogram (`_shannon_entropy`).
- garch_ratio: GARCH(1,1) sigma over realised volatility of the last `garch_window` bars
  (`_garch_ratio`).
- adx: Wilder ADX over the window (`_adx`, `adx_period`).
- hma_slope_z: z-score of today's Hull-MA slope against the last `momentum_zscore_window`
  slopes; a slope is hma(closes up to d) - hma(closes up to d - 1).

Every window is full-window only: NaN until it has filled, never a fill (D1 rule 5).
The scalar functions are the cache's own (`_cache_state`), unchanged, so a statistic's
arithmetic has one definition.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, NamedTuple

import numpy as np

from src.intelligence.features.contract.registry import Alignment, ExternalInput, Kernel
from src.intelligence.features.kernels._cache_state import (
    _adx,
    _garch_ratio,
    _hma,
    _hurst_rs,
    _shannon_entropy,
)
from src.intelligence.features.kernels._primitives import _zscore_last

if TYPE_CHECKING:
    from src.intelligence.features.feature_factory_config import FeatureFactoryConfig


class BarStatisticsRecord(NamedTuple):
    """Five daily bar statistics for one calendar date; NaN is undefined, never a fill."""

    hurst: float = math.nan
    shannon: float = math.nan
    garch_ratio: float = math.nan
    hma_slope_z: float = math.nan
    adx: float = math.nan


BAR_STATISTICS_COLUMNS: tuple[str, ...] = BarStatisticsRecord._fields


def _hma_closes(config: FeatureFactoryConfig) -> int:
    """Closes one Hull-MA value reads (the last `period` plus the smoothing buffer)."""
    return config.hma_period + int(round(math.sqrt(config.hma_period)))


def hma_slope_closes(config: FeatureFactoryConfig) -> int:
    """Closes the slope z-score reads: a slope needs one close more than one Hull-MA value, and
    the z-score reads `momentum_zscore_window` consecutive slopes."""
    return config.momentum_zscore_window - 1 + _hma_closes(config) + 1


def window_closes(config: FeatureFactoryConfig) -> int:
    """Closes of the window the four window statistics read."""
    return config.hurst_window + 1


def build_bar_statistics_series(symbol_1d_bars: list[dict], config: FeatureFactoryConfig) -> dict:
    """date -> BarStatisticsRecord for one symbol over its daily bars (dicts with ts, high, low,
    close), one fixed-window computation per date. O(D x window)."""
    n = len(symbol_1d_bars)
    highs = np.array([float(b["high"]) for b in symbol_1d_bars], dtype=float)
    lows = np.array([float(b["low"]) for b in symbol_1d_bars], dtype=float)
    closes = np.array([float(b["close"]) for b in symbol_1d_bars], dtype=float)
    width = window_closes(config)
    hma_need = _hma_closes(config)
    slopes = np.full(n, math.nan)
    for i in range(hma_need, n):
        now = _hma(closes[i - hma_need + 1 : i + 1], config.hma_period)
        before = _hma(closes[i - hma_need : i], config.hma_period)
        if math.isfinite(now) and math.isfinite(before):
            slopes[i] = now - before
    result: dict = {}
    for i, bar in enumerate(symbol_1d_bars):
        hurst = shannon = garch = adx = math.nan
        if i + 1 >= width:
            c, h, lo = (a[i + 1 - width : i + 1] for a in (closes, highs, lows))
            hurst, shannon = _hurst_rs(c), _shannon_entropy(c)
            garch, adx = _garch_ratio(c, config.garch_window), _adx(h, lo, c, config.adx_period)
        slope_z = math.nan
        z = config.momentum_zscore_window
        if i + 1 >= z and bool(np.all(np.isfinite(slopes[i + 1 - z : i + 1]))):
            slope_z = _zscore_last(slopes[i + 1 - z : i + 1], z)
        result[bar["ts"].date()] = BarStatisticsRecord(hurst, shannon, garch, slope_z, adx)
    return result


EXTERNAL_INPUTS = tuple(
    ExternalInput(f"ext_{name}", np.dtype(np.float64), Alignment.DAILY_ASOF_CLOSE)
    for name in BAR_STATISTICS_COLUMNS
)


def _compute_bar_statistics_pass_through(x, config):
    return {
        name: np.asarray(x[f"ext_{name}"], dtype=np.float64).copy()
        for name in BAR_STATISTICS_COLUMNS
    }


KERNELS = (
    Kernel(
        name="bar_statistics_pass_through",
        outputs=BAR_STATISTICS_COLUMNS,
        inputs=tuple(f"ext_{name}" for name in BAR_STATISTICS_COLUMNS),
        # Pass-through (the macro_pass_through contract): the builder feeds the full daily
        # history and each value reads only its last `builder_reach` daily rows.
        memory=lambda config: 0,
        compute=_compute_bar_statistics_pass_through,
        builder_reach={
            "hurst": lambda c: window_closes(c) - 1,
            "shannon": lambda c: window_closes(c) - 1,
            "garch_ratio": lambda c: window_closes(c) - 1,
            "adx": lambda c: window_closes(c) - 1,
            "hma_slope_z": lambda c: hma_slope_closes(c) - 1,
        },
        # The first row each builder value exists, in daily rows (as `distribution_pass_through`: the
        # windows are code, so the screen's clock starts where the window fills, not at the series
        # start): the four window statistics need `hurst_window + 1` closes, the slope z-score its
        # `hma_slope_closes`.
        definition=lambda c, tf: {
            "hurst": window_closes(c) - 1,
            "shannon": window_closes(c) - 1,
            "garch_ratio": window_closes(c) - 1,
            "adx": window_closes(c) - 1,
            "hma_slope_z": hma_slope_closes(c) - 1,
        },
        zero_is_state=frozenset({"shannon"}),
    ),
)

"""The daily-source bar statistics (todo 44 group 3): each value reads exactly its declared
`builder_reach` daily rows, the builder equals the scalar functions on the window, and an
intraday source stays refused."""

from __future__ import annotations

import math
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from src.intelligence.features.contract.registry import default_registry, feature_memory_bars
from src.intelligence.features.kernels._cache_state import (
    _adx,
    _garch_ratio,
    _hurst_rs,
    _shannon_entropy,
)
from src.intelligence.features.kernels.bar_statistics import (
    BAR_STATISTICS_COLUMNS,
    build_bar_statistics_series,
)
from src.intelligence.research.feature_inputs import FeatureInputRefused, column_memory_bars
from tests.unit.intelligence import kernel_parity_reference as ref

CONFIG = ref.build_config(ref.load_manifest()["real_config"])
REG = default_registry()


def _bars(n: int, seed: int = 4) -> list[dict]:
    rng = np.random.default_rng(seed)
    close = 50.0 * np.cumprod(1.0 + rng.normal(0.0003, 0.012, n))
    spread = close * rng.uniform(0.002, 0.02, n)
    start = datetime(2015, 1, 5, tzinfo=UTC)
    return [
        {
            "ts": start + timedelta(days=i),
            "high": float(close[i] + spread[i]),
            "low": float(close[i] - spread[i]),
            "close": float(close[i]),
        }
        for i in range(n)
    ]


def _values(bars: list[dict]) -> dict[str, np.ndarray]:
    records = list(build_bar_statistics_series(bars, CONFIG).values())
    return {name: np.array([getattr(r, name) for r in records]) for name in BAR_STATISTICS_COLUMNS}


def test_the_window_statistics_equal_the_scalar_functions_on_the_last_window():
    bars = _bars(700)
    got = _values(bars)
    width = CONFIG.hurst_window + 1
    c = np.array([b["close"] for b in bars])
    h = np.array([b["high"] for b in bars])
    lo = np.array([b["low"] for b in bars])
    for i in (width - 1, width + 40, 699):
        w = slice(i + 1 - width, i + 1)
        assert got["hurst"][i] == _hurst_rs(c[w])
        assert got["shannon"][i] == _shannon_entropy(c[w])
        assert got["garch_ratio"][i] == _garch_ratio(c[w], CONFIG.garch_window)
        assert got["adx"][i] == _adx(h[w], lo[w], c[w], CONFIG.adx_period)
    for name in ("hurst", "shannon", "garch_ratio", "adx"):
        assert np.isnan(got[name][: width - 1]).all(), name
        assert np.isfinite(got[name][width - 1 :]).any(), name


@pytest.mark.parametrize("column", BAR_STATISTICS_COLUMNS)
def test_a_value_reads_exactly_its_declared_reach(column):
    bars = _bars(900)
    reach = REG.by_output(column).builder_reach[column](CONFIG)
    full = _values(bars)[column]
    for end in (600, 899):
        # the series cut to its last reach + 1 daily rows agrees at its last row, bit for bit
        cut = _values(bars[end - reach : end + 1])[column]
        assert math.isfinite(full[end]), (column, end)
        assert cut[-1] == full[end], (column, end)
        # one row fewer holds no value: the declared reach is the exact bound
        short = _values(bars[end - reach + 1 : end + 1])[column]
        assert math.isnan(short[-1]), (column, end)


def test_the_five_columns_and_their_products_declare_a_reach_and_refuse_an_intraday_source():
    for column in (*BAR_STATISTICS_COLUMNS, "momentum_trend_product", "reversion_hurst_product"):
        assert REG.declares_builder_reach(column), column
        assert not REG.is_path_dependent(column), column
        assert column_memory_bars(column, CONFIG, REG, "1d") > 0
        for tf in ("1h", "5m"):
            with pytest.raises(FeatureInputRefused, match="daily bars"):
                column_memory_bars(column, CONFIG, REG, tf)
    for column in BAR_STATISTICS_COLUMNS:
        assert feature_memory_bars(column, CONFIG, REG) >= REG.by_output(column).builder_reach[
            column
        ](CONFIG)

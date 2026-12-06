"""The seven finite cross-asset columns reach back exactly their declared `builder_reach`.

`cross_asset_daily`'s records at the last date are bit-identical when the builder runs on only the
last `reach + 1` closes of each series (the member path's no-start-dependence claim, todo 601
design), and the value at the last date really needs those closes: one fewer close changes or
loses it. `tip_tlt_ret_z` and `hyg_lqd_ret_z` also hold it across a mid-history gap in TIP or HYG: the
builder carries the last close forward on a date the series lacks, so every date appends an entry
(measured: the reach is unchanged); their only start dependence is the first window after the
ETF's listing, where the value is NaN until the history fills.
"""

from __future__ import annotations

import datetime as dt
import math
from types import SimpleNamespace

import numpy as np
import pytest

from src.intelligence.features.contract.registry import default_registry
from src.intelligence.features.kernels import macro
from tests.unit.intelligence.test_feature_memory_reach import BUILDER_REACH

CFG = SimpleNamespace(
    cross_asset_rv_window=20,
    vix_zscore_window=252,
    yield_curve_zscore_window=252,
    tip_tlt_zscore_window=252,
    hyg_lqd_zscore_window=252,
    sb_corr_window_fast=30,
    sb_corr_window_slow=60,
    sb_corr_zscore_window=252,
    flight_quality_window=252,
)
N = 900
DIGEST_BEFORE = "20e3d0baef5314b69c1994d0b70fff7282f95eeebe834329872684c500d52834"


def _days() -> list[dt.date]:
    out, d = [], dt.date(2010, 1, 4)
    while len(out) < N:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


DAYS = _days()


def _bars(seed: int, drop: set[int] = frozenset()) -> list[dict]:
    closes = 100 * np.exp(np.cumsum(np.random.default_rng(seed).standard_normal(N) * 0.01))
    return [
        {"ts": dt.datetime(d.year, d.month, d.day, tzinfo=dt.UTC), "close": float(c)}
        for i, (d, c) in enumerate(zip(DAYS, closes, strict=True))
        if i not in drop
    ]


def _last(series: list[list[dict]], field: str) -> float:
    records, _ = macro._cross_asset_records(*series, CFG)
    record = records.get(DAYS[-1])
    return math.nan if record is None else getattr(record, field)


def _same(a: float, b: float) -> bool:
    return a == b or (math.isnan(a) and math.isnan(b))


@pytest.mark.parametrize("field", sorted(BUILDER_REACH))
def test_the_last_value_needs_exactly_the_declared_reach(field: str) -> None:
    series = [_bars(seed) for seed in range(6)]
    full = _last(series, field)
    assert math.isfinite(full)
    reach = BUILDER_REACH[field](CFG)
    assert reach == default_registry().by_output(field).builder_reach[field](CFG)
    assert _same(_last([b[-(reach + 1) :] for b in series], field), full)
    assert not _same(_last([b[-reach:] for b in series], field), full)  # one close short


@pytest.mark.parametrize("field", ["tip_tlt_ret_z", "hyg_lqd_ret_z"])
def test_a_mid_history_gap_leaves_the_reach_unchanged(field: str) -> None:
    series = [_bars(seed) for seed in range(6)]
    reach = BUILDER_REACH[field](CFG)
    which = 3 if field == "tip_tlt_ret_z" else 4  # the TIP or the HYG series
    series[which] = _bars(which, drop={N - 10})
    full = _last(series, field)
    assert math.isfinite(full)
    assert _same(_last([b[-(reach + 1) :] for b in series], field), full)


@pytest.mark.parametrize("field", ["tip_tlt_ret_z", "hyg_lqd_ret_z"])
def test_the_value_is_nan_until_the_history_after_a_late_listing_fills(field: str) -> None:
    series = [_bars(seed) for seed in range(6)]
    which = 3 if field == "tip_tlt_ret_z" else 4
    series[which] = series[which][-100:]  # listed 100 sessions before the end
    assert math.isnan(_last(series, field))


def _records_digest(series: list[list[dict]]) -> tuple[str, int]:
    import hashlib

    records, _ = macro._cross_asset_records(*series, CFG)
    digest = hashlib.sha256()
    for day in sorted(records):
        for value in list(records[day])[:8]:  # the eight columns that existed before group C
            digest.update(np.float64(value).tobytes())
    return digest.hexdigest(), len(records)


def test_the_builder_output_is_the_one_recorded_before_the_reach_declarations() -> None:
    """The reach declarations changed no compute: the builder's records on a fixed synthetic series
    hash to the digest taken from origin/main (d59c1aed8) before the change. The same check on 2,243
    real dates of SPY, TLT, SHY, TIP, HYG and LQD (2018 on, `market_data_ohlcv_tradeable` 1d) gave
    identical hashes for origin/main's and this branch's `macro.py` (2026-12-06)."""
    digest, count = _records_digest([_bars(seed) for seed in range(6)])
    assert count == N - 1
    assert digest == DIGEST_BEFORE


def test_flight_quality_trailing_is_the_divergence_over_the_window_and_flight_quality_stays_anchored() -> (
    None
):
    series = [_bars(seed) for seed in range(6)]
    spy, tlt = series[0], series[1]
    window = CFG.flight_quality_window
    records, _ = macro._cross_asset_records(*series, CFG)
    last = records[DAYS[-1]]
    want = (tlt[-1]["close"] / tlt[-1 - window]["close"] - 1) - (
        spy[-1]["close"] / spy[-1 - window]["close"] - 1
    )
    assert last.flight_quality_trailing == pytest.approx(want, rel=1e-12)
    anchored = (tlt[-1]["close"] / tlt[0]["close"] - 1) - (spy[-1]["close"] / spy[0]["close"] - 1)
    assert last.flight_quality == pytest.approx(anchored, rel=1e-12)
    assert last.flight_quality != last.flight_quality_trailing
    # NaN until `window` dates precede the row, finite from the next one
    first_defined = DAYS[window]
    assert math.isnan(records[DAYS[window - 1]].flight_quality_trailing)
    assert math.isfinite(records[first_defined].flight_quality_trailing)


def _cache_trailing(series: list[list[dict]]) -> float:
    from src.intelligence.features.kernels._cache_state import FeatureCache

    cache = FeatureCache()
    cache.update_cross_asset(*series, CFG)
    return cache.flight_quality_trailing


@pytest.mark.parametrize(
    "drops",
    [
        {},
        {1: {N - 100}},  # TLT lacks a bar inside the window
        {0: {N - 5}, 1: {N - 200}},  # SPY and TLT each lack one
        {0: {N - 60, N - 61}, 1: {N - 60}, 2: {N - 60}},  # a date only TIP, HYG and LQD carry
        {0: {N - 252}},  # the window's first date has no SPY bar
    ],
)
def test_the_cache_trailing_divergence_equals_the_batch_builder_across_a_missing_bar(
    drops: dict[int, set[int]],
) -> None:
    """The cache aligns SPY and TLT by date and carries the last close forward, as the builder
    does, so a bar missing from one series inside the window leaves the two bit-identical."""
    series = [_bars(seed, drops.get(seed, set())) for seed in range(6)]
    records, _ = macro._cross_asset_records(*series, CFG)
    want = records[DAYS[-1]].flight_quality_trailing
    got = _cache_trailing(series)
    assert math.isfinite(want)
    assert np.float64(got).tobytes() == np.float64(want).tobytes()


def test_the_cache_trailing_divergence_is_nan_until_the_window_of_dates_exists() -> None:
    series = [_bars(seed)[: CFG.flight_quality_window] for seed in range(6)]
    assert math.isnan(_cache_trailing(series))
    series = [_bars(seed)[: CFG.flight_quality_window + 1] for seed in range(6)]
    records, _ = macro._cross_asset_records(*series, CFG)
    last = records[DAYS[CFG.flight_quality_window]].flight_quality_trailing
    assert np.float64(_cache_trailing(series)).tobytes() == np.float64(last).tobytes()

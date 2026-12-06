"""The fixed-window replacements for the columns that accumulated from the series start (todo 44
group 2), against a plain per-window reference, and their start independence."""

from __future__ import annotations

import numpy as np
import pytest

from src.intelligence.features.kernels.price import (
    _ret_autocorr_series_full,
    _streak_length_series_full,
    _variance_ratio_series_full,
)
from src.intelligence.features.kernels.volume import _vwap_dev_sigma_series_full


def _closes(n: int, seed: int = 3) -> np.ndarray:
    return 100.0 * np.cumprod(1.0 + np.random.default_rng(seed).normal(0, 0.01, n))


@pytest.mark.parametrize("lag", [1, 5])
@pytest.mark.parametrize("use_abs", [False, True])
def test_the_autocorrelation_is_the_pearson_of_the_last_window_pairs(lag, use_abs):
    closes, window = _closes(200), 40
    got = _ret_autocorr_series_full(closes, lag, window, use_abs=use_abs)
    r = np.diff(np.log(closes))
    r = np.abs(r) if use_abs else r
    assert np.isnan(got[: lag + window]).all()
    for row in range(lag + window, len(closes)):
        j = row - 1  # the last log return of the window
        x = r[j - window + 1 - lag : j + 1 - lag]
        y = r[j - window + 1 : j + 1]
        assert got[row] == pytest.approx(np.corrcoef(x, y)[0, 1], abs=1e-9), row


def test_the_variance_ratio_is_the_lo_mackinlay_ratio_over_the_last_window():
    closes, window, n_window = _closes(300), 80, 5
    got = _variance_ratio_series_full(closes, n_window, window)
    r = np.diff(np.log(closes))
    assert np.isnan(got[:window]).all()
    for row in range(window, len(closes)):
        w = r[row - window : row]
        agg = np.array([w[k : k + n_window].sum() for k in range(window - n_window + 1)])
        assert got[row] == pytest.approx(agg.var() / (n_window * w.var()), rel=1e-9), row


def test_a_variance_ratio_window_that_holds_no_second_aggregate_raises():
    with pytest.raises(ValueError, match="must exceed"):
        _variance_ratio_series_full(_closes(100), 10, 10)


def test_the_streak_is_capped_and_agrees_from_a_later_start_after_the_cap():
    closes = _closes(400, seed=8)
    cap = 6
    full = _streak_length_series_full(closes, cap=cap)
    assert np.abs(full).max() <= cap
    assert np.abs(_streak_length_series_full(closes)).max() > cap  # the cap binds
    part = _streak_length_series_full(closes[100:], cap=cap)
    assert np.array_equal(full[100 + cap + 1 :], part[cap + 1 :])


def test_the_vwap_deviation_is_the_deviation_of_the_rolling_vwap_in_rolling_sigma():
    rng = np.random.default_rng(5)
    n, window = 150, 12
    closes = _closes(n, seed=5)
    highs, lows = closes * 1.002, closes * 0.998
    vols = rng.uniform(1e3, 1e5, n)
    got = _vwap_dev_sigma_series_full(closes, highs, lows, closes, vols, window)
    typical = (highs + lows + closes) / 3.0
    vwap = np.array(
        [
            (typical[i - window + 1 : i + 1] * vols[i - window + 1 : i + 1]).sum()
            / vols[i - window + 1 : i + 1].sum()
            for i in range(window - 1, n)
        ]
    )
    dev = closes[window - 1 :] - vwap
    assert np.isnan(got[: 2 * window - 2]).all()
    for row in range(2 * window - 2, n):
        k = row - (window - 1)
        d = dev[k - window + 1 : k + 1]
        assert got[row] == pytest.approx(dev[k] / d.std(), rel=1e-9), row


@pytest.mark.parametrize("start", [37, 101])
def test_every_fixed_window_value_agrees_from_a_later_start_bit_for_bit(start):
    rng = np.random.default_rng(13)
    n = 700
    closes = _closes(n, seed=13)
    highs, lows, vols = closes * 1.003, closes * 0.997, rng.uniform(1e3, 1e5, n)
    cases = {
        "autocorr": (lambda c, h, lo, v: _ret_autocorr_series_full(c, 5, 63), 5 + 63),
        "abs_autocorr": (lambda c, h, lo, v: _ret_autocorr_series_full(c, 1, 63, use_abs=True), 64),
        "variance_ratio": (lambda c, h, lo, v: _variance_ratio_series_full(c, 20, 252), 252),
        "vwap_dev": (lambda c, h, lo, v: _vwap_dev_sigma_series_full(c, h, lo, c, v, 20), 38),
    }
    for name, (fn, memory) in cases.items():
        full = fn(closes, highs, lows, vols)
        part = fn(closes[start:], highs[start:], lows[start:], vols[start:])
        assert np.array_equal(full[start + memory :], part[memory:], equal_nan=True), name
        assert np.isfinite(full[start + memory :]).any(), name

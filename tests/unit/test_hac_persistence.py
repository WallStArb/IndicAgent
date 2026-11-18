"""Persistence-widened HAC and timing tests (todo 586, design 2026-11-17)."""

import numpy as np
import pytest

from src.intelligence.research import timing_persistence as tp
from src.intelligence.research.timing import timing_test
from src.intelligence.research.timing_persistence import persistent_timing_test
from src.intelligence.statistics.hac import hac_mean_test, hac_total_test, newey_west_lag
from src.intelligence.statistics.hac_persistence import (
    persistent_mean_test,
    persistent_total_test,
    weight_persistence_lags,
)


def _ar1(rng, rows, names, tau):
    phi = np.exp(-1.0 / tau)
    out = np.zeros((rows, names))
    shock = rng.standard_normal((rows, names))
    for t in range(1, rows):
        out[t] = phi * out[t - 1] + np.sqrt(1 - phi**2) * shock[t]
    return out


def test_persistence_lags_white_is_zero_and_ar1_tracks_tau():
    rng = np.random.default_rng(0)
    assert weight_persistence_lags(rng.standard_normal((3000, 40))) == 0
    assert 37 <= weight_persistence_lags(_ar1(rng, 3000, 40, 50.0)) <= 63
    assert weight_persistence_lags(np.zeros((500, 3))) == 0
    assert weight_persistence_lags(np.ones((5, 3))) == 0


def test_zero_persistence_is_the_original_statistic_exactly():
    x = np.random.default_rng(3).standard_normal(800)
    assert persistent_mean_test(x, 0) == hac_mean_test(x)
    assert persistent_total_test(1.5, x, 800, 4, 0) == hac_total_test(1.5, x, 800, 4)


def test_persistence_widens_the_lag_and_the_standard_error():
    x = _ar1(np.random.default_rng(4), 3000, 1, 30.0)[:, 0]
    wide = persistent_mean_test(x, 30)
    assert wide.lag == newey_west_lag(3000) + 30
    assert wide.se > hac_mean_test(x).se
    assert wide.mean == hac_mean_test(x).mean


def _inputs(rows, names, tau, seed=0):
    rng = np.random.default_rng(seed)
    w = _ar1(rng, rows, names, tau) if tau else rng.standard_normal((rows, names))
    fwd = 0.01 * rng.standard_normal((rows, names))
    return w, fwd, np.ones(rows, bool), np.ones(rows, bool)


_KW = dict(warmup_sessions=10, memory_sessions=3, min_history_sessions=20)


@pytest.mark.parametrize("overlap", [0, 4])
def test_daily_zero_persistence_equals_the_member_statistic(overlap, monkeypatch):
    # P = 0 makes the new path timing_test's influence statistic exactly
    monkeypatch.setattr(tp, "weight_persistence_lags", lambda w: 0)
    w, fwd, has, trade = _inputs(900, 20, 0.0)
    new = persistent_timing_test(
        w, fwd, has, trade, bars_per_session=1, overlap_sessions=overlap, **_KW
    )
    old = timing_test(w, fwd, has, trade, bars_per_session=1, overlap_sessions=overlap, **_KW)
    assert new.hac == old.hac
    assert new.annualized_sharpe == old.annualized_sharpe


def test_intraday_zero_persistence_equals_the_original_statistic(monkeypatch):
    monkeypatch.setattr(tp, "weight_persistence_lags", lambda w: 0)
    bars = 7
    w, fwd, has, trade = _inputs(100 * bars, 10, 0.0)
    new = persistent_timing_test(w, fwd, has, trade, bars_per_session=bars, **_KW)
    old = timing_test(w, fwd, has, trade, bars_per_session=bars, **_KW)
    assert new.hac == old.hac


def test_persistent_weights_widen_the_lag_and_leave_the_series_alone():
    w, fwd, has, trade = _inputs(900, 20, 60.0)
    old = timing_test(w, fwd, has, trade, bars_per_session=1, overlap_sessions=0, **_KW)
    new = persistent_timing_test(w, fwd, has, trade, bars_per_session=1, **_KW)
    assert new.hac.lag > old.hac.lag
    assert new.hac.mean == pytest.approx(old.hac.mean, rel=1e-9)
    assert np.array_equal(new.series, old.series, equal_nan=True)

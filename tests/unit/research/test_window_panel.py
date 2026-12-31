"""The window price as a panel array: it travels, scales, masks and is probed like a price, and
the S1 target is built from it."""

import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest

from src.intelligence.research import dividends, guards, runner, transforms
from src.intelligence.research import panel as panel_mod
from src.intelligence.research.spec import TargetWindow
from src.intelligence.research.window_target import target_span

_N, _M, _WAIT, _H = 40, 3, 2, 2


def _panel(window=None, wait=_WAIT, member=None):
    rng = np.random.default_rng(1)
    close = 20.0 * np.exp(np.cumsum(rng.normal(0, 0.01, (_N, _M)), axis=0))
    base = panel_mod.daily_panel(
        close, opens=close.copy(), manifest={"target_window": {"exit_wait_sessions": wait}}
    )
    w = close * 1.001 if window is None else window
    return dataclasses.replace(base, window_price=w, member=member)


def test_the_window_price_is_a_checked_price_array():
    with pytest.raises(ValueError, match="window_price has shape"):
        _panel(np.ones((_N, _M + 1)))
    bad = _panel().window_price.copy()
    bad[3, 1] = 0.0
    with pytest.raises(runner.RunRefused, match="window_price"):
        runner._check_prices(_panel(bad))


def test_the_window_price_follows_a_name_selection_and_total_return():
    panel = _panel()
    one = panel_mod.select_symbols(panel, ["s1"])
    np.testing.assert_array_equal(one.window_price, panel.window_price[:, [1]])
    grid = dividends.no_dividends(panel)
    grid.div_yield[5, 0] = 0.1
    out = dividends.total_return(panel, grid, 0.5)
    np.testing.assert_allclose(out.window_price / panel.window_price, out.open / panel.open)


def test_no_window_price_before_first_membership_reaches_s1():
    member = np.ones((_N, _M), dtype=bool)
    member[:10, 2] = False
    seen = runner._s1_input(_panel(member=member))
    assert np.isnan(seen.window_price[:10, 2]).all()
    assert np.isfinite(seen.window_price[10:, 2]).all()


@pytest.fixture(autouse=True)
def _no_residualisation(monkeypatch):
    """S1 needs more history than this panel holds; the raw return is what is under test."""
    monkeypatch.setattr(
        transforms, "residual_returns", lambda raw, **k: SimpleNamespace(residual=raw)
    )


def _target(panel):
    return runner.compute_residuals(panel, horizon=_H, factor_spec=runner.FACTOR_SPECS["vintage_1"])


def test_the_target_is_built_from_the_window_price_not_the_open():
    panel = _panel()
    moved = dataclasses.replace(panel, open=panel.open * np.linspace(1.0, 2.0, _N)[:, None])
    assert np.isfinite(_target(panel).fwd).sum() > _N
    np.testing.assert_array_equal(_target(panel).fwd, _target(moved).fwd)
    assert np.isnan(_target(panel).fwd[-target_span(_H, _WAIT) :]).all()


def test_the_causality_probe_needs_the_whole_span():
    panel = _panel()
    window, close = panel.window_price.copy(), panel.close.copy()
    window[10 : 10 + _WAIT, 0] = np.nan  # no trade on those sessions: exits due there wait
    close[10 : 10 + _WAIT, 0] = np.nan
    panel = dataclasses.replace(panel, window_price=window, close=close)
    rows = np.arange(5, 20)

    def fwd(p):
        return _target(p).fwd

    span = target_span(_H, _WAIT)
    guards.causality_probe(fwd, panel, rows, seed=0, reach=span)
    with pytest.raises(Exception):
        guards.causality_probe(fwd, panel, rows, seed=0, reach=span - 1)


def test_the_loadings_lag_behind_the_exit_wait(monkeypatch):
    seen = {}

    def record(raw, **kwargs):
        seen.update(kwargs)
        return SimpleNamespace(residual=raw)

    monkeypatch.setattr(transforms, "residual_returns", record)
    _target(_panel())
    assert seen["horizon"] == _H + _WAIT


def test_the_panel_is_refused_over_a_ceiling_and_records_what_it_found():
    window = TargetWindow(
        rule="session_window",
        min_bar_share=0.2,
        exit_wait_sessions=_WAIT,
        max_late_exit_share=0.005,
        max_unpriced_share=0.02,
    )
    spec = SimpleNamespace(horizon=_H, panel=SimpleNamespace(target_window=window))
    out = runner._window_availability(spec, _panel())
    assert out.manifest["window_availability"]["by_year"]["2000"]["late_exit_share"] == 0.0
    panel = _panel()
    w, close = panel.window_price.copy(), panel.close.copy()
    w[10 : 10 + _WAIT, 0] = close[10 : 10 + _WAIT, 0] = np.nan
    with pytest.raises(runner.RunRefused, match="late exit share"):
        runner._window_availability(spec, dataclasses.replace(panel, window_price=w, close=close))


def test_only_a_window_book_hands_the_impact_and_shocks_their_inputs():
    target = SimpleNamespace(exit_wait_sessions=_WAIT)
    spec = SimpleNamespace(horizon=_H, panel=SimpleNamespace(target_window=target))
    panel = _panel()
    got = runner._promotion_inputs(spec, panel)
    assert got["close"] is panel.close
    assert got["exit_cases"]["stopped_trading"].shape == (_N, _M)
    plain = SimpleNamespace(horizon=_H, panel=SimpleNamespace(target_window=None))
    assert runner._promotion_inputs(plain, panel) == {}

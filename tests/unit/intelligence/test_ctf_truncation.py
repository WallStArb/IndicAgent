"""The HTF-builder pass-throughs reach back only their declared window (todo 601 design, group B).

`ctf_vwap_align` is the sign of the close against a VWAP over the last `ctf_vwap_window` HTF bars,
so its value at the last bar is bit-identical when the builder runs on only the last `window`
bars, and one bar fewer loses it. `ctf_momentum` restarts its Wilder seed `ctf_momentum_horizon`
bars back (see the momentum test below).
"""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from src.intelligence.features.contract.registry import default_registry
from src.intelligence.features.kernels.cross_tf import _build_ctf_series

CFG = SimpleNamespace(rsi_mid_period=14, ctf_vwap_window=20, ctf_momentum_horizon=252)
N = 700


def _bars(seed: int) -> list[dict]:
    rng = np.random.default_rng(seed)
    close = 100 * np.exp(np.cumsum(rng.standard_normal(N) * 0.01))
    return [
        {
            "ts": k,
            "close": float(c),
            "high": float(c * 1.01),
            "low": float(c * 0.99),
            "volume": float(rng.integers(1000, 5000)),
        }
        for k, c in enumerate(close)
    ]


def _same(a: float, b: float) -> bool:
    return a == b or (np.isnan(a) and np.isnan(b))


def _last(bars: list[dict], field: str) -> float:
    return getattr(_build_ctf_series(bars, CFG)[bars[-1]["ts"]], field)


@pytest.mark.parametrize("seed", range(4))
def test_vwap_align_needs_exactly_its_window(seed: int) -> None:
    bars = _bars(seed)
    window = CFG.ctf_vwap_window
    assert (
        default_registry().by_output("ctf_vwap_align").builder_reach["ctf_vwap_align"](CFG)
        == window
    )
    full = _last(bars, "ctf_vwap_align")
    assert full in (-1.0, 0.0, 1.0)
    assert _same(_last(bars[-window:], "ctf_vwap_align"), full)
    assert _same(_last(bars[-(window + 1) :], "ctf_vwap_align"), full)
    assert np.isnan(_last(bars[-(window - 1) :], "ctf_vwap_align"))  # a partial window is NaN


def test_htf_last_log_ret_reads_two_bars() -> None:
    bars = _bars(0)
    assert _last(bars[-2:], "htf_last_log_ret") == _last(bars, "htf_last_log_ret")


def test_the_window_builder_kernel_matches_the_series_it_replaced() -> None:
    kernel = default_registry().by_name("ctf_window_source")
    bars = _bars(1)
    x = {f: np.array([b[f] for b in bars]) for f in ("close", "high", "low", "volume")}
    out = kernel.compute(x, CFG)
    series = _build_ctf_series(bars, CFG)
    want_v = np.array([series[k].ctf_vwap_align for k in range(N)])
    want_r = np.array([series[k].htf_last_log_ret for k in range(N)])
    np.testing.assert_array_equal(out["_ctf_vwap_align_src"], want_v)
    np.testing.assert_array_equal(out["_htf_last_log_ret_src"], want_r)


# ctf_momentum: the Wilder recursion restarts `ctf_momentum_horizon` bars back at every bar.
H = CFG.ctf_momentum_horizon


@pytest.mark.parametrize("seed", range(4))
def test_momentum_is_truncation_invariant_at_its_horizon(seed: int) -> None:
    bars = _bars(seed)
    assert default_registry().by_output("ctf_momentum").builder_reach["ctf_momentum"](CFG) == H
    full = _last(bars, "ctf_momentum")
    assert np.isfinite(full)
    assert _last(bars[-(H + 1) :], "ctf_momentum") == full  # H + 1 closes: bit-identical
    assert _last(bars[-(H + 50) :], "ctf_momentum") == full
    assert _last(bars[-H:], "ctf_momentum") != full  # one close short: the seed moves


def test_momentum_agrees_with_the_unbounded_rsi_to_the_declared_truncation() -> None:
    """The restart changes every value from bar H on by the truncated seed weight, about 2.2e-8
    relative at period 14 and horizon 252 (in RSI points on the normalized scale); earlier bars
    are bit-identical to the unbounded recursion."""
    from src.intelligence.features.kernels._primitives import (
        wilder_rsi_restarted_series,
        wilder_rsi_series,
    )

    closes = np.array([b["close"] for b in _bars(2)])
    old = wilder_rsi_series(closes, 14)
    new = wilder_rsi_restarted_series(closes, 14, H)
    np.testing.assert_array_equal(old[:H], new[:H])
    assert np.nanmax(np.abs(new[H:] - old[H:]) / 100.0) < 1e-6
    assert np.any(new[H:] != old[H:])  # the definition moved


def test_the_momentum_kernel_matches_the_series_and_a_stalled_seed_is_nan() -> None:
    from src.intelligence.features.kernels._primitives import wilder_rsi_restarted_series

    kernel = default_registry().by_name("ctf_rsi_source")
    bars = _bars(3)
    out = kernel.compute({"close": np.array([b["close"] for b in bars])}, CFG)
    series = _build_ctf_series(bars, CFG)
    np.testing.assert_array_equal(
        out["_ctf_momentum_src"], np.array([series[k].ctf_momentum for k in range(N)])
    )
    flat = np.concatenate([np.full(60, 5.0), np.linspace(5, 9, 400)])
    rsi = wilder_rsi_restarted_series(flat, 14, 30)
    assert np.isnan(rsi[30:59]).all()  # a window with no change at all has no RSI (0/0)
    assert rsi[70] == 100.0  # gains and no losses is a measured 100
    with pytest.raises(ValueError, match="exceed"):
        wilder_rsi_restarted_series(flat, 14, 14)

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

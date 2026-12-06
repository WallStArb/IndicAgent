"""The anchored kernels (session_vp, session_levels, above_wk_vwap) depend on where the series
starts only through their session or week anchor: a replay from a later start agrees with the full
replay, bit for bit, once `anchored_reach` bars have passed (todo 44 group 1; the reach is
declared per timeframe by the registry and measured here on regular-session bars)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from src.intelligence.features.contract.registry import compute_kernels, default_registry
from tests.unit.intelligence import kernel_parity_reference as ref

_TF_MINUTES = {"5m": 5, "15m": 15, "1h": 60, "1d": 390}
_SESSIONS = {"5m": 60, "15m": 90, "1h": 170, "1d": 700}
_ANCHORED_KERNELS = ("session_vp", "session_levels", "calendar_above_wk_vwap")


def _outputs() -> list[str]:
    registry = default_registry()
    return [
        o
        for name in _ANCHORED_KERNELS
        for o in next(k for k in registry.kernels if k.name == name).outputs
        if not o.startswith("_")
    ]


def _session_bars(tf: str, sessions: int, seed: int = 11) -> dict[str, np.ndarray]:
    """Regular-session bars (13:30 to 20:00 UTC, weekdays) of a random walk."""
    step = _TF_MINUTES[tf]
    per_session = -(-390 // step)
    stamps: list[datetime] = []
    day = datetime(2025, 3, 3, 13, 30, tzinfo=UTC)
    while len(stamps) < sessions * per_session:
        if day.weekday() < 5:
            stamps += [day + timedelta(minutes=step * k) for k in range(per_session)]
        day += timedelta(days=1)
    n = len(stamps)
    rng = np.random.default_rng(seed)
    close = 100.0 * np.cumprod(1.0 + rng.normal(0, 0.002, n))
    spread = close * rng.uniform(0.0005, 0.004, n)
    open_ = close * (1.0 + rng.normal(0, 0.001, n))
    high = np.maximum(close + spread, np.maximum(open_, close))
    low = np.minimum(close - spread, np.minimum(open_, close))
    inputs: dict[str, np.ndarray] = {
        "ts": np.array([int(t.timestamp()) * 10**9 for t in stamps], dtype=np.int64),
        "open": open_,
        "high": high,
        "low": low,
        "close": close,
        "volume": rng.uniform(1e5, 1e7, n),
        "volume_basis": np.ones(n, dtype=np.int64),
        "symbol": np.array(["SYN"] * n, dtype=object),
        "tf": np.array([tf] * n, dtype=object),
    }
    for external in default_registry().external_inputs:
        if external.name.startswith("ext_"):
            inputs[external.name] = np.zeros(n)
    return inputs


def _tail(inputs: dict[str, np.ndarray], start: int) -> dict[str, np.ndarray]:
    n = len(inputs["close"])
    return {
        k: v[start:] if getattr(v, "ndim", 0) >= 1 and len(v) == n else v for k, v in inputs.items()
    }


@pytest.mark.parametrize("tf", ["5m", "15m", "1h", "1d"])
def test_a_later_start_agrees_bit_for_bit_after_the_declared_reach(tf):
    config = ref.build_config(ref.load_manifest()["real_config"])
    registry = default_registry()
    outputs = _outputs()
    inputs = _session_bars(tf, _SESSIONS[tf])
    per_session = -(-390 // _TF_MINUTES[tf])
    start = 5 * per_session  # a session open, a week in
    full = compute_kernels(registry, inputs, config, outputs)
    part = compute_kernels(registry, _tail(inputs, start), config, outputs)
    checked = 0
    for output in outputs:
        reach = registry.anchored_reach(output, config, tf)
        first = start + reach
        assert first < len(inputs["close"]), f"{tf}: the series is too short to test {output}"
        assert np.array_equal(
            full[output][first:], part[output][first - start :], equal_nan=True
        ), f"{output} on {tf} still differs at the declared reach {reach}"
        checked += 1
    assert checked == len(outputs) == 26


def test_the_reach_is_not_loose_for_the_atr_free_columns_and_not_short_for_the_rest():
    """The declared reach covers each column; for a column that reads no normalizer the first
    agreeing row is within one anchored period of the start."""
    config = ref.build_config(ref.load_manifest()["real_config"])
    registry = default_registry()
    inputs = _session_bars("5m", 60)
    per_session = 78
    start = 5 * per_session
    outputs = ["va_position", "in_lvn", "gap_filled"]
    full = compute_kernels(registry, inputs, config, outputs)
    part = compute_kernels(registry, _tail(inputs, start), config, outputs)
    for output in outputs:
        agree = np.array_equal(
            full[output][start + per_session :], part[output][per_session:], equal_nan=True
        )
        assert agree, f"{output} should agree one session after the start"

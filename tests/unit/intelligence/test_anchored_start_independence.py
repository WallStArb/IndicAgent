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
@pytest.mark.parametrize("sessions_in", [5, 8])  # a Monday open, and a mid-week open
def test_a_later_start_agrees_bit_for_bit_after_the_declared_reach(tf, sessions_in):
    config = ref.build_config(ref.load_manifest()["real_config"])
    registry = default_registry()
    outputs = [o for o in _outputs() if o not in registry.not_applicable_outputs(tf)]
    inputs = _session_bars(tf, _SESSIONS[tf])
    per_session = -(-390 // _TF_MINUTES[tf])
    start = sessions_in * per_session  # a session open
    full = compute_kernels(registry, inputs, config, outputs)
    part = compute_kernels(registry, _tail(inputs, start), config, outputs)
    for output in outputs:
        reach = registry.anchored_reach(output, config, tf)
        first = start + reach
        assert first < len(inputs["close"]), f"{tf}: the series is too short to test {output}"
        after = full[output][first:]
        assert np.isfinite(after).any(), f"{output} on {tf} is all NaN after its reach: no test"
        assert np.array_equal(
            after, part[output][first - start :], equal_nan=True
        ), f"{output} on {tf} still differs at the declared reach {reach}"
    assert len(outputs) == (26 if tf != "1d" else 12)


def test_every_anchored_member_has_a_reach_on_every_timeframe():
    config = ref.build_config(ref.load_manifest()["real_config"])
    registry = default_registry()
    members = [o for o in registry.feature_columns() if registry.is_anchored_member(o)]
    assert sorted(members) == sorted(_outputs())
    for tf in ("1d", "1h", "15m", "5m"):
        assert all(registry.anchored_reach(o, config, tf) > 0 for o in members)


def test_the_rebuild_masks_an_anchored_column_inside_its_reach():
    from services.backfill_feature_factory import column_warmup_bars, stored_first_row

    config = ref.build_config(ref.load_manifest()["real_config"])
    registry = default_registry()
    warm = column_warmup_bars(registry, ["va_position", "weekly_pivot_dist_atr"], config, "5m")
    assert warm == {
        c: registry.anchored_reach(c, config, "5m")
        for c in ("va_position", "weekly_pivot_dist_atr")
    }
    assert stored_first_row(registry, "va_position", config, "5m") == warm["va_position"]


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


def _anchored_probe_registry(*, reads: str | None = None, declares: bool = False):
    """The default registry plus a probe copy of the weekly anchored kernel that reads a builder
    pass-through (`reads`) or declares a builder_reach of its own (`declares`)."""
    import dataclasses

    from src.intelligence.features.contract.registry import KernelRegistry

    registry = default_registry()
    base = next(k for k in registry.kernels if k.name == "calendar_above_wk_vwap")
    probe = dataclasses.replace(
        base,
        name="probe_anchored",
        outputs=("probe_a",),
        inputs=(*base.inputs, *([reads] if reads else [])),
        zero_is_state=frozenset({"probe_a"}),
        anchor_periods={"probe_a": 0},
        builder_reach={"probe_a": lambda config: 5} if declares else {},
        origin="t",
        module="t",
    )
    return KernelRegistry.from_kernels([*registry.kernels, probe], registry.external_inputs)


@pytest.mark.parametrize("reads, declares", [(None, False), ("hyg_lqd_ret_z", False), (None, True)])
def test_an_anchored_column_with_a_builder_reach_is_refused_not_given_the_anchored_reach(
    reads: str | None, declares: bool
) -> None:
    """Todo 723 integration: the anchored early return of `column_memory_bars` must never hand
    back the anchored reach for a column that reads or declares a builder_reach (the builder's
    daily-row window would be dropped silently)."""
    from src.intelligence.features.contract.registry import KernelRegistryError
    from src.intelligence.research.feature_inputs import column_memory_bars
    from tests.unit.intelligence.test_feature_memory_reach import CONFIG

    registry = _anchored_probe_registry(reads=reads, declares=declares)
    if not (reads or declares):
        assert column_memory_bars("probe_a", CONFIG, registry, "1h") > 0  # control: admitted
        return
    with pytest.raises(KernelRegistryError, match="builder_reach"):
        column_memory_bars("probe_a", CONFIG, registry, "1h")

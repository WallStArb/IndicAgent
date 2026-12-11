"""The segment block of one scored attempt and the volatility-state axis (todo 747, Tasks 5 and 6).
Synthetic arrays only: the block adds up to the pooled statistic on every axis, never moves it,
reads row d of the stored state only, and refuses a third state."""

import numpy as np
import pytest

from src.intelligence.research.segments import (
    UNCLASSIFIED,
    HacRule,
    SegmentConfig,
    disclosure_block,
    state_labels,
)
from src.intelligence.research.timing import timing_series

STATES = ("calm", "turbulent")
_KW = dict(warmup_sessions=10, memory_sessions=5)
CONFIG = SegmentConfig(
    liquidity_window_sessions=20, idio_vol_window_sessions=20, min_names=10, min_tested_sessions=20
)


def _inputs(seed=0, s_n=200, m=30, bps=1):
    rng = np.random.default_rng(seed)
    n = s_n * bps
    trade = np.ones(n, dtype=bool)
    trade[:3] = False
    return dict(
        close=rng.uniform(5, 100, (s_n, m)),
        volume=rng.uniform(1e3, 1e6, (s_n, m)),
        residual_daily=rng.normal(0, 0.02, (s_n, m)),
        session_has_position=np.ones(s_n, dtype=bool),
        weights=rng.normal(size=(n, m)),
        fwd=rng.normal(0, 0.01, (n, m)),
        has_position=rng.random(n) > 0.1,
        trade=trade,
        rule=HacRule("timing"),
        bars_per_session=bps,
        **_KW,
    )


def _stored(shape, seed=1):
    rng = np.random.default_rng(seed)
    out = np.array(STATES, dtype=object)[rng.integers(0, 2, shape)]
    out[rng.random(shape) < 0.1] = None
    return out


def test_state_labels_index_the_declared_states_and_leave_missing_unclassified():
    stored = np.array([["calm", None, "turbulent", ""]], dtype=object)
    labels = state_labels(stored, STATES)
    np.testing.assert_array_equal(labels, [[0, UNCLASSIFIED, 1, UNCLASSIFIED]])
    assert labels.dtype == np.int8


def test_a_value_outside_the_declared_states_refuses():
    with pytest.raises(ValueError, match="elevated"):
        state_labels(np.array([["calm", "elevated"]], dtype=object), STATES)
    with pytest.raises(ValueError):
        state_labels(np.array([["calm"]], dtype=object), ("calm", "calm"))


def test_the_state_label_at_row_d_reads_row_d_of_the_stored_column_only():
    stored = _stored((120, 6))
    base = state_labels(stored, STATES)
    changed = stored.copy()
    changed[61:] = np.array(STATES, dtype=object)[np.random.default_rng(5).integers(0, 2, (59, 6))]
    np.testing.assert_array_equal(state_labels(changed, STATES)[:61], base[:61])
    # one value present in the window does not renumber it
    only_turbulent = np.array([["turbulent", None]], dtype=object)
    np.testing.assert_array_equal(state_labels(only_turbulent, STATES), [[1, UNCLASSIFIED]])


@pytest.mark.parametrize("bps", [1, 4])
def test_every_axis_adds_up_to_the_pooled_series(bps):
    inp = _inputs(bps=bps)
    s_n, m = inp["close"].shape
    block = disclosure_block(CONFIG, state=(_stored((s_n, m)), STATES), **inp)
    assert [a["axis"] for a in block["axes"]] == ["liquidity", "idio_vol", "volatility_state"]
    terms_kw = dict(bars_per_session=bps, **_KW, min_history_sessions=60)
    pooled = timing_series(
        inp["weights"], inp["fwd"], inp["has_position"], inp["trade"], **terms_kw
    )
    n_tested = int(np.isfinite(pooled).sum())
    for axis in block["axes"]:
        assert axis["tested_sessions"] == n_tested
        assert axis["pooled_mean"] == pytest.approx(float(np.nanmean(pooled)), rel=1e-9)
        total = sum(row["mean"] for row in axis["rows"])
        assert total == pytest.approx(axis["pooled_mean"], rel=1e-9, abs=1e-12)
    assert len(block["axes"][2]["rows"]) == len(STATES) + 1


def test_the_block_leaves_the_pooled_inputs_untouched():
    inp = _inputs(seed=3)
    before = {k: v.copy() for k, v in inp.items() if isinstance(v, np.ndarray)}
    disclosure_block(CONFIG, **inp)
    for key, value in before.items():
        np.testing.assert_array_equal(inp[key], value)


def test_the_block_without_state_has_two_axes_and_an_overlap():
    block = disclosure_block(CONFIG, **_inputs(seed=4))
    assert [a["axis"] for a in block["axes"]] == ["liquidity", "idio_vol"]
    assert block["overlap"]["labels"] == [0, 1, 2, UNCLASSIFIED]
    assert block["config"]["min_names"] == 10


def test_a_nan_state_reads_as_unclassified():
    stored = np.array([["calm", float("nan"), "turbulent"]], dtype=object)
    np.testing.assert_array_equal(state_labels(stored, STATES), [[0, UNCLASSIFIED, 1]])


def test_the_state_axis_records_which_code_is_which_state():
    inp = _inputs(seed=6)
    s_n, m = inp["close"].shape
    block = disclosure_block(CONFIG, state=(_stored((s_n, m)), STATES), **inp)
    assert block["axes"][2]["states"] == list(STATES)
    assert "states" not in block["axes"][0]


def test_an_intraday_attempt_takes_the_label_through_the_previous_session(monkeypatch):
    from src.intelligence.research import segments as seg

    seen: dict[str, np.ndarray] = {}
    real = seg.segment_table

    def spy(*args, **kwargs):
        seen[kwargs["axis"]] = args[4]
        return real(*args, **kwargs)

    monkeypatch.setattr(seg, "segment_table", spy)
    daily = _inputs(seed=7)
    s_n, m = daily["close"].shape
    disclosure_block(CONFIG, **daily)
    daily_labels = dict(seen)
    intraday = _inputs(seed=7, bps=4)
    intraday.update({k: daily[k] for k in ("close", "volume", "residual_daily")})
    disclosure_block(CONFIG, **intraday)
    for axis in ("liquidity", "idio_vol"):
        np.testing.assert_array_equal(seen[axis][1:], daily_labels[axis][:-1])
        assert (seen[axis][0] == UNCLASSIFIED).all()
    # changing session d's own inputs never moves the label rows that session d's bars read
    d = 120
    changed = {k: v.copy() if isinstance(v, np.ndarray) else v for k, v in intraday.items()}
    changed["close"][d] *= 7.0
    changed["residual_daily"][d] += 0.5
    base = {axis: seen[axis].copy() for axis in ("liquidity", "idio_vol")}
    disclosure_block(CONFIG, **changed)
    for axis in base:
        np.testing.assert_array_equal(seen[axis][: d + 1], base[axis][: d + 1])


def test_the_block_runs_under_the_influence_rule_and_passes_the_history_floor_through():
    inp = _inputs(seed=10)
    inp["rule"] = HacRule("influence", overlap_lags=4)
    block = disclosure_block(CONFIG, min_history_sessions=30, **inp)
    pooled = timing_series(
        inp["weights"],
        inp["fwd"],
        inp["has_position"],
        inp["trade"],
        bars_per_session=1,
        min_history_sessions=30,
        **_KW,
    )
    assert block["axes"][0]["series"] == "influence"
    assert block["axes"][0]["tested_sessions"] == int(np.isfinite(pooled).sum())

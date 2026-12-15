"""Segment labels (todo 747, Task 1): the liquidity and idiosyncratic-volatility variables and the
tercile split. Point in time, masked until the trailing window is full, ties by symbol order."""

import numpy as np
import pytest

from src.intelligence.research.segments import (
    UNCLASSIFIED,
    idio_vol_variable,
    liquidity_variable,
    tercile_labels,
)


def _panel(n: int = 90, m: int = 40, seed: int = 0):
    rng = np.random.default_rng(seed)
    close = np.exp(rng.normal(3.0, 0.5, (1, m)) + np.cumsum(rng.normal(0, 0.01, (n, m)), axis=0))
    volume = rng.lognormal(10.0, 1.0, (n, m))
    residual = rng.normal(0, 0.02, (n, m)) * rng.uniform(0.5, 2.0, (1, m))
    return close, volume, residual


def test_liquidity_is_the_trailing_median_of_dollar_volume():
    close, volume, _ = _panel(n=12, m=3)
    got = liquidity_variable(close, volume, window=5)
    assert np.isnan(got[:4]).all()
    for d in range(4, 12):
        np.testing.assert_array_equal(
            got[d], np.median(close[d - 4 : d + 1] * volume[d - 4 : d + 1], axis=0)
        )


def test_idio_vol_is_the_trailing_sample_sd_of_the_residual():
    _, _, residual = _panel(n=12, m=3)
    got = idio_vol_variable(residual, window=5)
    assert np.isnan(got[:4]).all()
    for d in range(4, 12):
        np.testing.assert_allclose(
            got[d], np.std(residual[d - 4 : d + 1], axis=0, ddof=1), rtol=1e-14
        )


@pytest.mark.parametrize("which", ["liquidity", "idio_vol"])
def test_a_short_or_holed_window_is_masked_not_computed_from_fewer_sessions(which):
    close, volume, residual = _panel(n=20, m=2)
    residual[:8, 1] = np.nan  # name 1 lists at row 8
    volume[:8, 1] = np.nan
    residual[14, 0] = np.nan  # name 0 has one missing bar at row 14
    volume[14, 0] = np.nan
    window = 5
    got = (
        liquidity_variable(close, volume, window=window)
        if which == "liquidity"
        else idio_vol_variable(residual, window=window)
    )
    # name 1: first full window ends at row 8 + window - 1
    assert np.isnan(got[: 8 + window - 1, 1]).all()
    assert np.isfinite(got[8 + window - 1 :, 1]).all()
    # name 0: every window that holds row 14 is masked, the rest are finite
    holed = np.zeros(20, dtype=bool)
    holed[14 : 14 + window] = True
    holed[: window - 1] = True
    assert np.isnan(got[holed, 0]).all()
    assert np.isfinite(got[~holed, 0]).all()


@pytest.mark.parametrize("which", ["liquidity", "idio_vol"])
def test_the_variable_at_row_d_reads_bars_through_d_only(which):
    close, volume, residual = _panel(n=90, m=40, seed=3)

    def variable(c, v, r):
        if which == "liquidity":
            return liquidity_variable(c, v, window=60)
        return idio_vol_variable(r, window=60)

    base = variable(close, volume, residual)
    for d in (59, 70, 88):
        c, v, r = close.copy(), volume.copy(), residual.copy()
        rng = np.random.default_rng(d)
        c[d + 1 :] = rng.uniform(1, 500, c[d + 1 :].shape)
        v[d + 1 :] = rng.uniform(1, 1e7, v[d + 1 :].shape)
        r[d + 1 :] = rng.normal(0, 1, r[d + 1 :].shape)
        np.testing.assert_array_equal(variable(c, v, r)[: d + 1], base[: d + 1])


def test_labels_split_each_row_into_terciles_by_rank():
    variable = np.array([[5.0, 1.0, 3.0, 2.0, 6.0, 4.0]])
    labels = tercile_labels(variable, np.ones(1, dtype=bool), min_names=6)
    np.testing.assert_array_equal(labels, [[2, 0, 1, 0, 2, 1]])
    assert labels.dtype == np.int8


def test_labels_are_point_in_time():
    close, volume, _ = _panel(n=90, m=40, seed=5)
    has = np.ones(90, dtype=bool)
    base = tercile_labels(liquidity_variable(close, volume, window=60), has, min_names=30)
    d = 75
    v = volume.copy()
    v[d + 1 :] *= np.random.default_rng(1).uniform(0.01, 100, v[d + 1 :].shape)
    moved = tercile_labels(liquidity_variable(close, v, window=60), has, min_names=30)
    np.testing.assert_array_equal(moved[: d + 1], base[: d + 1])


def test_rows_before_the_window_fills_are_unclassified():
    close, volume, _ = _panel(n=90, m=40, seed=6)
    labels = tercile_labels(
        liquidity_variable(close, volume, window=60), np.ones(90, dtype=bool), min_names=30
    )
    assert (labels[:59] == UNCLASSIFIED).all()
    assert (labels[59:] != UNCLASSIFIED).all()


def test_ties_are_ordered_by_symbol_order():
    variable = np.ones((1, 9))
    labels = tercile_labels(variable, np.ones(1, dtype=bool), min_names=9)
    np.testing.assert_array_equal(labels, [[0, 0, 0, 1, 1, 1, 2, 2, 2]])
    variable = np.array([[2.0, 1.0, 2.0, 1.0, 2.0, 1.0]])
    labels = tercile_labels(variable, np.ones(1, dtype=bool), min_names=6)
    np.testing.assert_array_equal(labels, [[1, 0, 2, 0, 2, 1]])


@pytest.mark.parametrize(("eligible", "split"), [(29, False), (30, True)])
def test_min_names_boundary(eligible, split):
    variable = np.full((1, 35), np.nan)
    variable[0, :eligible] = np.arange(eligible, dtype=float)
    labels = tercile_labels(variable, np.ones(1, dtype=bool), min_names=30)
    if split:
        assert (labels[0, :eligible] != UNCLASSIFIED).all()
        assert np.bincount(labels[0, :eligible]).tolist() == [10, 10, 10]
    else:
        assert (labels == UNCLASSIFIED).all()
    assert (labels[0, eligible:] == UNCLASSIFIED).all()


def test_rows_and_names_without_a_position_are_unclassified():
    variable = np.tile(np.arange(9, dtype=float), (3, 1))
    has_row = np.array([True, False, True])
    labels = tercile_labels(variable, has_row, min_names=3)
    assert (labels[1] == UNCLASSIFIED).all()
    assert (labels[[0, 2]] != UNCLASSIFIED).all()
    has_cell = np.ones((3, 9), dtype=bool)
    has_cell[0, :3] = False  # three names carry no position on row 0
    labels = tercile_labels(variable, has_cell, min_names=3)
    assert (labels[0, :3] == UNCLASSIFIED).all()
    np.testing.assert_array_equal(labels[0, 3:], [0, 0, 1, 1, 2, 2])


def test_label_rejects_a_has_position_of_the_wrong_shape():
    with pytest.raises(ValueError, match="has_position"):
        tercile_labels(np.ones((3, 4)), np.ones(4, dtype=bool), min_names=1)


def test_window_must_be_at_least_two_for_the_sd():
    with pytest.raises(ValueError, match="window"):
        idio_vol_variable(np.ones((5, 2)), window=1)


def test_daily_variables_on_an_intraday_grid_aggregate_each_session():
    from src.intelligence.research.segments import daily_variables, session_has_position

    close = np.arange(1.0, 9.0).reshape(8, 1)
    volume = np.array([[1.0], [2.0], [np.nan], [4.0], [np.nan], [np.nan], [np.nan], [np.nan]])
    bar = np.array([[0.1], [0.2], [0.3], [0.4], [0.1], [np.nan], [0.1], [0.1]])
    c, v, r = daily_variables(close, volume, bar, 4)
    assert c.ravel().tolist() == [4.0, 8.0]
    assert v[0, 0] == 7.0 and np.isnan(v[1, 0])  # a session with no volume is NaN, never 0
    assert r[0, 0] == pytest.approx(1.0) and np.isnan(r[1, 0])  # a partial session is unclassified
    flag = np.array([False, True, False, False, False, False, False, False])
    assert session_has_position(flag, 4).tolist() == [True, False]
    assert daily_variables(close, volume, bar, 1)[0] is close


def test_intraday_labels_of_a_session_read_only_earlier_sessions():
    from src.intelligence.research.segments import SegmentConfig, attempt_segments, hac_rule

    rng = np.random.default_rng(3)
    bps, sessions, m = 4, 120, 12
    n = bps * sessions
    kw = dict(
        close=100 + rng.random((n, m)),
        residual_bar=rng.normal(0, 0.01, (n, m)),
        weights=rng.normal(size=(n, m)),
        fwd=rng.normal(0, 0.01, (n, m)),
        has_position=np.ones(n, dtype=bool),
        trade=np.ones(n, dtype=bool),
        bars_per_session=bps,
        warmup_sessions=5,
        memory_sessions=5,
        rule=hac_rule("e17", bars_per_session=bps, overlap_sessions=None),
    )
    config = SegmentConfig(10, 10, 3, 10)
    volume = rng.random((n, m)) + 1
    changed = volume.copy()
    changed[-bps:] *= 1e6  # the last session's volume moves every liquidity rank
    a = attempt_segments(config, volume=volume, **kw)
    b = attempt_segments(config, volume=changed, **kw)
    assert a == b


def _state_kw(sessions=140, m=12, seed=5):
    from src.intelligence.research.segments import SegmentConfig, hac_rule

    rng = np.random.default_rng(seed)
    kw = dict(
        close=100 + rng.random((sessions, m)),
        volume=rng.random((sessions, m)) + 1,
        residual_bar=rng.normal(0, 0.01, (sessions, m)),
        weights=rng.normal(size=(sessions, m)),
        fwd=rng.normal(0, 0.01, (sessions, m)),
        has_position=np.ones(sessions, dtype=bool),
        trade=np.ones(sessions, dtype=bool),
        bars_per_session=1,
        warmup_sessions=5,
        memory_sessions=5,
        rule=hac_rule("e17", bars_per_session=1, overlap_sessions=None),
    )
    states = rng.random((sessions, m))  # the turbulent probability
    states[rng.random((sessions, m)) < 0.05] = np.nan
    return SegmentConfig(10, 10, 3, 10), kw, states


def test_the_state_axis_is_additive_unclassified_where_unstored_and_names_its_states():
    from src.intelligence.research.segments import STATE_AXIS, attempt_segments

    config, kw, states = _state_kw()
    block = attempt_segments(config, states=states, calm_states=1.0 - states, **kw)
    table = next(t for t in block["axes"] if t["axis"] == STATE_AXIS)
    assert table["label_names"] == ["calm", "turbulent"] and "direction" in table["note"]
    assert [r["label"] for r in table["rows"]] == [0, 1, -1]
    assert sum(r["mean"] for r in table["rows"]) == pytest.approx(table["pooled_mean"], abs=1e-12)
    unstored = table["rows"][-1]["name_days"]
    assert unstored >= int(np.isnan(states).sum()) // 2  # NaN cells are unclassified


def _intraday_state_kw(bps=4):
    from src.intelligence.research.segments import hac_rule

    config, kw, states = _state_kw()
    rng = np.random.default_rng(9)
    n, m = states.shape[0] * bps, states.shape[1]
    kw.update(
        close=np.repeat(kw["close"], bps, axis=0),
        volume=np.repeat(kw["volume"], bps, axis=0),
        residual_bar=rng.normal(0, 0.01, (n, m)),
        weights=rng.normal(size=(n, m)),
        fwd=rng.normal(0, 0.01, (n, m)),
        has_position=np.ones(n, dtype=bool),
        trade=np.ones(n, dtype=bool),
        bars_per_session=bps,
        rule=hac_rule("e17", bars_per_session=bps, overlap_sessions=None),
    )
    return config, kw, states


def test_the_state_axis_adds_up_on_an_intraday_grid():
    from src.intelligence.research.segments import STATE_AXIS, attempt_segments

    config, kw, states = _intraday_state_kw()
    block = attempt_segments(config, states=states, calm_states=1.0 - states, **kw)
    table = next(t for t in block["axes"] if t["axis"] == STATE_AXIS)
    assert sum(r["mean"] for r in table["rows"]) == pytest.approx(table["pooled_mean"], abs=1e-12)


def test_the_state_of_session_s_reaches_session_s_plus_one_on_an_intraday_grid():
    """Only session s + 1 carries weight; session s is the only turbulent one. The label formed
    through s places the bars of s + 1, so the turbulent row holds the whole statistic and the
    calm row none. A same-session label (no lag) would put the weight in the calm row."""
    from src.intelligence.research.segments import STATE_AXIS, attempt_segments

    config, kw, states = _intraday_state_kw()
    bps, s_turbulent = kw["bars_per_session"], 100
    sessions, m = states.shape
    turbulent = np.full((sessions, m), 0.1)
    turbulent[s_turbulent] = 0.9
    weights = np.zeros_like(kw["weights"])
    first = (s_turbulent + 1) * bps
    weights[first : first + bps] = np.random.default_rng(3).normal(size=(bps, m))
    kw["weights"] = weights
    block = attempt_segments(config, states=turbulent, calm_states=1.0 - turbulent, **kw)
    rows = {
        r["label"]: r for r in next(t for t in block["axes"] if t["axis"] == STATE_AXIS)["rows"]
    }
    assert rows[1]["active_sessions"] == 1 and rows[1]["mean"] != 0.0 and rows[0]["mean"] == 0.0


def test_the_state_is_turbulent_above_half_and_unclassified_without_a_probability():
    from src.intelligence.research.segments import state_codes

    just_above = np.nextafter(np.float32(0.5), np.float32(1))
    probability = np.array([[0.0, 0.5, just_above, 1.0, np.nan]], dtype=np.float32)
    codes, names = state_codes(probability, 1.0 - probability)
    assert codes.tolist() == [[0, 0, 1, 1, UNCLASSIFIED]]
    assert names == ("calm", "turbulent")


def test_a_stored_state_label_array_refuses():
    from src.intelligence.research.segments import state_codes

    with pytest.raises(ValueError, match="turbulent probability"):
        state_codes(
            np.array([["calm", "turbulent"]], dtype=object),
            np.array([["calm", "turbulent"]], dtype=object),
        )


@pytest.mark.parametrize("bad", [np.inf, -np.inf, -0.1, 1.5, 2.0])
def test_a_probability_outside_zero_one_refuses(bad):
    from src.intelligence.research.segments import state_codes

    with pytest.raises(ValueError, match="turbulent probability"):
        state_codes(np.array([[0.2, bad]]), np.array([[0.8, 0.5]]))


@pytest.mark.parametrize("dtype", [np.int8, np.int64, bool])
def test_integer_and_boolean_arrays_refuse(dtype):
    from src.intelligence.research.segments import state_codes

    codes = np.array([[0, 1]], dtype=dtype)
    with pytest.raises(ValueError, match="float probability"):
        state_codes(codes, codes)


def test_a_float32_pair_at_storage_precision_is_accepted():
    from src.intelligence.research.segments import state_codes

    turbulent = np.array([[0.1234567, 0.9876543, np.nan]], dtype=np.float32)
    codes, _ = state_codes(turbulent, (1.0 - turbulent.astype(np.float64)).astype(np.float32))
    assert codes.tolist() == [[0, 1, UNCLASSIFIED]]


def test_a_pair_that_does_not_sum_to_one_refuses():
    """A third state's mass, or a calm column that is not the complement, is not a K = 2 pair."""
    from src.intelligence.research.segments import state_codes

    with pytest.raises(ValueError, match="sum to one"):
        state_codes(np.array([[0.3, 0.6]]), np.array([[0.3, 0.2]]))


def test_probabilities_not_stored_together_or_of_other_shapes_refuse():
    from src.intelligence.research.segments import attempt_segments, state_codes

    with pytest.raises(ValueError, match="not stored together"):
        state_codes(np.array([[0.2, np.nan]]), np.array([[0.8, 0.5]]))
    with pytest.raises(ValueError, match="shapes differ"):
        state_codes(np.array([[0.2, 0.3]]), np.array([[0.8]]))
    config, kw, states = _state_kw()
    with pytest.raises(ValueError, match="both the turbulent and the calm"):
        attempt_segments(config, states=states, **kw)


def test_state_labels_after_d_do_not_move_the_state_series_up_to_d():
    from src.intelligence.research.segments import (
        STATE_AXIS,
        UNCLASSIFIED,
        segment_table,
        state_codes,
    )

    config, kw, states = _state_kw()
    d = 100

    def series(stored):
        codes, names = state_codes(stored, 1.0 - stored)
        table = segment_table(
            kw["weights"],
            kw["fwd"],
            kw["has_position"],
            kw["trade"],
            codes,
            axis=STATE_AXIS,
            rule=kw["rule"],
            bars_per_session=1,
            warmup_sessions=5,
            memory_sessions=5,
            min_tested_sessions=10,
            label_set=tuple(range(len(names))),
        )
        return [row.series[: d + 1] for row in table.rows]

    changed = states.copy()
    changed[d + 1 :] = 1.0 - changed[d + 1 :]
    for a, b in zip(series(states), series(changed), strict=True):
        assert np.array_equal(a, b, equal_nan=True)
    assert UNCLASSIFIED == -1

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

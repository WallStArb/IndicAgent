from __future__ import annotations

import dataclasses

import numpy as np
import pytest
from scipy.stats import spearmanr

from src.intelligence.measure.ic import (
    align_features,
    map_slots,
    observation_bars,
    observation_rows,
    pooled_rank_ic,
    scatter_features,
    strided_positions,
)
from src.intelligence.measure.proposer import propose
from src.intelligence.measure.targets import stack_targets
from tests.unit.measure.conftest import make_panel


def test_observation_rows_order():
    feats = np.arange(3 * 2 * 1, dtype=float).reshape(3, 2, 1)  # [t, j, k]
    targets = np.array([[10.0, 11.0], [20.0, 21.0], [30.0, 31.0]])
    X, y = observation_rows(feats, targets)
    assert y.tolist() == [10.0, 11.0, 20.0, 21.0, 30.0, 31.0]  # r = t * m + j
    assert X[:, 0].tolist() == [0, 1, 2, 3, 4, 5]
    mask = np.array([[True, False], [True, True], [False, True]])
    Xm, ym = observation_rows(feats, targets, mask)
    assert ym.tolist() == [10.0, 20.0, 21.0, 31.0]
    assert Xm[:, 0].tolist() == [0, 2, 3, 5]


def test_matches_spearmanr_at_stride_one(params):
    rng = np.random.default_rng(1)
    X = rng.normal(size=(400, 3))
    y = 0.3 * X[:, 0] + rng.normal(size=400)
    cell = pooled_rank_ic(X, y, stride=1, params=params)
    for j in range(3):
        assert cell.ic[j] == pytest.approx(spearmanr(X[:, j], y)[0], abs=1e-12)
    assert cell.reliable.all() and cell.n_independent.tolist() == [400] * 3
    assert (cell.ci_lower <= cell.ci_upper).all()


def test_stride_then_mask_order(params):
    rng = np.random.default_rng(2)
    X = rng.normal(size=(60, 2))
    y = rng.normal(size=60)
    y[[2, 10]] = np.nan
    cell = pooled_rank_ic(X, y, stride=2, params=dataclasses.replace(params, min_obs=5))
    rows = np.arange(0, 60, 2)
    rows = rows[np.isfinite(y[rows])]  # stride first, then the mask (ic_engine's order)
    assert cell.n_independent.tolist() == [len(rows)] * 2
    assert cell.ic[0] == pytest.approx(spearmanr(X[rows, 0], y[rows])[0], abs=1e-12)
    wrong = np.flatnonzero(np.isfinite(y))[::2]  # mask first would pick different rows
    assert not np.array_equal(rows, wrong)


@pytest.mark.parametrize("m", [12, 63, 126, 500])
def test_bar_stride_leaves_no_overlapping_targets_of_one_symbol(m):
    """Horizon 63 on n bars x m symbols with irregular rows: every pair of kept observations of
    one symbol is at least 63 bars apart. The old flat stride (positions 0, 63, 126 ... of the
    row-major rows) keeps a symbol's targets on bars well inside one horizon of each other."""
    n, horizon, min_stride = 400, 63, 5
    exists = np.random.default_rng(m).random((n, m)) > 0.1
    bars = observation_bars(n, m, exists)
    symbol = np.tile(np.arange(m), n)[exists.reshape(-1)]

    def closest_same_symbol_gap(positions):
        gaps = [np.diff(bars[positions][symbol[positions] == j]) for j in range(m)]
        return min((int(g.min()) for g in gaps if g.size), default=n)

    new = strided_positions(len(bars), stride=min_stride, bar_stride=horizon, bar_index=bars)
    assert closest_same_symbol_gap(new) >= horizon
    assert set(bars[new].tolist()) <= set(range(0, n, horizon))
    old = np.arange(0, len(bars), max(min_stride, horizon))
    assert closest_same_symbol_gap(old) < horizon


def test_bar_stride_one_is_the_flat_stride():
    bars = observation_bars(7, 3, None)
    assert bars.tolist() == np.repeat(np.arange(7), 3).tolist()
    for s in (1, 2, 5):
        assert strided_positions(21, stride=s).tolist() == list(range(0, 21, s))
        assert strided_positions(21, stride=s, bar_stride=1, bar_index=bars).tolist() == list(
            range(0, 21, s)
        )


def test_bar_stride_needs_a_bar_index(params):
    X, y = np.zeros((10, 1)), np.zeros(10)
    with pytest.raises(ValueError, match="bar_index"):
        pooled_rank_ic(X, y, stride=1, params=params, bar_stride=3)
    with pytest.raises(ValueError, match="bar_index"):
        pooled_rank_ic(X, y, stride=1, params=params, bar_stride=3, bar_index=np.zeros(9))
    with pytest.raises(ValueError, match="bar_stride"):
        pooled_rank_ic(X, y, stride=1, params=params, bar_stride=0)


def test_degenerate_feature_is_nan_and_counted(params):
    rng = np.random.default_rng(3)
    X = np.column_stack([rng.normal(size=100), np.full(100, 4.0)])
    y = rng.normal(size=100)
    cell = pooled_rank_ic(X, y, stride=1, params=params)
    assert np.isnan(cell.ic[1]) and not cell.reliable[1]
    assert np.isfinite(cell.ic[0]) and cell.n_degenerate == 1


def test_below_min_obs_is_unreliable(params):
    rng = np.random.default_rng(4)
    cell = pooled_rank_ic(rng.normal(size=(20, 2)), rng.normal(size=20), stride=1, params=params)
    assert np.isnan(cell.ic).all() and not cell.reliable.any()


def test_bootstrap_ci_is_deterministic(params):
    rng = np.random.default_rng(5)
    X = rng.normal(size=(200, 2))
    y = X[:, 0] + rng.normal(size=200)
    a = pooled_rank_ic(X, y, stride=1, params=params)
    b = pooled_rank_ic(X, y, stride=1, params=params)
    assert np.array_equal(a.ci_lower, b.ci_lower) and np.array_equal(a.ci_upper, b.ci_upper)
    c = pooled_rank_ic(X, y, stride=1, params=dataclasses.replace(params, rng_seed=99))
    assert not np.array_equal(a.ci_lower, c.ci_lower)


def test_align_features_scatters_and_counts(symbols):
    panel = make_panel(symbols[:3], 5, 1)
    stack = stack_targets([panel], 1, "2027-01-01")
    ts = np.array([panel.timestamps[1], panel.timestamps[4], np.datetime64("1999-01-01")])
    syms = np.array([symbols[2], symbols[0], symbols[0]])
    vals = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]])
    grid, unmatched = align_features(stack, ts, syms, vals)
    assert unmatched == 1
    assert grid[1, 2].tolist() == [1.0, 2.0] and grid[4, 0].tolist() == [3.0, 4.0]
    assert np.isnan(grid[0]).all()
    with pytest.raises(ValueError, match="duplicate"):
        align_features(stack, ts[[0, 0]], syms[[0, 0]], vals[:2])
    other, missing = align_features(stack, ts[:1], np.array(["ZZZ"]), vals[:1])
    assert missing == 1 and np.isnan(other).all()


def test_untraded_bars_leave_the_row_set_before_the_stride(params):
    """ic_engine's rows are feature_vectors INNER JOIN forward_returns (services/ic_engine.py
    4903-4911): an untraded bar has no row, so the stride (3984-3990) counts only traded
    bars, and completeness (3994-3996) is applied to the strided rows afterwards. A grid slot
    the stack marks untraded is therefore removed by the row mask before the stride."""
    rng = np.random.default_rng(11)
    n = 300
    untraded = rng.random(n) < 0.3
    x = rng.normal(size=(n, 1, 1))
    y = 0.4 * x[:, :, 0] + rng.normal(size=(n, 1))
    y[7, 0] = np.nan  # a traded bar with a missing target: dropped after the stride
    X, yy = observation_rows(x, y, ~untraded[:, None])
    cell = pooled_rank_ic(X, yy, stride=3, params=params)

    traded_rows = np.flatnonzero(~untraded)[::3]
    keep = traded_rows[np.isfinite(y[traded_rows, 0])]
    assert cell.n_independent[0] == keep.size
    assert cell.ic[0] == pytest.approx(spearmanr(x[keep, 0, 0], y[keep, 0])[0], abs=1e-12)
    # striding the full grid first picks different rows
    grid_first = np.arange(0, n, 3)
    grid_first = grid_first[~untraded[grid_first] & np.isfinite(y[grid_first, 0])]
    assert not np.array_equal(grid_first, keep)


def test_a_traded_bar_missing_one_symbols_row_leaves_the_row_set_before_the_stride(symbols, params):
    """The union grid's `valid` is bar-level: a traded bar where one symbol has no
    feature_vectors row is a NaN slot the grid keeps. ic_engine has no row for it, so its stride
    counts only existing (bar, symbol) rows, ordered by (bar_ts, symbol). The slot map knows
    which slots received a row, and `present` removes the rest before the stride."""
    prm = dataclasses.replace(params, min_stride=3, min_obs=5)
    panel = make_panel(symbols[:3], 80, 1, seed=5)
    stack = stack_targets([panel], 1, "2027-01-01")
    n, m = stack.targets.shape
    rng = np.random.default_rng(6)
    missing = rng.random((n, m)) < 0.25  # the (bar, symbol) rows feature_vectors does not have
    missing[10] = False
    # long-form rows in ic_engine's order, built without the grid: (bar, symbol) ascending
    order = [(t, j) for t in range(n) for j in range(m) if not missing[t, j]]
    bar_ts = np.array([stack.timestamps[t] for t, _ in order])
    syms = np.array([stack.symbols[j] for _, j in order])
    x_long = rng.normal(size=len(order))
    y_true = np.array([stack.targets[t, j] for t, j in order])
    x_long = 0.5 * np.where(np.isfinite(y_true), y_true, 0.0) / 0.01 + x_long

    slots = map_slots(stack, bar_ts, syms)
    grid, unmatched = scatter_features(stack, slots, x_long)
    assert unmatched == 0
    present = slots.present(n, m)
    assert np.array_equal(present, ~missing)

    # ic_engine: stride over the existing rows first, then the finite mask
    strided = np.arange(0, len(order), 3)
    keep = strided[np.isfinite(y_true[strided])]
    want = spearmanr(x_long[keep], y_true[keep])[0]

    got = propose(grid, ("f",), stack, prm, present=present).cell
    assert got.n_independent[0] == keep.size
    assert got.ic[0] == pytest.approx(want, abs=1e-12)

    # the bar-level mask alone counts the NaN slots in the stride and picks other rows
    X, y = observation_rows(grid, stack.targets, stack.valid_grid())
    bar_level = pooled_rank_ic(X, y, stride=3, params=prm)
    assert bar_level.n_independent[0] != got.n_independent[0] or bar_level.ic[0] != got.ic[0]


def test_an_all_missing_column_is_degenerate_without_a_numpy_warning(params):
    import warnings

    from src.intelligence.measure.ic import prepare_features

    x = np.random.default_rng(0).normal(size=(50, 3))
    x[:, 1] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("error")  # any RuntimeWarning fails the test
        prepared = prepare_features(x, params)
    assert prepared.live.tolist() == [True, False, True] and prepared.n_degenerate == 1

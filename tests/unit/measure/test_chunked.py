"""`measure.chunked` equals the whole-grid pooled rank IC bit for bit (todo 667)."""

from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from src.intelligence.measure.chunked import (
    TimeChunk,
    column_std_chunked,
    family_complete_chunked,
    pooled_cells_chunked,
)
from src.intelligence.measure.ic import (
    FamilyCompleteness,
    _column_blocks,
    observation_bars,
    observation_rows,
    pooled_rank_ic,
)

N, M, K = 400, 7, 6
HORIZONS = (1, 5, 21)


def _fixture(seed: int = 3):
    rng = np.random.default_rng(seed)
    features = rng.standard_normal((N, M, K)) * np.array([1, 1e3, 1e-3, 1, 4, 1])
    features[:, :, 5] = 2.0  # a degenerate (constant) column
    features[rng.random((N, M, K)) < 0.05] = np.nan
    existing = rng.random((N, M)) < 0.85
    signal = features[:, :, 0] * 0.1
    targets = {
        h: np.where(rng.random((N, M)) < 0.04, np.nan, signal + rng.standard_normal((N, M)))
        for h in HORIZONS
    }
    return features, existing, targets


def _source(features, existing, targets, size):
    def source():
        for a in range(0, N, size):
            b = min(a + size, N)
            yield TimeChunk(
                a, features[a:b], existing[a:b], {h: t[a:b] for h, t in targets.items()}
            )

    return source


def _whole(features, existing, targets, params, *, stride, complete=None):
    X, _ = observation_rows(features, targets[HORIZONS[0]], existing)
    bars = observation_bars(N, M, existing)
    cells = []
    for index, h in enumerate(HORIZONS):
        _, y = observation_rows(features, targets[h], existing)
        cells.append(
            pooled_rank_ic(
                X,
                y,
                stride=stride,
                params=params,
                feature_names=tuple(f"f{j}" for j in range(K)),
                complete=complete,
                bootstrap=index == 0,
                bar_stride=h,
                bar_index=bars,
            )
        )
    return cells


def _same(a, b):
    for field in dataclasses.fields(a):
        x, y = getattr(a, field.name), getattr(b, field.name)
        if isinstance(x, np.ndarray):
            assert np.array_equal(x, y, equal_nan=True), field.name
            assert x.dtype == y.dtype, field.name
        else:
            assert x == y, field.name


@pytest.mark.parametrize("size", [1, 7, 50, 399, 400, 1000])
@pytest.mark.parametrize("stride", [1, 3])
def test_chunked_cells_are_bit_identical_to_the_whole_grid(params, size, stride):
    features, existing, targets = _fixture()
    names = tuple(f"f{j}" for j in range(K))
    got = pooled_cells_chunked(
        _source(features, existing, targets, size),
        names,
        HORIZONS,
        {h: h for h in HORIZONS},
        params,
        stride=stride,
        bootstrap=lambda index: index == 0,
    )
    for g, w in zip(got, _whole(features, existing, targets, params, stride=stride), strict=True):
        _same(g, w)
    assert got[0].n_degenerate == 1 and got[0].n_independent[0] > 0


@pytest.mark.parametrize("size", [13, 100])
def test_the_family_completeness_is_the_same_mask(params, size):
    features, existing, targets = _fixture(5)
    X, _ = observation_rows(features, targets[1], existing)
    acc = FamilyCompleteness(params)
    acc.add(X[:, :3])
    acc.add(X[:, 3:])
    sources = [
        _source(features[:, :, :3], existing, targets, size),
        _source(features[:, :, 3:], existing, targets, size),
    ]
    assert np.array_equal(family_complete_chunked(sources, [3, 3], params), acc.complete)
    # a block measured with the family mask equals the whole-grid block with that mask
    names = ("f0", "f1", "f2")
    got = pooled_cells_chunked(
        sources[0], names, (5,), {5: 5}, params, stride=2, complete=acc.complete
    )[0]
    _, y = observation_rows(features, targets[5], existing)
    want = pooled_rank_ic(
        X[:, :3],
        y,
        stride=2,
        params=params,
        feature_names=names,
        complete=acc.complete,
        bar_stride=5,
        bar_index=observation_bars(N, M, existing),
    )
    _same(got, want)


@pytest.mark.parametrize("size", [1, 31, 5000])
def test_the_std_is_numpys_bit_for_bit(size):
    features, existing, targets = _fixture(9)
    X, _ = observation_rows(features, targets[1], existing)
    got = column_std_chunked(_source(features, existing, targets, size), K)
    ref = np.full(K, np.nan)
    for first, stop in _column_blocks(K):
        ref[first:stop] = np.nanstd(X[:, first:stop], axis=0, dtype=np.float64)
    assert np.array_equal(got, ref, equal_nan=True)


def test_a_single_column_block_is_refused(params):
    features, existing, targets = _fixture()
    with pytest.raises(ValueError, match="at least two columns"):
        column_std_chunked(_source(features[:, :, :1], existing, targets, 50), 1)


def test_no_live_column_gives_empty_cells(params):
    features, existing, targets = _fixture()
    features = np.full_like(features, 2.0)
    cells = pooled_cells_chunked(
        _source(features, existing, targets, 40),
        tuple(f"f{j}" for j in range(K)),
        HORIZONS,
        {h: h for h in HORIZONS},
        params,
        stride=1,
    )
    assert all(c.n_degenerate == K and not c.reliable.any() for c in cells)

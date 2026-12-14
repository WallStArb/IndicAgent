"""Prereg 8 diagnostics of a ridge_multi book (todo 442 plan 2, T19). Synthetic arrays only.

The diagnostics read the multi-input ridge's sinks (`fold_lambdas_out`, `fold_weights_out`,
`fold_moments_out`) and never change the forecast; they write no ledger row (G11). Pinned here:

- the lambda path is the walker's sink, verbatim;
- sign stability compares consecutive refits where the member is present in both (a zero weight is
  an absent member, not a sign);
- the forecast rebuilt from the fold moments equals the walker's (to rounding), and leaving a group out equals
  the walker on the stack without that group's members (single-lambda grid, so the walker cannot
  re-choose lambda);
- the streamed E17 series equals `timing.timing_series` on the same weights;
- keeping every member reproduces the full mean exactly, and the module imports no ledger.
"""

import numpy as np
import pytest

from src.intelligence.research import book_diagnostics as bd
from src.intelligence.research.combiner_multi import (
    ArraySource,
    MultiInputRidgeSpec,
    walk_forward_ridge_multi,
)
from src.intelligence.research.portfolio import rank_vol_neutral_weights
from src.intelligence.research.timing import timing_series

SPEC = MultiInputRidgeSpec(20, 7, 3, (1.0,), 2, 0.08, 1)
GRID_SPEC = MultiInputRidgeSpec(20, 7, 3, (0.1, 1.0, 10.0), 2, 0.08, 1)


def _panel(n: int = 160, m: int = 12, k: int = 5, seed: int = 4421):
    rng = np.random.default_rng(seed)
    stack = rng.standard_normal((n, m, k))
    target = 0.2 * stack[..., 0] + rng.standard_normal((n, m))
    stack[rng.random((n, m, k)) < 0.15] = np.nan  # missingness, so presence counts vary
    target[rng.random((n, m)) < 0.05] = np.nan
    return stack, target


def _walk(stack, target, spec=SPEC):
    lambdas: list = []
    weights: list = []
    moments: list = []
    combined = walk_forward_ridge_multi(
        stack,
        target,
        spec,
        fold_lambdas_out=lambdas,
        fold_weights_out=weights,
        fold_moments_out=moments,
    )
    return combined, lambdas, weights, moments


def _rebuilt(source, moments, keep, n, block_rows):
    m = source.shape[1]
    out = np.full((n, m), np.nan)
    for lo, hi, (block,) in bd.forecast_blocks(
        source, moments, [keep], n=n, min_members=SPEC.min_members, block_rows=block_rows
    ):
        out[lo:hi] = block
    return out


@pytest.mark.parametrize("block_rows", [1, 13, 160])
def test_rebuilt_forecast_equals_the_walker(block_rows: int) -> None:
    stack, target = _panel()
    combined, _, _, moments = _walk(stack, target)
    keep = np.ones(stack.shape[2], dtype=bool)
    rebuilt = _rebuilt(ArraySource(stack), moments, keep, len(stack), block_rows)
    # equal to rounding: the walker predicts a fold's rows in one product, this in blocks
    np.testing.assert_allclose(rebuilt, combined, rtol=1e-12, atol=1e-15, equal_nan=True)
    assert np.array_equal(np.isfinite(rebuilt), np.isfinite(combined))


def test_leaving_a_group_out_equals_the_walker_without_its_members() -> None:
    stack, target = _panel()
    _, _, _, moments = _walk(stack, target)
    keep = np.array([True, False, True, False, True])
    reduced, _, _, _ = _walk(stack[..., keep], target)
    rebuilt = _rebuilt(ArraySource(stack), moments, keep, len(stack), 17)
    np.testing.assert_allclose(rebuilt, reduced, rtol=1e-12, atol=1e-14, equal_nan=True)
    assert np.isfinite(reduced).any()


def test_one_pass_over_several_masks_equals_each_mask_alone() -> None:
    stack, target = _panel()
    _, _, _, moments = _walk(stack, target)
    keeps = [np.array([True, False, True, False, True]), np.array([False, True, True, True, True])]
    source = ArraySource(stack)
    together = [np.full(stack.shape[:2], np.nan) for _ in keeps]
    for lo, hi, blocks in bd.forecast_blocks(
        source, moments, keeps, n=len(stack), min_members=1, block_rows=19
    ):
        for out, block in zip(together, blocks, strict=True):
            out[lo:hi] = block
    for keep, out in zip(keeps, together, strict=True):
        alone = _rebuilt(source, moments, keep, len(stack), 19)
        np.testing.assert_array_equal(out, alone)


def test_lambda_path_is_the_sink() -> None:
    stack, target = _panel()
    _, lambdas, weights, _ = _walk(stack, target, GRID_SPEC)
    block = bd.lambda_path(lambdas)
    assert block["per_refit"] == [float(x) for x in lambdas]
    assert block["refits"] == len(lambdas) == len(weights)
    assert sum(block["counts"].values()) == len(lambdas)


def test_sign_stability_skips_absent_members() -> None:
    w = [
        np.array([1.0, -1.0, 0.0, 2.0]),
        np.array([2.0, 1.0, 0.0, 0.0]),  # member 1 flips; member 3 absent
        np.array([3.0, 1.0, 0.0, -1.0]),  # member 3 back, opposite sign, but not consecutive
    ]
    block = bd.sign_stability(w, ["a", "b", "c", "d"])
    per = block["agreement"]
    assert per["a"] == 1.0
    assert per["b"] == 0.5
    assert per["c"] is None and per["d"] is None  # no consecutive pair present in both
    assert block["members_judged"] == 2
    assert block["never_flips_share"] == 0.5


def test_sign_stability_refuses_misaligned_names() -> None:
    with pytest.raises(ValueError):
        bd.sign_stability([np.zeros(3)], ["a", "b"])


def _excess_inputs(n: int, m: int, seed: int = 9):
    rng = np.random.default_rng(seed)
    fwd = rng.standard_normal((n, m)) * 0.01
    fwd[rng.random((n, m)) < 0.1] = np.nan
    trade = rng.random(n) > 0.05
    return fwd, trade


def test_streamed_series_equals_timing_series() -> None:
    n, m = 160, 12
    rng = np.random.default_rng(3)
    forecast = rng.standard_normal((n, m))
    vol = np.abs(rng.standard_normal((n, m))) + 0.5
    fwd, trade = _excess_inputs(n, m)
    kw = dict(warmup_sessions=20, memory_sessions=15, min_history_sessions=10)
    weights, has_position = rank_vol_neutral_weights(
        forecast, vol=vol, direction=1.0, coverage_floor=3
    )
    expected = timing_series(weights, fwd, has_position, trade, bars_per_session=1, **kw)
    excess, tested = bd.timing_excess(fwd, trade, **kw)
    got = bd.session_series(
        np.where(has_position[:, None], weights, 0.0), excess, tested, rows=(0, n)
    )
    np.testing.assert_allclose(got, expected, rtol=1e-12, atol=1e-15, equal_nan=True)
    assert np.array_equal(np.isfinite(got), np.isfinite(expected))
    assert np.isfinite(expected).sum() > 50


def _weigh(vol):
    def weigh(lo: int, hi: int, forecast: np.ndarray):
        return rank_vol_neutral_weights(forecast, vol=vol[lo:hi], direction=1.0, coverage_floor=3)

    return weigh


def test_origin_contribution() -> None:
    stack, target = _panel()
    n, m, k = stack.shape
    _, _, _, moments = _walk(stack, target)
    fwd, trade = _excess_inputs(n, m)
    vol = np.abs(np.random.default_rng(5).standard_normal((n, m))) + 0.5
    excess, tested = bd.timing_excess(
        fwd, trade, warmup_sessions=20, memory_sessions=15, min_history_sessions=10
    )
    origins = ["price", "volume", "price", "fundamental", "volume"]
    block = bd.origin_contribution(
        ArraySource(stack),
        moments,
        origins,
        weigh=_weigh(vol),
        excess=excess,
        tested=tested,
        min_members=SPEC.min_members,
        block_rows=23,
    )
    assert sorted(block["groups"]) == ["fundamental", "price", "volume"]
    # the full mean is the walker's forecast through the same weights and excess
    combined, *_ = _walk(stack, target)
    w, hp = _weigh(vol)(0, n, combined)
    full = bd.session_series(np.where(hp[:, None], w, 0.0), excess, tested, rows=(0, n))
    assert block["full_mean"] == pytest.approx(float(np.nanmean(full)), rel=1e-12)
    assert block["tested_sessions"] == int(tested.sum())
    # leaving out "price" equals the walker without columns 0 and 2, through the same reduction
    reduced, *_ = _walk(stack[..., [1, 3, 4]], target)
    w, hp = _weigh(vol)(0, n, reduced)
    without = float(np.nanmean(bd.session_series(np.where(hp[:, None], w, 0.0), excess, tested)))
    assert block["groups"]["price"]["mean_without"] == pytest.approx(without, rel=1e-9)
    assert block["groups"]["price"]["contribution"] == pytest.approx(
        block["full_mean"] - without, rel=1e-9, abs=1e-15
    )
    assert block["groups"]["price"]["members"] == 2


def test_keeping_every_member_is_the_full_mean_and_dropping_all_is_zero() -> None:
    stack, target = _panel()
    n, m, k = stack.shape
    _, _, _, moments = _walk(stack, target)
    fwd, trade = _excess_inputs(n, m)
    vol = np.ones((n, m))
    excess, tested = bd.timing_excess(
        fwd, trade, warmup_sessions=20, memory_sessions=15, min_history_sessions=10
    )
    kw = dict(weigh=_weigh(vol), excess=excess, tested=tested, min_members=1, block_rows=40)
    block = bd.origin_contribution(ArraySource(stack), moments, ["a"] * k, **kw)
    (every,) = bd.streamed_means(ArraySource(stack), moments, [np.ones(k, dtype=bool)], **kw)
    assert every == block["full_mean"]  # the same path: an empty group contributes exactly 0
    # leaving out every member leaves no forecast: no position, mean 0
    assert block["groups"]["a"]["mean_without"] == 0.0
    assert block["groups"]["a"]["contribution"] == block["full_mean"]


def test_no_ledger_import() -> None:
    import ast
    from pathlib import Path

    tree = ast.parse(Path(bd.__file__).read_text())
    names = {
        a.name
        for n in ast.walk(tree)
        if isinstance(n, ast.ImportFrom | ast.Import)
        for a in n.names
    }
    modules = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any("ledger" in str(x) for x in names | modules)


def test_origins_must_align_with_the_stack() -> None:
    stack, target = _panel()
    _, _, _, moments = _walk(stack, target)
    with pytest.raises(ValueError):
        bd.origin_contribution(
            ArraySource(stack),
            moments,
            ["a"] * 4,
            weigh=_weigh(np.ones(stack.shape[:2])),
            excess=np.zeros(stack.shape[:2]),
            tested=np.ones(len(stack), dtype=bool),
            min_members=1,
            block_rows=10,
        )


def test_timing_excess_refuses_bad_memory() -> None:
    fwd, trade = _excess_inputs(30, 4)
    with pytest.raises(ValueError):
        bd.timing_excess(fwd, trade, warmup_sessions=5, memory_sessions=0)

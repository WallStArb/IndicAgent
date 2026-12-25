"""The multi-input ridge (todo 442, the combined-feature book's combiner).

Task 1 of the certificate plan (`docs/plans/2026-12-06-combined-feature-book-plan.md`). The
design's section 4.3 is the spec; these tests pin it through the declared interface only
(`MultiInputRidgeSpec.combine`, `walk_forward_ridge_multi` with `fold_lambdas_out` and
`fold_weights_out`):

- complete data reproduces the certified `RidgeSpec` walk-forward bit-close (the standardized
  moments' identity is exact when every cell is complete);
- a missing member enters the fold at its standardized mean and contributes no term to the
  forecast; nothing is estimated for it;
- lambda is chosen inside the training window by inner-block cross-validation, ties to the
  larger value, a block with too few finite targets drops out, and a window with no usable
  block takes the largest lambda;
- a member constant on the window is absent for that block, not a division by zero;
- a cell under `min_members` present members has no forecast (R1's coverage floor handles it);
- refits follow the calendar anchor; two calls are bit-identical.
"""

import dataclasses
import datetime
from pathlib import Path

import numpy as np
import pytest
from threadpoolctl import threadpool_limits

from src.intelligence.research import combiner_multi as cm
from src.intelligence.research.combiner import (
    RidgeSpec,
    anchored_refit_positions,
    exchange_sessions,
)
from src.intelligence.research.combiner_multi import MultiInputRidgeSpec, walk_forward_ridge_multi


def _panel(t: int, m: int, k: int, seed: int = 7) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    return rng.standard_normal((t, m, k)), rng.standard_normal((t, m))


def test_complete_data_matches_the_certified_ridge() -> None:
    stack, target = _panel(t=40, m=5, k=3)
    mine = MultiInputRidgeSpec(8, 4, 2, (1.0,), 2, 0.08, 1).combine(stack, target)
    certified = RidgeSpec(8, 4, 1.0, 2, 1).combine(stack, target)
    np.testing.assert_allclose(mine, certified, rtol=1e-9, atol=1e-12, equal_nan=True)


def test_a_missing_member_contributes_no_term() -> None:
    """A hole in member 1: the forecast of its cell drops by exactly that member's z times its
    fold weight (the removed term), and rows of folds whose window never reaches the hole are
    untouched. (Folds whose window contains the hole refit slightly differently; their rows are
    excluded by design.)"""
    rng = np.random.default_rng(11)
    t, m, k = 40, 6, 2
    stack = rng.standard_normal((t, m, k))
    target = rng.standard_normal((t, m))
    spec = MultiInputRidgeSpec(8, 4, 2, (1.0,), 2, 0.08, 1)
    complete = spec.combine(stack, target)
    hole = stack.copy()
    hole[30, 2, 1] = np.nan
    with_hole = spec.combine(hole, target)
    # folds at p <= 29 have windows ending at row 29 at the latest: they never read row 30
    unchanged = np.flatnonzero(np.isfinite(complete[:, 2]) & np.isfinite(with_hole[:, 2]))
    unchanged = unchanged[unchanged < 33]
    unchanged = unchanged[unchanged != 30]
    assert unchanged.size
    np.testing.assert_array_equal(complete[unchanged], with_hole[unchanged])
    # the removed term under the fold that covers row 30 (p = 29, weights from the complete run)
    weights: list = []
    walk_forward_ridge_multi(stack, target, spec, fold_weights_out=weights)
    p = 29
    wi = int((p - 9) // 4)
    hi = p + 1 - 2
    lo = hi - 8
    win, ywin = stack[lo:hi, :, 1], target[lo:hi, :]  # the fold pools every name's cells
    ok = np.isfinite(win) & np.isfinite(ywin)
    mu, sd = win[ok].mean(), win[ok].std()
    b1 = weights[wi][1]
    delta = complete[30, 2] - with_hole[30, 2]
    np.testing.assert_allclose(delta, (stack[30, 2, 1] - mu) / sd * b1, rtol=1e-9, atol=1e-12)


def test_lambda_is_the_inner_cv_minimum_of_a_slow_reference() -> None:
    """The chosen lambda is the grid value with the smallest inner-block CV error, computed by
    explicit solves with no prefix sums."""
    rng = np.random.default_rng(5)
    t, m, k = 60, 20, 4
    stack = rng.standard_normal((t, m, k))
    target = stack[..., 0] * 0.5 + rng.standard_normal((t, m)) * 0.7  # real member signal
    grid = (0.1, 1.0, 10.0, 100.0)
    spec = MultiInputRidgeSpec(20, 20, 6, grid, 5, 0.08, 1)
    out = spec.combine(stack, target)
    assert np.isfinite(out).any()
    lambdas: list = []
    walk_forward_ridge_multi(stack, target, spec, fold_lambdas_out=lambdas)
    assert lambdas and all(value in grid for value in lambdas)
    # slow reference for the first fold (the first position is window+embargo-1 = 25: the window
    # is rows [0, 20)); explicit standardized moments over the pooled cells, no prefix sums
    win, ywin = stack[0:20], target[0:20]
    best = None
    sse_best = None
    for lam in grid:
        sse = 0.0
        for b0 in range(5):
            a, z = b0 * 4, b0 * 4 + 4
            fit_rows = np.r_[np.arange(0, a), np.arange(z, 20)]
            x, y = win[fit_rows], ywin[fit_rows]  # [rows, names, members], [rows, names]
            ok = np.isfinite(y) & np.isfinite(x).all(axis=2)
            cells = ok.ravel()
            xx, yy = x.reshape(-1, k)[cells], y.ravel()[cells]
            mu, sd = xx.mean(axis=0), xx.std(axis=0)
            zz = (xx - mu) / sd
            b = np.linalg.solve(zz.T @ zz / len(zz) + lam * np.eye(k), zz.T @ yy / len(zz))
            pred = ((win[a:z] - mu) / sd) @ b  # [block rows, names]
            okp = np.isfinite(ywin[a:z])
            sse += float(((pred - ywin[a:z]) ** 2)[okp].sum())
        if sse_best is None or sse < sse_best:
            best, sse_best = lam, sse
    assert lambdas[0] == best


def test_lambda_ties_take_the_larger_value() -> None:
    """An orthogonal design with no target signal makes every lambda's CV error tie exactly;
    the kept value is the grid's larger entry."""
    t, m = 24, 10
    stack = np.zeros((t, m, 1))
    stack[:, ::2, 0] = 1.0
    stack[1::2, 1::2, 0] = 1.0
    target = np.zeros((t, m))
    spec = MultiInputRidgeSpec(12, 12, 6, (100.0, 1.0), 2, 0.08, 1)
    lambdas: list = []
    out = walk_forward_ridge_multi(stack, target, spec, fold_lambdas_out=lambdas)
    assert lambdas[0] == 100.0
    assert np.isfinite(out).any()


def test_a_constant_member_is_absent_for_its_block() -> None:
    stack, target = _panel(t=30, m=8, k=2, seed=13)
    stack[:, :, 1] = 1.0  # constant everywhere: zero spread on every window
    spec = MultiInputRidgeSpec(10, 10, 6, (1.0,), 2, 0.08, 1)
    out = spec.combine(stack, target)
    assert np.isfinite(out).any()  # the fold fits on member 0 alone; no division by zero
    solo = spec.combine(stack[:, :, :1], target)
    both = np.isfinite(out) & np.isfinite(solo)
    assert both.any()
    np.testing.assert_allclose(out[both], solo[both], rtol=1e-12, atol=1e-12)


def test_an_inner_block_with_too_few_finite_targets_drops_out() -> None:
    """A block whose prediction has no finite targets contributes nothing to the CV sum; the
    fold still fits off the other blocks. (A window where every block is empty cannot pass the
    fold's own min_obs_fraction, so the largest-lambda fallback guards the equal-SSE tie, which
    test_lambda_ties_take_the_larger_value pins.)"""
    stack, target = _panel(t=40, m=6, k=2, seed=17)
    spec = MultiInputRidgeSpec(20, 20, 6, (1.0, 0.1), 4, 0.08, 1)
    # the one refit (row 25) trains on rows 0..19 (embargo 6); inner blocks are 5 rows each
    full = spec.combine(stack, target)
    gapped = target.copy()
    gapped[10:15, :] = np.nan  # one inner block's targets gone, inside the training window
    out = spec.combine(stack, gapped)
    assert np.isfinite(out).any()
    assert not np.array_equal(out, full, equal_nan=True)  # the rows were really in the fit
    lambdas: list = []
    walk_forward_ridge_multi(stack, gapped, spec, fold_lambdas_out=lambdas)
    assert lambdas  # the fold fitted despite the empty block


def test_a_cell_under_min_members_is_nan() -> None:
    stack, target = _panel(t=30, m=8, k=4, seed=19)
    stack[:, :, 1:] = np.nan  # only one member ever present
    spec = MultiInputRidgeSpec(10, 10, 6, (1.0,), 2, 0.08, 2)
    out = spec.combine(stack, target)
    assert not np.isfinite(out).any()  # every cell holds one present member, under min_members 2
    spec1 = MultiInputRidgeSpec(10, 10, 6, (1.0,), 2, 0.08, 1)
    out1 = spec1.combine(stack, target)
    assert np.isfinite(out1).any()
    solo = spec1.combine(stack[:, :, :1], target)
    np.testing.assert_allclose(out1, solo, rtol=1e-12, atol=1e-12, equal_nan=True)


def test_standardization_uses_the_cells_that_enter_the_fit() -> None:
    """A member's mu and sd come from its own finite cells inside the window, not from complete
    cases: the forecast of the single-member path is z (own moments) times the fold weight."""
    rng = np.random.default_rng(23)
    t, m = 42, 8
    stack = rng.standard_normal((t, m, 1)) + 5.0
    target = rng.standard_normal((t, m))
    stack[:12, :, 0] = np.nan  # the first fold's window holds no data: it predicts nothing
    spec = MultiInputRidgeSpec(12, 12, 6, (1.0,), 2, 0.08, 1)
    out = spec.combine(stack, target)
    assert np.isfinite(out).any()
    # the second position is 29; its window is rows [12, 24), all finite for the member
    win, ywin = stack[12:24, :, 0], target[12:24]
    ok = np.isfinite(win) & np.isfinite(ywin)
    mu, sd = win[ok].mean(), win[ok].std()
    weights: list = []
    walk_forward_ridge_multi(stack, target, spec, fold_weights_out=weights)
    b = weights[1][0]
    rows = np.arange(29, 41)
    manual = ((stack[rows, :, 0] - mu) / sd) * b
    both = np.isfinite(manual) & np.isfinite(out[rows])
    assert both.any()
    np.testing.assert_allclose(out[rows][both], manual[both], rtol=1e-9, atol=1e-12)


def test_refits_follow_the_calendar_anchor() -> None:
    m, k = 5, 2  # 5 rows a session (names); refit_rows must be whole sessions
    sessions = exchange_sessions(np.datetime64("2004-01-02"), np.datetime64("2004-04-30"))[:16]
    dates = np.repeat(sessions, m)  # every name of a session carries the session's date
    t = len(dates)
    stack, target = _panel(t=t, m=m, k=k, seed=29)
    spec = MultiInputRidgeSpec(
        40, 20, 10, (1.0,), 2, 0.08, 1, refit_anchor=datetime.date(2004, 1, 2)
    )
    anchored = spec.combine(stack, target, row_session_dates=dates)
    plain = MultiInputRidgeSpec(40, 20, 10, (1.0,), 2, 0.08, 1).combine(stack, target)
    assert not np.array_equal(anchored, plain)  # the anchor moves at least one refit boundary
    expected = anchored_refit_positions(dates, spec)
    assert expected.size
    for p in expected:  # the grid steps 4 sessions from the anchor: session index % 4 == 0
        assert (p // m) % 4 == 0, (p, dates[p])
    with pytest.raises(ValueError):
        spec.combine(stack, target)  # an anchored refit needs the row dates


def test_two_calls_are_bit_identical() -> None:
    stack, target = _panel(t=50, m=12, k=6, seed=31)
    spec = MultiInputRidgeSpec(10, 5, 2, (0.1, 1.0, 10.0), 5, 0.08, 3)
    np.testing.assert_array_equal(spec.combine(stack, target), spec.combine(stack, target))


def test_combine_rejects_shape_mismatch() -> None:
    stack, target = _panel(t=20, m=5, k=3)
    spec = MultiInputRidgeSpec(8, 4, 2, (1.0,), 2, 0.08, 1)
    with pytest.raises(ValueError):
        spec.combine(stack, target[:10])


# --- plan 2 T4: goldens of the non-streamed walker, captured before the streaming edit -------
#
# The forecasts, per-refit lambdas and per-refit weights of walk_forward_ridge_multi at
# a374f1a9e (the code before the streaming core), on six seeded panels. They are the determinism
# proof of the streaming edit while repro_frozen is vacuous (todo 746): the streamed walker must
# reproduce them bit for bit (np.array_equal), at every block size. Regenerate only from the
# pre-streaming code: `python -m tests.unit.research.test_combiner_multi --capture`.

GOLDEN_DIR = Path(__file__).resolve().parent / "fixtures" / "combiner_multi_goldens"
_GRID = (0.1, 0.3, 1.0, 3.0, 10.0)
_SEEDS = {
    "complete": 101,
    "missing": 102,
    "constant_member": 103,
    "empty_inner_block": 104,
    "anchor": 105,
    "min_members_edge": 106,
}


def _golden_case(name: str):
    """(stack float32 [n, m, k], target [n, m], spec, row_session_dates or None)."""
    rng = np.random.default_rng(_SEEDS[name])
    n, m, k = 150, 14, 7
    latent = rng.standard_normal((n, m))
    stack = (0.4 * latent[:, :, None] + rng.standard_normal((n, m, k))).astype(np.float32)
    target = 0.05 * latent + rng.standard_normal((n, m))
    spec = MultiInputRidgeSpec(30, 7, 6, _GRID, 5, 0.08, 4)
    dates = None
    if name == "missing":
        stack[rng.random(stack.shape) < 0.15] = np.nan
        target[rng.random(target.shape) < 0.10] = np.nan
    elif name == "constant_member":
        stack[:90, :, 2] = np.float32(0.5)  # absent for every window inside rows 0 to 89
    elif name == "empty_inner_block":
        target[50:58] = np.nan  # an inner block of the windows that cover it has no target
    elif name == "anchor":
        sessions = exchange_sessions(np.datetime64("2004-01-02"), np.datetime64("2004-12-31"))
        dates = sessions[3 : 3 + n]  # the panel starts after the anchor
        spec = dataclasses.replace(spec, refit_anchor=datetime.date(2004, 1, 2))
    elif name == "min_members_edge":
        # each cell loses 0 to 3 members, so cells sit at k - 3 .. k present around the floor
        drop = rng.integers(0, 4, size=(n, m))
        for j in range(3):
            stack[:, :, j][drop > j] = np.nan
        spec = dataclasses.replace(spec, min_members=k - 2)
    return stack, target, spec, dates


# The T4 goldens are the walker without the inner purge (purge width 0, reachable through the
# private _walk_forward only); the T4b goldens (prefix "purged_") are the registered walker,
# purge width cm.overlap_rows(spec.embargo) (embargo - 1, lead ruling R9), captured after the
# purge edit.
PURGED = "purged_"
_VARIANTS = {"": 0, PURGED: None}  # None: the public walker, purge = overlap_rows(spec.embargo)


def _walk(stack, target, spec, purge_rows: int | None, **walk) -> np.ndarray:
    if purge_rows is None:
        return walk_forward_ridge_multi(stack, target, spec, **walk)
    return cm._walk_forward(stack, target, spec, purge_rows=purge_rows, **walk)


def _golden_outputs(name: str, purge_rows: int | None, stack=None, **walk) -> dict:
    case_stack, target, spec, dates = _golden_case(name)
    lambdas: list = []
    weights: list = []
    with threadpool_limits(1):
        forecast = _walk(
            case_stack if stack is None else stack,
            target,
            spec,
            purge_rows,
            row_session_dates=dates,
            fold_lambdas_out=lambdas,
            fold_weights_out=weights,
            **walk,
        )
    return {
        "forecast": forecast,
        "lambdas": np.asarray(lambdas, dtype=np.float64),
        "weights": np.asarray(weights, dtype=np.float64).reshape(len(weights), case_stack.shape[2]),
    }


def _assert_golden(name: str, got: dict[str, np.ndarray], tag: str = "", prefix: str = "") -> None:
    for part, value in got.items():
        golden = np.load(GOLDEN_DIR / f"{prefix}{name}_{part}.npy")
        assert golden.shape == value.shape, (prefix, name, part, tag)
        assert np.array_equal(golden, value, equal_nan=True), (prefix, name, part, tag)


@pytest.mark.parametrize("name", sorted(_SEEDS))
def test_the_walker_reproduces_its_pre_streaming_goldens_bit_for_bit(name) -> None:
    """Purge width 0 reproduces T4's goldens (the pre-streaming walker) bit for bit."""
    _assert_golden(name, _golden_outputs(name, 0))


@pytest.mark.parametrize("name", sorted(_SEEDS))
def test_the_registered_walker_reproduces_its_purged_goldens_bit_for_bit(name) -> None:
    _assert_golden(name, _golden_outputs(name, None), prefix=PURGED)
    stack, target, spec, dates = _golden_case(name)
    with threadpool_limits(1):
        via_spec = spec.combine(stack, target, row_session_dates=dates)
    assert np.array_equal(via_spec, np.load(GOLDEN_DIR / f"{PURGED}{name}_forecast.npy"), True)


def test_the_golden_cases_exercise_what_they_name() -> None:
    lam = {name: np.load(GOLDEN_DIR / f"{name}_lambdas.npy") for name in _SEEDS}
    assert all(v.size >= 10 for v in lam.values())  # many refits each
    assert len(np.unique(np.concatenate(list(lam.values())))) > 1  # lambda selection varies
    w = np.load(GOLDEN_DIR / "constant_member_weights.npy")
    assert (w[:, 2] == 0).any() and (w[:, 2] != 0).any()  # absent early, present later
    f = np.load(GOLDEN_DIR / "min_members_edge_forecast.npy")
    assert np.isfinite(f).any() and np.isnan(f[40:]).any()  # cells on both sides of the floor


def _open_windows(n: int, h: int) -> list[set[int]]:
    """The opens each row's target window spans, from forward_returns' own reads (found by
    perturbing each open): row t's target ln(open[t + h + 1] / open[t + 1]) spans t + 1 .. t + h + 1.
    Empty for a row with no target."""
    from src.intelligence.research.panel import forward_returns

    opens = np.exp(np.random.default_rng(1).standard_normal((n, 1)).cumsum(axis=0) * 0.01)
    base = forward_returns(opens, horizon=h)[:, 0]
    reads: list[set[int]] = [set() for _ in range(n)]
    for j in range(n):
        bumped = opens.copy()
        bumped[j] *= 1.01
        changed = ~np.isclose(forward_returns(bumped, horizon=h)[:, 0], base, equal_nan=True)
        for r in np.flatnonzero(changed):
            reads[r].add(j)
    return [set(range(min(r), max(r) + 1)) if r else set() for r in reads]


def _purge_violations(windows, lo, hi, b0, b1, width) -> tuple[set[int], set[int]]:
    """(train rows whose target window shares an open with a validation row's, rows dropped
    that share none): both must be empty."""
    left, right = cm.inner_training_ranges(lo, hi, b0, b1, width)
    trained = set(range(*left)) | set(range(*right))
    held = set().union(*(windows[r] for r in range(b0, b1)))
    sharing = {r for r in range(lo, hi) if not b0 <= r < b1 and windows[r] & held}
    dropped = set(range(lo, hi)) - trained - set(range(b0, b1))
    return trained & sharing, dropped - sharing


def test_the_purge_drops_exactly_the_rows_sharing_an_open_with_the_held_out_rows_at_h5() -> None:
    """Lead ruling 2026-12-07: the purge width comes from the outer embargo's own source
    (`overlap_rows`), no train row's target window shares an open with a validation row's, and
    no other row is dropped. At h = 5 that is 5 rows a side."""
    from src.intelligence.research.panel import fwd_span

    h = 5
    embargo = fwd_span(h)
    width = cm.overlap_rows(embargo)
    assert (embargo, width) == (6, 5)
    windows = _open_windows(120, h)
    assert windows[10] == set(range(11, 17))
    lo, hi = 0, 110
    for b0, b1 in ((30, 40), (0, 12), (95, 110), (3, 10), (50, 51)):
        assert _purge_violations(windows, lo, hi, b0, b1, width) == (set(), set()), (b0, b1)
    # one row narrower leaks, one row wider drops a row that shares nothing
    leaks, _ = _purge_violations(windows, lo, hi, 30, 40, width - 1)
    _, extra = _purge_violations(windows, lo, hi, 30, 40, width + 1)
    assert leaks == {25, 44} and extra == {24, 45}
    assert cm.inner_training_ranges(lo, hi, 30, 40, 0) == ((lo, 30), (40, hi))


def test_the_walker_purges_every_inner_block_by_the_outer_embargos_width(monkeypatch) -> None:
    h = 5
    spec = MultiInputRidgeSpec(30, 7, 6, _GRID, 5, 0.08, 4)
    stack, target = _golden_case("complete")[:2]
    windows = _open_windows(len(stack), h)
    seen: list = []
    real = cm.inner_training_ranges

    def spy(lo, hi, b0, b1, width):
        seen.append((lo, hi, b0, b1, width))
        return real(lo, hi, b0, b1, width)

    monkeypatch.setattr(cm, "inner_training_ranges", spy)
    folds: list = []
    walk_forward_ridge_multi(stack, target, spec, fold_moments_out=folds)
    monkeypatch.undo()  # the checks below call the real split
    assert seen and {w for *_, w in seen} == {cm.overlap_rows(spec.embargo)}
    for lo, hi, b0, b1, width in seen:
        assert _purge_violations(windows, lo, hi, b0, b1, width) == (set(), set())
    for fold in folds:  # the outer gap is the same width: no training target reaches row p
        assert fold["p"] - fold["hi"] == cm.overlap_rows(spec.embargo)
        assert (
            not set().union(*(windows[r] for r in range(fold["lo"], fold["hi"])))
            & windows[fold["p"]]
        )


def _leaky_panel(seed: int, n: int = 300, m: int = 8, k: int = 12, h: int = 5):
    """Overlapping h = 5 rolling-sum targets and persistent members (AR(1), phi 0.98) that are
    independent of them: a training row beside a held-out block shares part of its target with
    the block, so the unpurged inner fit rewards memorizing (small lambda)."""
    rng = np.random.default_rng(seed)
    shocks = rng.standard_normal((n + h + 1, m))
    target = np.lib.stride_tricks.sliding_window_view(shocks[1:], h, axis=0)[:n].sum(axis=-1)
    x = np.empty((n, m, k))
    x[0] = rng.standard_normal((m, k))
    for t in range(1, n):
        x[t] = 0.98 * x[t - 1] + np.sqrt(1 - 0.98**2) * rng.standard_normal((m, k))
    return x.astype(np.float32), target


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_the_purge_chooses_a_larger_lambda_on_a_planted_overlap_leak(seed) -> None:
    spec = MultiInputRidgeSpec(40, 10, 6, (0.1, 0.3, 1.0, 3.0, 10.0, 30.0, 100.0), 5, 0.08, 1)
    stack, target = _leaky_panel(seed)
    chosen = {}
    for purge in (0, None):
        lambdas: list = []
        with threadpool_limits(1):
            _walk(stack, target, spec, purge, fold_lambdas_out=lambdas)
        chosen[purge] = float(np.mean(np.log(lambdas)))
    assert chosen[None] > chosen[0], chosen  # mean log lambda across the folds


class _RecordingSource:
    """A row source over an in-memory stack that records every read and hands out copies."""

    def __init__(self, stack: np.ndarray) -> None:
        self.stack = stack
        self.reads: list[tuple[int, int]] = []

    @property
    def shape(self):
        return self.stack.shape

    def rows(self, lo: int, hi: int) -> np.ndarray:
        self.reads.append((lo, hi))
        return self.stack[lo:hi].copy()


def _passes(reads: list[tuple[int, int]]) -> list[list[tuple[int, int]]]:
    """Split a read log into passes: a pass ends when a read starts below the previous end."""
    out: list[list[tuple[int, int]]] = [[]]
    for lo, hi in reads:
        if out[-1] and lo < out[-1][-1][1]:
            out.append([])
        out[-1].append((lo, hi))
    return out


@pytest.mark.parametrize("prefix", sorted(_VARIANTS))
@pytest.mark.parametrize("name", sorted(_SEEDS))
@pytest.mark.parametrize("block_rows", [1, 7, 64, 150])
def test_every_block_size_reproduces_the_goldens_and_reads_each_row_once_a_pass(
    name, block_rows, prefix
) -> None:
    """Both walkers (purge 0: T4's goldens; the registered purge: T4b's) at block sizes 1, 7,
    64 and n, through an ndarray and through a row source that records its reads."""
    purge = _VARIANTS[prefix]
    stack = _golden_case(name)[0]
    source = _RecordingSource(stack)
    tag = f"array {block_rows}"
    _assert_golden(name, _golden_outputs(name, purge, block_rows=block_rows), tag, prefix)
    got = _golden_outputs(name, purge, stack=source, block_rows=block_rows)
    _assert_golden(name, got, f"source {block_rows}", prefix)
    passes = _passes(source.reads)
    assert len(passes) == 2, passes[:3]
    first, second = passes
    assert first[0][0] == 0 and first[-1][1] == len(stack)  # pass 1 reads every row
    for one_pass in passes:
        counts = np.zeros(len(stack), dtype=int)
        for lo, hi in one_pass:
            assert 0 < hi - lo <= block_rows
            counts[lo:hi] += 1
        assert counts.max() == 1  # each row at most once a pass
    assert all(a[1] <= b[0] for a, b in zip(second, second[1:]))  # increasing order


def test_the_sinks_do_not_move_the_forecast_and_the_moments_sink_matches_the_others() -> None:
    stack, target, spec, dates = _golden_case("missing")
    with threadpool_limits(1):
        bare = walk_forward_ridge_multi(stack, target, spec, row_session_dates=dates)
        lambdas: list = []
        weights: list = []
        moments: list = []
        full = walk_forward_ridge_multi(
            stack,
            target,
            spec,
            row_session_dates=dates,
            block_rows=7,
            fold_lambdas_out=lambdas,
            fold_weights_out=weights,
            fold_moments_out=moments,
        )
        only_moments = walk_forward_ridge_multi(
            stack, target, spec, row_session_dates=dates, fold_moments_out=[]
        )
    assert np.array_equal(bare, full, equal_nan=True)
    assert np.array_equal(bare, only_moments, equal_nan=True)
    assert len(moments) == len(lambdas) == len(weights)
    for fold, lam, w in zip(moments, lambdas, weights, strict=True):
        assert fold["lam"] == lam
        k = stack.shape[2]
        assert fold["gram"].shape == (k, k) and fold["cov_y"].shape == (k,)
        b = np.linalg.solve(fold["gram"] + lam * np.eye(k), fold["cov_y"])
        np.testing.assert_array_equal(np.where(fold["present"], b, 0.0), w)
        assert fold["hi"] == fold["p"] - spec.embargo + 1 and fold["q"] > fold["p"]


def test_a_row_source_needs_its_block_size() -> None:
    stack, target, spec, _ = _golden_case("complete")
    with pytest.raises(ValueError, match="block_rows"):
        walk_forward_ridge_multi(_RecordingSource(stack), target, spec)


def test_streaming_holds_less_than_the_in_memory_moments_at_k_199() -> None:
    """At K = 199 and n = 4,000 the pair moments dominate (each packed pair array is
    (n + 1) x K (K + 1) / 2 float64, about 0.64 GB). The pre-streaming walker held the kernel's
    per-row arrays and their cumsum copies at once (`_row_moments_multi` at a374f1a9e: two
    copies of every moment array); the streamed walker holds one prefix copy plus a block. The
    traced peak must be below the two copies the in-memory path held (tracemalloc sees numba's
    arrays: measured, the kernel's output nbytes equal its traced peak)."""
    import tracemalloc

    n, m, k = 4000, 2, 199
    rng = np.random.default_rng(3)
    stack = rng.standard_normal((n, m, k)).astype(np.float32)
    target = rng.standard_normal((n, m))
    spec = MultiInputRidgeSpec(252, 21, 6, (1.0, 10.0), 2, 0.08, 1)
    pairs = k * (k + 1) // 2
    in_memory_moments = 2 * (n + 1) * (2 * pairs + 4 * k + 1) * 8  # kernel output + cumsum copy
    source = _RecordingSource(stack)
    tracemalloc.start()
    try:
        with threadpool_limits(1):
            walk_forward_ridge_multi(source, target, spec, block_rows=64)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < in_memory_moments, (peak, in_memory_moments)
    assert peak < 0.6 * in_memory_moments  # one prefix copy and a block, not two copies


def _capture(prefix: str) -> None:
    """Write one variant's goldens. "" (T4) was captured at d46bc8baf on the pre-streaming code;
    "purged_" (T4b) after the purge edit. Never recapture a variant from later code."""
    GOLDEN_DIR.mkdir(parents=True, exist_ok=True)
    for name in sorted(_SEEDS):
        for part, value in _golden_outputs(name, _VARIANTS[prefix]).items():
            np.save(GOLDEN_DIR / f"{prefix}{name}_{part}.npy", value)
            print(prefix, name, part, value.shape)


if __name__ == "__main__":
    import sys

    if sys.argv[1:2] == ["--capture"]:
        _capture(sys.argv[2] if len(sys.argv) > 2 else "")


def test_a_member_missing_everywhere_is_the_book_without_it() -> None:
    """Todo 846 option A: a blanked member has weight 0 and never counts toward min_members."""
    stack, target = _panel(t=60, m=6, k=3)
    blanked = np.concatenate([stack, np.full((*stack.shape[:2], 1), np.nan)], axis=2)
    spec = MultiInputRidgeSpec(20, 5, 2, (1.0, 10.0), 2, 0.08, 3)
    np.testing.assert_allclose(
        spec.combine(blanked, target), spec.combine(stack, target), rtol=0, atol=1e-12
    )
    short = dataclasses.replace(spec, min_members=4)
    assert np.isnan(short.combine(blanked, target)).all()

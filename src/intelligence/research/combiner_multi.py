"""The multi-input ridge: the combined-feature book's combiner (todo 442, attempt 1).

Task 1 of the certificate plan (`docs/plans/2026-12-06-combined-feature-book-plan.md`); the
design is `docs/plans/2026-12-06-combined-feature-book-prereg-draft.md` section 4.3. A second
combiner beside the certified `RidgeSpec`, whose definitions do not move: at every refit the
training window is the last `window_rows` panel rows before an `embargo` gap, the members are
standardized each over the cells that enter the fit (a finite target and the member finite), a
member missing on a cell sits at its standardized mean and contributes no term to the forecast,
and lambda is chosen inside the window by `inner_blocks`-block cross-validation over a pinned
grid, ties to the larger value. A cell under `min_members` present members has no forecast.

The fold moments come from one fused per-row accumulation and prefix sums, so an inner fit over
"every block but this one" is a difference of two contiguous ranges per side. The per-row
statistics, over the cells with a finite target: `cnt`; per member `n[a]` (the member finite),
`sx[a]`, `sy[a]`, `sxy[a]` over those cells; per pair `sxx[a, b]`, `n_ab[a, b]` over the cells
where both are finite, stored packed (upper triangle). The standardized moments follow the
declared identity: a member absent on a cell sits at its standardized mean, so
`E[z_a z_b] = (n_ab / cnt) * (sxx / n_ab - mu_a mu_b) / (sd_a sd_b)` over the cells where both
are present, exact when the data is complete (pinned by the certified-ridge test at 1e-9).
Under missingness it is an approximation, not the exact zero-filled moment: the cross term
uses each member's overall mean instead of its mean over the pair's cells, so the error vanishes
only when those means agree (members centred on their own cells, or one shared listing pattern).
On centred ranks it is about 1e-14 when the target is finite wherever a member is and about
1e-3 when target gaps cut into the cross-section; a non-centred input is outside the contract
(independent review of 2026-12-06, finding 2).

Determinism: closed form, no randomness, float64 accumulation whatever the stack dtype. Two
calls at the same inputs are bit-identical.

Streaming (plan 2, T4; docs/plans/2026-12-07-442-plan2-counted-run.md): the stack is read from a
`RowSource` in row blocks, so the real [n, m, K] stack never has to be resident. Pass 1 builds the
prefix moments block by block: each block's per-row moments get the running prefix (the carry)
as their row 0, and one `np.cumsum` over that runs the same sequential additions, in the same
order, as one cumsum over every row, so the prefix arrays are bit-identical at any block size
(never `carry + cumsum(block)`, which sums in another order). Pass 2 walks the refits over a ring
buffer that holds the rows from the current window's start to the current fold's end, so each row
is read at most once per pass. A plain ndarray is a one-block source; the per-row arithmetic is
the kernel's, unchanged.
"""

import dataclasses
import datetime
from typing import Protocol

import numpy as np
from numba import njit

from src.intelligence.research.combiner import _refit_grid

_EPS = np.finfo(np.float64).eps


@njit(cache=True)
def _row_moments_multi_kernel(stack, target):  # pragma: no cover - numba
    """Per-row multi-input moments over the cells with a finite target. The pair arrays are
    packed upper triangle: index(a, b) for a <= b is a * k - a * (a - 1) // 2 + (b - a). (The
    plan's stated formula with a * (a + 1) // 2 collides (0, 2) with (1, 1) at k = 3; the
    deviation is reported to the lead with the finding.)"""
    n, m, k = stack.shape
    p = k * (k + 1) // 2
    cnt = np.zeros(n + 1)
    n_a = np.zeros((n + 1, k))
    sx = np.zeros((n + 1, k))
    sy = np.zeros((n + 1, k))
    sxy = np.zeros((n + 1, k))
    sxx = np.zeros((n + 1, p))
    nab = np.zeros((n + 1, p))
    mask = np.zeros(k, dtype=np.bool_)
    for t in range(n):
        o = t + 1
        for i in range(m):
            y = np.float64(target[t, i])
            if not np.isfinite(y):
                continue
            cnt[o] += 1.0
            for a in range(k):
                v = np.float64(stack[t, i, a])
                mask[a] = np.isfinite(v)
                if mask[a]:
                    n_a[o, a] += 1.0
                    sx[o, a] += v
                    sy[o, a] += y
                    sxy[o, a] += v * y
            for a in range(k):
                if not mask[a]:
                    continue
                va = np.float64(stack[t, i, a])
                base = a * k - a * (a - 1) // 2
                for b in range(a, k):
                    if not mask[b]:
                        continue
                    j = base + (b - a)
                    sxx[o, j] += va * np.float64(stack[t, i, b])
                    nab[o, j] += 1.0
    return cnt, n_a, sx, sy, sxy, sxx, nab


class RowSource(Protocol):
    """Rows of a member stack, read in increasing order and restartable (one walk reads it twice:
    pass 1 for the moments, pass 2 for the folds)."""

    @property
    def shape(self) -> tuple[int, int, int]: ...

    def rows(self, lo: int, hi: int) -> np.ndarray:
        """The stack's rows [lo, hi): [hi - lo, m, K] (float32 on the real path)."""
        ...


class ArraySource:
    """An in-memory stack as a row source (views, no copy)."""

    def __init__(self, stack: np.ndarray) -> None:
        self._stack = stack

    @property
    def shape(self) -> tuple[int, int, int]:
        n, m, k = self._stack.shape  # unpacked: refuses a stack that is not 3-d
        return n, m, k

    def rows(self, lo: int, hi: int) -> np.ndarray:
        return self._stack[lo:hi]


def _row_moments_multi(
    source: RowSource, target: np.ndarray, block_rows: int
) -> tuple[np.ndarray, ...]:
    """Prefix sums over rows of the per-row moments; index r holds rows < r. Accumulated block by
    block: a block's kernel output has row 0 free (the kernel leaves it zero), which takes the
    running prefix, and an in-place cumsum then continues the whole-panel sum exactly."""
    n = source.shape[0]
    prefix: tuple[np.ndarray, ...] | None = None
    for lo in range(0, n, block_rows):
        hi = min(lo + block_rows, n)
        parts = _row_moments_multi_kernel(
            np.ascontiguousarray(source.rows(lo, hi)), np.ascontiguousarray(target[lo:hi])
        )
        if hi - lo == n:  # one block: the kernel output becomes the prefix, no second copy
            for part in parts:
                np.cumsum(part, axis=0, out=part)
            return tuple(parts)
        if prefix is None:
            prefix = tuple(np.zeros((n + 1, *part.shape[1:])) for part in parts)
        for full, part in zip(prefix, parts, strict=True):
            part[0] = full[lo]  # the carry: the prefix through row lo - 1
            np.cumsum(part, axis=0, out=full[lo : hi + 1])
    if prefix is None:
        raise ValueError("an empty stack has no moments")
    return prefix


class _RowRing:
    """The rows [start, end) of a source, at most `capacity` of them, in a ring (row r at slot
    r % capacity). `advance(lo, hi)` reads the rows not yet held, in increasing order and in
    pieces of at most `block_rows`, so a monotone walk reads each row at most once; `take(lo, hi)`
    returns rows as float64, filled straight from the ring (one copy). An in-memory stack needs
    no ring: its rows are views, taken directly."""

    def __init__(self, source: RowSource, capacity: int, block_rows: int) -> None:
        self._source = source
        self._direct = isinstance(source, ArraySource)
        self._capacity = capacity
        self._block_rows = block_rows
        self._ring: np.ndarray | None = None
        self._start = 0
        self._end = 0

    def _pieces(self, lo: int, hi: int):
        """(slot start, slot end, offset from lo) of rows [lo, hi): at most two, split at the
        ring's end."""
        a = lo
        while a < hi:
            s = a % self._capacity
            e = s + min(hi - a, self._capacity - s)
            yield s, e, a - lo
            a += e - s

    def advance(self, lo: int, hi: int) -> None:
        if self._direct:
            return
        if hi - lo > self._capacity or lo < self._start:
            raise ValueError(f"rows [{lo}, {hi}) are outside the ring's monotone walk")
        if lo > self._end:  # rows [end, lo) are never asked for: skip them unread
            self._start = self._end = lo
        for a in range(self._end, hi, self._block_rows):
            b = min(a + self._block_rows, hi)
            block = self._source.rows(a, b)
            if self._ring is None:
                self._ring = np.empty((self._capacity, *block.shape[1:]), dtype=block.dtype)
            for s, e, o in self._pieces(a, b):
                self._ring[s:e] = block[o : o + e - s]
        self._end = max(self._end, hi)
        self._start = max(self._start, lo, self._end - self._capacity)

    def take(self, lo: int, hi: int) -> np.ndarray:
        if self._direct:
            return np.asarray(self._source.rows(lo, hi), dtype=np.float64)
        if lo < self._start or hi > self._end:
            raise ValueError(f"rows [{lo}, {hi}) are not held (ring [{self._start}, {self._end}))")
        assert self._ring is not None
        out = np.empty((hi - lo, *self._ring.shape[1:]))
        for s, e, o in self._pieces(lo, hi):
            out[o : o + e - s] = self._ring[s:e]
        return out


def _range_sums(
    parts: tuple[np.ndarray, ...], lo: int, hi: int
) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """The accumulated sums over rows [lo, hi) and, beside each, the absolute scale of the two
    prefix values the difference cancels (the zero-variance rounding bound's numerator)."""
    values = [prefix[hi] - prefix[lo] for prefix in parts]
    scales = [np.abs(prefix[hi]) + np.abs(prefix[lo]) for prefix in parts]
    return values, scales


def _add_sums(
    a: tuple[list[np.ndarray], list[np.ndarray]],
    b: tuple[list[np.ndarray], list[np.ndarray]],
) -> tuple[list[np.ndarray], list[np.ndarray]]:
    """The sums of two disjoint row ranges (an inner fit's "every block but this one")."""
    values = [x + y for x, y in zip(a[0], b[0])]
    scales = [x + y for x, y in zip(a[1], b[1])]
    return values, scales


def _fit_moments(
    sums: tuple[list[np.ndarray], list[np.ndarray]],
    spec: "MultiInputRidgeSpec",
    window_cells: float,
    idx: np.ndarray,
    diag_idx: np.ndarray,
):
    """(present, mu, sd, G, c) from the accumulated sums of one row set, or None when the set's
    finite-target cells are under `min_obs_fraction` of the window's cells.

    `idx` is the [k, k] map to the packed pair index and `diag_idx` the packed diagonal; both
    depend only on k, so the walk builds them once."""
    cnt = sums[0][0]
    n_a, sx, sy, sxy, sxx, nab = sums[0][1:]
    sxx_scale = sums[1][5]
    if cnt <= 0 or cnt < spec.min_obs_fraction * window_cells:
        return None
    safe_n = np.where(n_a > 0.0, n_a, 1.0)
    present = n_a > 0.0
    mu = np.where(present, sx / safe_n, 0.0)
    var = sxx[diag_idx] / safe_n - mu * mu
    rounding = _EPS * (sxx_scale[diag_idx] + safe_n * mu * mu) / safe_n
    present = present & (var > rounding)
    sd = np.sqrt(np.where(present, var, 1.0))
    both = present[:, None] & present[None, :]
    n_ab = nab[idx]
    safe_ab = np.where(n_ab > 0.0, n_ab, 1.0)
    gram = np.where(
        both & (n_ab > 0.0),
        (n_ab / cnt)
        * (sxx[idx] / safe_ab - mu[:, None] * mu[None, :])
        / (sd[:, None] * sd[None, :]),
        0.0,
    )
    gram = (gram + gram.T) / 2.0  # the packed unpack is upper triangular; make it symmetric
    cov_y = np.where(
        present,
        (n_a / cnt) * (sxy / safe_n - mu * sy / safe_n) / np.where(present, sd, 1.0),
        0.0,
    )
    return present, mu, sd, gram, cov_y


def _predict_rows(
    stack: np.ndarray, mu: np.ndarray, sd: np.ndarray, b: np.ndarray, min_members: int
) -> np.ndarray:
    """The forecast of one fold over its rows: the sum of the present members' z_k b_k, NaN
    where a cell holds fewer than `min_members` present members."""
    x = np.asarray(stack, dtype=np.float64)  # the ring hands float64 rows: no second copy
    present = np.isfinite(x)
    z = np.where(present, (x - mu) / sd, 0.0)
    pred = z @ b
    count = present.sum(axis=-1)
    return np.where(count >= min_members, pred, np.nan)


@dataclasses.dataclass(frozen=True)
class MultiInputRidgeSpec:
    """Walk-forward multi-input ridge settings, all counted in panel rows."""

    window_rows: int
    refit_rows: int
    embargo: int
    lambda_grid: tuple[float, ...]
    inner_blocks: int
    min_obs_fraction: float
    min_members: int
    refit_anchor: datetime.date | None = None

    @property
    def training_rows(self) -> int:
        return self.window_rows + self.embargo

    def __post_init__(self) -> None:
        if self.window_rows < 1 or self.refit_rows < 1 or self.embargo < 1:
            raise ValueError(f"window_rows, refit_rows and embargo must be positive: {self}")
        if not self.lambda_grid or not all(np.isfinite(g) and g > 0 for g in self.lambda_grid):
            raise ValueError(f"lambda_grid must be non-empty and positive: {self}")
        if self.inner_blocks < 1:
            raise ValueError(f"inner_blocks must be at least 1: {self}")
        if not (0.0 < self.min_obs_fraction <= 1.0):
            raise ValueError(f"min_obs_fraction must be in (0, 1]: {self}")
        if self.min_members < 1:
            raise ValueError(f"min_members must be at least 1: {self}")

    def combine(
        self, stack: np.ndarray, target: np.ndarray, *, row_session_dates: np.ndarray | None = None
    ) -> np.ndarray:
        return walk_forward_ridge_multi(stack, target, self, row_session_dates=row_session_dates)


def walk_forward_ridge_multi(
    stack: np.ndarray | RowSource,
    target: np.ndarray,
    spec: MultiInputRidgeSpec,
    *,
    row_session_dates: np.ndarray | None = None,
    block_rows: int | None = None,
    fold_lambdas_out: list | None = None,
    fold_weights_out: list | None = None,
    fold_moments_out: list | None = None,
) -> np.ndarray:
    """Combined forecast [n, m] float64 from a member stack [n, m, K] (an ndarray or a
    `RowSource`) and its target [n, m]. `row_session_dates` [n] is required with
    spec.refit_anchor and not read without it. `block_rows` is the rows a source read holds (pass
    1's moment blocks and pass 2's reads); None reads an ndarray as one block and refuses a
    source. The output is bit-identical at every block size.

    Sinks, none of which changes the returned forecast: `fold_lambdas_out` receives the chosen
    lambda of each refit, `fold_weights_out` the fitted standardized weights b of each refit
    ([K], zero where the member is absent for the window), and `fold_moments_out` one dict per
    refit with the refit's rows (`p`, `q`: the rows it forecasts; `lo`, `hi`: its training
    window), the window's standardized Gram matrix `gram` [K, K], its covariance with the target
    `cov_y` [K], the `present` mask, the standardization `mu` and `sd`, and the chosen `lam`.

    Inner cross-validation purge (plan 2 R1, T4b; lead ruling 2026-12-07): each held-out block
    [b0, b1) is fitted on the window's other rows less `overlap_rows(spec.embargo)` rows on each
    side, [lo, b0 - w) and [b1 + w, hi), clipped to the window: exactly the rows whose target
    shares an open with a held-out row's target, the same rows the outer fit leaves out before a
    forecast row. Without it a training row next to the block shares part of its target with
    the block, the held-out error understates the fit's error at small lambda, and the choice
    biases lambda low."""
    return _walk_forward(
        stack,
        target,
        spec,
        purge_rows=overlap_rows(spec.embargo),
        row_session_dates=row_session_dates,
        block_rows=block_rows,
        fold_lambdas_out=fold_lambdas_out,
        fold_weights_out=fold_weights_out,
        fold_moments_out=fold_moments_out,
    )


def overlap_rows(embargo: int) -> int:
    """Rows on each side of a row whose target shares an open with that row's target: with
    `embargo` = fwd_span(h) = h + 1, a target ln(open[t + h + 1] / open[t + 1]) reads opens
    t + 1 .. t + h + 1, so rows within h = embargo - 1 of each other share one. The one source of
    both the outer fit's gap (a fold at row p trains on rows before p - overlap_rows) and the
    inner cross-validation's purge."""
    return embargo - 1


def inner_training_ranges(
    lo: int, hi: int, b0: int, b1: int, purge_rows: int
) -> tuple[tuple[int, int], tuple[int, int]]:
    """The two training row ranges of the held-out block [b0, b1) of the window [lo, hi): the
    window's other rows less `purge_rows` on each side of the block, clipped to the window (an
    empty range is (x, x))."""
    left = (lo, max(lo, b0 - purge_rows))
    right = (min(hi, b1 + purge_rows), hi)
    return left, right


def _walk_forward(
    stack: np.ndarray | RowSource,
    target: np.ndarray,
    spec: MultiInputRidgeSpec,
    *,
    purge_rows: int,
    row_session_dates: np.ndarray | None = None,
    block_rows: int | None = None,
    fold_lambdas_out: list | None = None,
    fold_weights_out: list | None = None,
    fold_moments_out: list | None = None,
) -> np.ndarray:
    """walk_forward_ridge_multi with the inner purge width as an argument (0 is the pre-R1
    walker, kept reachable for the goldens' equality test only)."""
    if purge_rows < 0:
        raise ValueError(f"purge_rows must be non-negative: {purge_rows}")
    source: RowSource = ArraySource(stack) if isinstance(stack, np.ndarray) else stack
    shape = source.shape
    if len(shape) != 3 or target.shape != tuple(shape[:2]):
        raise ValueError(f"stack {shape} and target {target.shape} do not align")
    n, m, k = shape
    if block_rows is None:
        if not isinstance(stack, np.ndarray):
            raise ValueError("a RowSource needs block_rows")
        block_rows = max(n, 1)
    if block_rows < 1:
        raise ValueError(f"block_rows must be positive: {block_rows}")
    combined = np.full((n, m), np.nan)
    positions = _refit_grid(n, spec, row_session_dates)  # type: ignore[arg-type]  # same fields
    if positions.size == 0:
        return combined
    parts = _row_moments_multi(source, target, block_rows)
    rows_i = np.arange(k)[:, None]
    cols_i = np.arange(k)[None, :]
    upper = rows_i * k - rows_i * (rows_i - 1) // 2 + (cols_i - rows_i)
    lower = cols_i * k - cols_i * (cols_i - 1) // 2 + (rows_i - cols_i)
    idx = np.where(rows_i <= cols_i, upper, lower)  # symmetric map to the packed pair index
    diag_idx = np.arange(k) * k - np.arange(k) * (np.arange(k) - 1) // 2
    window_cells = float(spec.window_rows * m)
    grid = sorted(spec.lambda_grid, reverse=True)  # walk from the largest lambda down
    eye = np.eye(k)
    ends = np.append(positions[1:], n)
    folds = []  # (p, q, lo, hi): the rows a refit forecasts and its training window
    for p, q in zip(positions, ends, strict=True):
        hi = int(p) - overlap_rows(spec.embargo)
        folds.append((int(p), int(q), max(0, hi - spec.window_rows), hi))
    ring = _RowRing(source, max(q - lo for _, q, lo, _ in folds), block_rows)
    for p, q, lo, hi in folds:
        fit = _fit_moments(_range_sums(parts, lo, hi), spec, window_cells, idx, diag_idx)
        if fit is None:
            continue
        ring.advance(lo, q)  # the window and the fold's rows: each row read once per pass
        present, mu, sd, gram, cov_y = fit
        # inner cross-validation: each block fitted on the other blocks, less the purge
        edges = (
            lo + np.round(np.arange(spec.inner_blocks + 1) * (hi - lo) / spec.inner_blocks)
        ).astype(int)
        sse = np.zeros(len(grid))
        for b0, b1 in zip(edges[:-1], edges[1:], strict=True):
            left, right = inner_training_ranges(lo, hi, int(b0), int(b1), purge_rows)
            other = _add_sums(_range_sums(parts, *left), _range_sums(parts, *right))
            fit_o = _fit_moments(other, spec, window_cells, idx, diag_idx)
            if fit_o is None:
                continue
            mu_o, sd_o, gram_o, cov_o = fit_o[1], fit_o[2], fit_o[3], fit_o[4]
            y = target[b0:b1]
            y_fin = np.isfinite(y)
            if not y_fin.any():
                continue  # the block contributes nothing to the summed squared error
            x = ring.take(b0, b1)
            z = np.where(np.isfinite(x), (x - mu_o) / sd_o, 0.0)
            for li, lam in enumerate(grid):
                b_lam = np.linalg.solve(gram_o + lam * eye, cov_o)
                pred = z @ b_lam
                good = y_fin & np.isfinite(pred)
                if good.any():
                    diff = (pred - y)[good]
                    sse[li] += float(np.sum(diff * diff))
        chosen = grid[0]
        best = None
        for li, lam in enumerate(grid):  # the first strict minimum keeps the larger lambda
            if best is None or sse[li] < best:
                best = sse[li]
                chosen = lam
        b = np.linalg.solve(gram + chosen * eye, cov_y)
        if not np.all(np.isfinite(b)):
            continue
        combined[p:q] = _predict_rows(ring.take(p, q), mu, sd, b, spec.min_members)
        if fold_lambdas_out is not None:
            fold_lambdas_out.append(chosen)
        if fold_weights_out is not None:
            weights = np.zeros(k)
            weights[present] = b[present]
            fold_weights_out.append(weights.copy())
        if fold_moments_out is not None:
            fold_moments_out.append(
                {
                    "p": int(p),
                    "q": int(q),
                    "lo": int(lo),
                    "hi": int(hi),
                    "gram": gram.copy(),
                    "cov_y": cov_y.copy(),
                    "present": present.copy(),
                    "mu": mu.copy(),
                    "sd": sd.copy(),
                    "lam": chosen,
                }
            )
    return combined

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
"""

import dataclasses
import datetime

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


def _row_moments_multi(stack: np.ndarray, target: np.ndarray) -> tuple[np.ndarray, ...]:
    """Prefix sums over rows of the per-row moments; index r holds rows < r."""
    parts = _row_moments_multi_kernel(np.ascontiguousarray(stack), np.ascontiguousarray(target))
    return tuple(np.cumsum(a, axis=0) for a in parts)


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
    x = stack.astype(np.float64)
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
    stack: np.ndarray,
    target: np.ndarray,
    spec: MultiInputRidgeSpec,
    *,
    row_session_dates: np.ndarray | None = None,
    fold_lambdas_out: list | None = None,
    fold_weights_out: list | None = None,
) -> np.ndarray:
    """Combined forecast [n, m] float64 from a member stack [n, m, K] and its target [n, m].
    `row_session_dates` [n] is required with spec.refit_anchor and not read without it.
    `fold_lambdas_out` receives the chosen lambda of each refit and `fold_weights_out` the
    fitted standardized weights b of each refit ([K], zero where the member is absent for the
    window); neither changes the returned forecast."""
    if stack.ndim != 3 or target.shape != stack.shape[:2]:
        raise ValueError(f"stack {stack.shape} and target {target.shape} do not align")
    n, m, k = stack.shape
    combined = np.full((n, m), np.nan)
    positions = _refit_grid(n, spec, row_session_dates)  # type: ignore[arg-type]  # same fields
    if positions.size == 0:
        return combined
    parts = _row_moments_multi(stack, target)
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
    for p, q in zip(positions, ends, strict=True):
        hi = p - spec.embargo + 1
        lo = max(0, hi - spec.window_rows)
        fit = _fit_moments(_range_sums(parts, lo, hi), spec, window_cells, idx, diag_idx)
        if fit is None:
            continue
        present, mu, sd, gram, cov_y = fit
        # inner cross-validation: each block fitted on the union of the other blocks
        edges = (
            lo + np.round(np.arange(spec.inner_blocks + 1) * (hi - lo) / spec.inner_blocks)
        ).astype(int)
        sse = np.zeros(len(grid))
        for b0, b1 in zip(edges[:-1], edges[1:], strict=True):
            other = _add_sums(_range_sums(parts, lo, b0), _range_sums(parts, b1, hi))
            fit_o = _fit_moments(other, spec, window_cells, idx, diag_idx)
            if fit_o is None:
                continue
            mu_o, sd_o, gram_o, cov_o = fit_o[1], fit_o[2], fit_o[3], fit_o[4]
            block = stack[b0:b1]
            y = target[b0:b1]
            y_fin = np.isfinite(y)
            if not y_fin.any():
                continue  # the block contributes nothing to the summed squared error
            x = block.astype(np.float64)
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
        combined[p:q] = _predict_rows(stack[p:q], mu, sd, b, spec.min_members)
        if fold_lambdas_out is not None:
            fold_lambdas_out.append(chosen)
        if fold_weights_out is not None:
            weights = np.zeros(k)
            weights[present] = b[present]
            fold_weights_out.append(weights.copy())
    return combined

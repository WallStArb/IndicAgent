"""Romano-Wolf StepM with per-series overlap and persistence lags (todo 669; lead ruling 2026-11-27).

`stepm.stepm` selects on each stored series with the plain Newey-West HAC t. A member certified on
the persistence-widened statistic (`hac_persistence`, design 2026-11-17) is then selected on a test
its certificate never covered: the stored series carries the target overlap of horizon h and the
persistence of the weights, and a plain lag under-states the standard error of a slow predictor.
This module is the same procedure with one change: series k's t is the flat-top test of
`hac_persistence.persistent_total_test` on the series itself, with `overlap_lags[k]` flat lags and a
Bartlett taper of newey_west_lag(n) + `persistence_lags[k]`, for the observed series and for every
bootstrap draw (a draw keeps its series' lags: the weights that set them are not resampled).

New module beside `stepm.py`, which stays byte-identical, so the attestation of the plain StepM
(`scripts/research/stepm_null_battery.stepm_source_sha256`) does not move. A universe with no
persistent member keeps calling `stepm.stepm`; this function is for a universe that has one, and
needs its own attestation (the StepM-level H0 cell of `null_battery_persistent_h5`). With every lag
zero it reproduces `stepm.stepm`'s t and selection up to floating point, not bit for bit, so it is
never substituted for the plain path.

Not yet the record statistic (review 2026-11-27): a member's record t is studentized on its
influence series (`timing.timing_influence`, which carries the fbar_L term of todo 547), and this
module studentizes the stored D_s itself, so the two differ for a slow member (one H0 panel: record
t 2.204, here 2.396). `scripts/research/select_books.py` therefore refuses any universe that holds a
persistent attempt; selection over one needs the attempt's influence series stored beside its D_s and
studentized here. Until then this module is the tested procedure only.

Pure: arrays in, result out.
"""

from __future__ import annotations

import numpy as np

from src.intelligence.statistics.bootstrap import stationary_bootstrap_indices
from src.intelligence.statistics.hac_persistence import persistent_total_test
from src.intelligence.statistics.stepm import StepMResult, _step_down_p


def stepm_persistent(
    series: np.ndarray,
    *,
    overlap_lags: np.ndarray,
    persistence_lags: np.ndarray,
    block_mean: float,
    max_horizon_sessions: int,
    reps: int,
    fwer: float,
    seed: int,
) -> StepMResult:
    """StepM over `series` [S sessions, K attempts] with attempt k tested at `overlap_lags[k]` flat
    lags and `persistence_lags[k]` extra taper lags. Same calendar, missing-session and +inf rules as
    `stepm.stepm` (studentize "draw")."""
    x = np.asarray(series, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] == 0:
        raise ValueError(
            f"series must be [sessions, attempts] with at least one attempt: {x.shape}"
        )
    q = np.asarray(overlap_lags, dtype=int)
    p = np.asarray(persistence_lags, dtype=int)
    if q.shape != (x.shape[1],) or p.shape != (x.shape[1],) or (q < 0).any() or (p < 0).any():
        raise ValueError("one non-negative overlap and persistence lag per attempt")
    if not block_mean > max_horizon_sessions:
        raise ValueError(
            f"block_mean {block_mean} must exceed the longest holding horizon "
            f"{max_horizon_sessions} sessions (design 7.3.2)"
        )
    if not 0 < fwer < 1 or reps < 1:
        raise ValueError(f"need 0 < fwer < 1 and reps >= 1, got {fwer}, {reps}")
    tests = [_test(x[:, k], int(q[k]), int(p[k])) for k in range(x.shape[1])]
    mean = np.array([h.mean for h in tests])
    t_obs = np.array([h.t for h in tests])
    idx = stationary_bootstrap_indices(x.shape[0], block_mean, reps, np.random.default_rng(seed))
    t_star = np.empty((reps, x.shape[1]))
    for b in range(reps):
        t_star[b] = [
            _draw_t(x[idx[b], k], mean[k], int(q[k]), int(p[k])) for k in range(x.shape[1])
        ]
    adjusted = _step_down_p(t_obs, t_star)
    return StepMResult(
        t=t_obs,
        adjusted_p=adjusted,
        selected=adjusted <= fwer,
        fwer=fwer,
        reps=reps,
        block_mean=block_mean,
    )


def _test(column: np.ndarray, overlap: int, persistence: int):
    finite = column[np.isfinite(column)]
    return persistent_total_test(float(finite.sum()), finite, len(finite), overlap, persistence)


def _draw_t(column: np.ndarray, sample_mean: float, overlap: int, persistence: int) -> float:
    """One draw's centred t at its series' lags; +inf under the rule of `stepm._draw_t` (a draw on
    fewer than two of the attempt's sessions, or a non-positive long-run variance, counts as an
    exceedance, so the error is conservative)."""
    finite = column[np.isfinite(column)]
    if len(finite) < 2:
        return np.inf
    try:
        h = _test(column, overlap, persistence)
    except ValueError:
        return np.inf
    return (h.mean - sample_mean) / h.se

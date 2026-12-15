"""Romano-Wolf StepM over a universe that holds attempts scored on the persistence-widened statistic
(todo 669; lead ruling 2026-11-27: selection uses the statistic each attempt is certified on).

`stepm.stepm` studentizes every attempt's stored D_s with the plain Newey-West HAC t. An attempt scored
with `e17_persistent` takes its standard error from its influence series (`timing.timing_influence`,
whose sum is the sum of D_s and which carries the fbar_L term of todo 547) with `overlap_lags` flat lags
and a Bartlett taper of newey_west_lag(n) + `persistence_lags`. Here that attempt's column is its stored
influence series over its scored sessions and its t is `hac_persistence.persistent_total_test` on it, the
record's statistic up to floating point (the record sums D_s, this sums the influence series). Every other
attempt is the plain path exactly as `stepm.stepm` computes it. One stationary-bootstrap index draw over
the joint calendar serves all attempts, so their dependence is kept; each draw is centred on the
attempt's own sample mean and studentized at the attempt's own lags (studentize "draw").

Block length: a persistent attempt's dependence reaches its overlap plus persistence lag, and a draw
whose blocks are shorter cannot carry it. The bootstrap block mean is therefore max(block_mean, 1 +
the largest overlap plus persistence lag of a persistent attempt): a definition, fixed before any run
(ledger draft 2026-11-27b item 10), not a tuned value. With no persistent attempt it is `block_mean`
and the result equals `stepm.stepm` (studentize "draw") exactly.

Overlap-lag studentization of plain attempts (ledger draft 2026-12-14f): the caller flags a D_s
column whose holding horizon is h > 1 sessions with overlap h - 1 and persistence 0, which is
`hac.hac_total_test` on the series itself, observed and in every draw. `bias_correct` (separately
switchable) divides each column's t* by sqrt(1 - kappa), the stationary bootstrap's shortfall in
the variance of a mean when the block is long against the series (`bias_scale`).

`stepm.py` stays byte-identical (its 2026-11-23 attestation stays valid); this module has its own
attestation, the StepM-level cells of `null_battery_persistent_h5_stepm`. Pure: arrays in, result out.
"""

from __future__ import annotations

import numpy as np

from src.intelligence.statistics.bootstrap import stationary_bootstrap_indices
from src.intelligence.statistics.hac import hac_mean_test
from src.intelligence.statistics.hac_persistence import persistent_total_test
from src.intelligence.statistics.stepm import StepMResult, _step_down_p


def effective_block_mean(
    block_mean: float,
    persistent: np.ndarray,
    overlap_lags: np.ndarray,
    persistence_lags: np.ndarray,
) -> float:
    """The bootstrap block mean: `block_mean`, raised to 1 + the largest overlap plus persistence
    lag of a persistent attempt."""
    reach = (np.asarray(overlap_lags) + np.asarray(persistence_lags))[np.asarray(persistent, bool)]
    return max(float(block_mean), float(reach.max()) + 1.0) if reach.size else float(block_mean)


def bias_scale(counts: np.ndarray, block_mean: float) -> np.ndarray:
    """sqrt(1 - kappa) per column of `counts` finite sessions: the draw's mean is centred on the
    sample mean, so its variance expects gamma_0 (1 - kappa), kappa = (2 / n) sum_{k=1}^{n-1}
    (1 - k / n) (1 - 1 / b)^k + 1 / n (no autocorrelation), about 2 b / n."""
    out = []
    for n in np.asarray(counts, dtype=int):
        k = np.arange(1, n)
        kappa = 2.0 / n * float(np.sum((1 - k / n) * (1 - 1 / block_mean) ** k)) + 1.0 / n
        if not kappa < 1:
            raise ValueError(f"no bias correction: {n} sessions against block mean {block_mean}")
        out.append(np.sqrt(1.0 - kappa))
    return np.array(out)


def overlap_studentization(horizons, stored=None) -> dict[str, np.ndarray]:
    """The `persistent`, `overlap_lags` and `persistence_lags` arguments for attempts studentized at
    their own overlap, from each one's holding horizon h in sessions: lag h - 1, persistence 0, and
    h = 1 on the plain path. `stored[k]`, when not None, is attempt k's recorded (overlap,
    persistence) lags and wins. The one mapping the battery, the diagnostic and select_books use."""
    h = np.asarray(horizons, dtype=int)
    stored = [None] * len(h) if stored is None else stored
    pairs = list(zip(h, stored, strict=True))
    return {
        "persistent": np.array([s is not None or n > 1 for n, s in pairs]),
        "overlap_lags": np.array([s[0] if s is not None else n - 1 for n, s in pairs]),
        "persistence_lags": np.array([s[1] if s is not None else 0 for _, s in pairs]),
    }


def bootstrap_t(
    x: np.ndarray,
    *,
    persistent: np.ndarray,
    overlap_lags: np.ndarray,
    persistence_lags: np.ndarray,
    block_mean: float,
    reps: int,
    seed: int,
    reject_degenerate: bool = False,
) -> tuple[np.ndarray, np.ndarray, float]:
    """(observed t [K], draw t* [reps, K], block mean used) of `stepm_persistent`'s bootstrap;
    arguments are validated by the caller. An observed column whose long-run variance is not positive
    (the flat kernel allows it) raises; with `reject_degenerate` its t is +inf and its draws stay
    centred on its mean. An adjusted p need not be small then (degenerate draws are +inf too), so
    the caller counts such a simulation as a rejection from the +inf t."""
    mask = np.asarray(persistent, dtype=bool)
    q = np.asarray(overlap_lags, dtype=int)
    p = np.asarray(persistence_lags, dtype=int)

    def test(column: np.ndarray, k: int):
        finite = column[np.isfinite(column)]
        if not mask[k]:
            return hac_mean_test(finite)
        return persistent_total_test(float(finite.sum()), finite, len(finite), int(q[k]), int(p[k]))

    k_n = x.shape[1]
    mean, t_obs = np.empty(k_n), np.empty(k_n)
    for k in range(k_n):
        try:
            h = test(x[:, k], k)
        except ValueError:
            finite = x[np.isfinite(x[:, k]), k]
            if not reject_degenerate or finite.size < 2:
                raise
            mean[k], t_obs[k] = finite.mean(), np.inf
            continue
        mean[k], t_obs[k] = h.mean, h.mean / h.se
    block = effective_block_mean(block_mean, mask, q, p)
    idx = stationary_bootstrap_indices(x.shape[0], block, reps, np.random.default_rng(seed))
    t_star = np.empty((reps, k_n))
    for b in range(reps):
        for k in range(k_n):
            column = x[idx[b], k]
            if np.isfinite(column).sum() < 2:
                t_star[b, k] = np.inf
                continue
            try:
                h = test(column, k)
            except ValueError:
                t_star[b, k] = np.inf
                continue
            t_star[b, k] = (h.mean - mean[k]) / h.se
    return t_obs, t_star, block


def stepm_persistent(
    series: np.ndarray,
    *,
    persistent: np.ndarray,
    overlap_lags: np.ndarray,
    persistence_lags: np.ndarray,
    block_mean: float,
    max_horizon_sessions: int,
    reps: int,
    fwer: float,
    seed: int,
    bias_correct: bool = False,
    reject_degenerate: bool = False,
) -> StepMResult:
    """StepM over `series` [S sessions, K attempts] on one calendar, NaN where an attempt has no
    session. Column k is attempt k's influence series when `persistent[k]` (tested at its overlap and
    persistence lags), else its D_s (the plain HAC t). Lags of a plain attempt must be 0."""
    x = np.asarray(series, dtype=np.float64)
    if x.ndim != 2 or x.shape[1] == 0:
        raise ValueError(
            f"series must be [sessions, attempts] with at least one attempt: {x.shape}"
        )
    k_n = x.shape[1]
    mask = np.asarray(persistent, dtype=bool)
    q = np.asarray(overlap_lags, dtype=int)
    p = np.asarray(persistence_lags, dtype=int)
    if mask.shape != (k_n,) or q.shape != (k_n,) or p.shape != (k_n,):
        raise ValueError("one persistent flag and one overlap and persistence lag per attempt")
    if (q < 0).any() or (p < 0).any() or ((q != 0) | (p != 0))[~mask].any():
        raise ValueError("lags are non-negative, and 0 for an attempt that is not persistent")
    if not block_mean > max_horizon_sessions:
        raise ValueError(
            f"block_mean {block_mean} must exceed the longest holding horizon "
            f"{max_horizon_sessions} sessions (design 7.3.2)"
        )
    if not 0 < fwer < 1 or reps < 1:
        raise ValueError(f"need 0 < fwer < 1 and reps >= 1, got {fwer}, {reps}")

    t_obs, t_star, block = bootstrap_t(
        x,
        persistent=mask,
        overlap_lags=q,
        persistence_lags=p,
        block_mean=block_mean,
        reps=reps,
        seed=seed,
        reject_degenerate=reject_degenerate,
    )
    if bias_correct:
        t_star = t_star / bias_scale(np.isfinite(x).sum(axis=0), block)
    adjusted = _step_down_p(t_obs, t_star)
    return StepMResult(
        t=t_obs,
        adjusted_p=adjusted,
        selected=adjusted <= fwer,
        fwer=fwer,
        reps=reps,
        block_mean=block,
    )

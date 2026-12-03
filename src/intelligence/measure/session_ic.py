"""Per-session cross-sectional rank IC: the attempt series of an IC sweep cell (E21 rule 2).

A cell's series is its pooled per-session IC over the vintage: for every session, the Spearman
rank correlation across names of one feature with the target, on the names where both are finite
(the E21 "finite values only"). Pure arrays in and out; no database, no clock. The pooled
`ic.pooled_rank_ic` (strided, bootstrapped) stays the `feature_ic_scores` summary and is not
changed by this module.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import rankdata


def _rank_correlation(rank_x: np.ndarray, rank_y: np.ndarray) -> np.ndarray:
    """Pearson correlation of rank columns `rank_x` [k, F] with `rank_y` [k]; NaN where either
    side has no spread (a constant column has no rank correlation)."""
    x = rank_x - rank_x.mean(axis=0)
    y = rank_y - rank_y.mean()
    denominator = np.sqrt((x * x).sum(axis=0) * (y * y).sum())
    with np.errstate(invalid="ignore", divide="ignore"):
        corr = (x * y[:, None]).sum(axis=0) / denominator
    return np.where(denominator > 0, corr, np.nan)


def session_rank_ic(
    features: np.ndarray,
    target: np.ndarray,
    exists: np.ndarray,
    *,
    min_names: int,
) -> np.ndarray:
    """Spearman IC per (session, feature): `features` [n, m, F], `target` [n, m], `exists`
    [n, m] bool (the slot is an observation: traded and carrying a feature row). Returns
    [n, F], NaN where fewer than `min_names` names are finite for the pair or a side is constant.
    Ties get average ranks. A feature finite on every name of the session shares one ranking of
    the target; a feature with holes is ranked on its own finite names."""
    if features.ndim != 3 or target.shape != features.shape[:2] or exists.shape != target.shape:
        raise ValueError(
            f"features {features.shape}, target {target.shape} and exists {exists.shape} "
            "must be [n, m, F], [n, m] and [n, m]"
        )
    if min_names < 3:
        raise ValueError(f"min_names must be >= 3, got {min_names}")
    n, _m, n_features = features.shape
    ic = np.full((n, n_features), np.nan)
    for i in range(n):
        names = exists[i] & np.isfinite(target[i])
        if int(names.sum()) < min_names:
            continue
        x = features[i][names]  # [k, F]
        y = target[i][names]
        finite = np.isfinite(x)
        whole = finite.all(axis=0)
        if whole.any():
            ic[i, whole] = _rank_correlation(rankdata(x[:, whole], axis=0), rankdata(y))
        holey = np.flatnonzero(~whole & (finite.sum(axis=0) >= min_names))
        if holey.size:
            # Features with the same finite names share one ranking of the target.
            patterns, group = np.unique(finite[:, holey], axis=1, return_inverse=True)
            for g in range(patterns.shape[1]):
                cols = holey[np.ravel(group) == g]
                keep = patterns[:, g]
                ic[i, cols] = _rank_correlation(
                    rankdata(x[keep][:, cols], axis=0), rankdata(y[keep])
                )
    return ic


def session_mean_ic(
    bar_ic: np.ndarray,
    *,
    bars_per_session: int,
    bars_in_session: np.ndarray,
    min_fraction: float,
) -> np.ndarray:
    """The intraday cell series: the mean of a session's per-bar ICs, one value per session.

    `bar_ic` [S * bars_per_session, F] is `session_rank_ic` over whole sessions (the grid rows of
    a session are consecutive); `bars_in_session` [S] is the number of the session's bars on which
    some name traded (a half day has fewer than `bars_per_session`). A session's value is the mean
    of its finite per-bar ICs, and NaN unless at least ceil(`min_fraction` * its bars) of them are
    finite: a thin session is missing, never filled. Bars inside a session are serially
    dependent, so the session mean is the unit of inference downstream; no value here is a
    per-bar observation.

    The sum adds bars left to right (`cumsum`, strictly sequential for any width), so a value does
    not depend on the feature block width or on how sessions were chunked."""
    if bars_per_session < 1 or not 0.0 < min_fraction <= 1.0:
        raise ValueError(f"bars_per_session {bars_per_session}, min_fraction {min_fraction}")
    rows, width = bar_ic.shape
    if rows % bars_per_session:
        raise ValueError(f"{rows} rows are not whole {bars_per_session}-bar sessions")
    sessions = rows // bars_per_session
    if bars_in_session.shape != (sessions,):
        raise ValueError(f"bars_in_session {bars_in_session.shape} for {sessions} sessions")
    cube = bar_ic.reshape(sessions, bars_per_session, width)
    finite = np.isfinite(cube)
    count = finite.sum(axis=1)
    total = np.cumsum(np.where(finite, cube, 0.0), axis=1)[:, -1, :]
    # ceil with a tolerance for the float product (0.2 * 15 is 3.0000000000000004)
    need = np.maximum(np.ceil(min_fraction * bars_in_session - 1e-9), 1.0)[:, None]
    with np.errstate(invalid="ignore", divide="ignore"):
        mean = total / count
    return np.where(count >= need, mean, np.nan)

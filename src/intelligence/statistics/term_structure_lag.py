"""The lag IC term structure (glossary "IC term structure", design D2, phase 184 B4).

Per lag k = 1 .. K, IC_k is the mean over rows t of the cross-sectional Pearson correlation of
the per-row ranks of alpha[t] (average ranks over its own finite cells) with the per-row ranks
of target[t + k - 1] (average ranks over its own finite cells), taken over the names finite in
both. A row with fewer than `coverage_floor` such names contributes nothing. The target is the
one-row residual return, so lag 1 pairs alpha[t] with the return its row trades and lag k with
the return k - 1 rows later. In-session mode drops every pair whose two rows lie in different
sessions. Ranks are computed once per row per array, which is what makes K lags times S shifts
cheap; re-ranking over each pair mask would be a different, unvalidated statistic.

The joint band is the BAND_LEVEL quantile over the run's own shifts s (whole sessions, from
research.evaluate.session_shifts; the caller passes them in) of max_k |IC_k| with alpha
circularly shifted by s. The curve is read whole against that one band, so looking across K
lags costs no extra multiplicity.

This is a different object from `measure.term_structure`, which computes the proposer's IC at
cumulative horizons (returns summed over 1 .. h rows), not the IC at each lag of a one-row
return. It is a record: nothing in selection or promotion reads it.
"""

from __future__ import annotations

import dataclasses
import math
import threading
from collections.abc import Sequence

import numpy as np
from threadpoolctl import threadpool_limits

from src.intelligence.statistics.ic_math import rank_float64
from src.intelligence.statistics.panel_null import shift_panel

# Definitions, not tunables (APR-exempt, RESEARCH A2): the daily curve's reach in sessions and
# the joint band's level.
K_DAILY = 60
BAND_LEVEL = 0.95
# The pair-correlation path holds an n x n matrix per masked product. Eight live float64 matrices
# peak at 8 * 8 * n^2 bytes: n = 5,500 sessions is about 1.9 GB, the cap n = 8,192 about 4.3 GB. A
# longer panel (intraday rows) takes the per-shift path, which is exact and slow; the runner records
# nothing past the cap. Besides the matrices, about 5 n x m arrays are live (about 0.7 GB at 5,500 x 3,000). A definition of
# the kernel's memory, not a tunable (APR-exempt).
MAX_PAIR_ROWS = 8192
# threadpool_limits restores the process-wide BLAS thread count it saw on entry, so two threads
# pinning at once would interleave; the pair product therefore runs one thread at a time.
_BLAS_LOCK = threading.Lock()


@dataclasses.dataclass(frozen=True)
class LagTermStructure:
    lags: np.ndarray  # [K] 1 .. k_max
    ic: np.ndarray  # [K] IC_k, NaN where no row qualifies
    band: float  # BAND_LEVEL quantile over shifts of max_k |IC_k|; NaN without shifts
    band_level: float
    n_shifts: int  # shifts whose curve had a finite IC (the band's sample size)
    k_max: int

    def as_record(self) -> dict:
        def num(value: float) -> float | None:
            value = float(value)
            return value if math.isfinite(value) else None

        return {
            "lags": [int(k) for k in self.lags],
            "ic": [num(v) for v in self.ic],
            "band": num(self.band),
            "band_level": float(self.band_level),
            "n_shifts": int(self.n_shifts),
            "k_max": int(self.k_max),
        }


def _row_ranks(x: np.ndarray) -> np.ndarray:
    """[n, m] average ranks per row over the row's finite cells, NaN elsewhere."""
    x = np.where(np.isfinite(x), x, np.nan)
    return rank_float64(x, axis=1, nan_policy="omit")


def _check(
    alpha: np.ndarray, target: np.ndarray, coverage_floor: int, session_rows: int | None
) -> None:
    if alpha.ndim != 2 or alpha.shape != target.shape:
        raise ValueError(f"alpha {alpha.shape} and target {target.shape} must be equal 2-D")
    if coverage_floor < 2:
        raise ValueError(f"coverage_floor must be >= 2, got {coverage_floor}")
    if session_rows is not None and (session_rows < 1 or alpha.shape[0] % session_rows):
        raise ValueError(
            f"{alpha.shape[0]} rows is not a whole number of {session_rows}-row sessions"
        )


def _curve_from_ranks(
    ra: np.ndarray,
    rt: np.ndarray,
    lags: Sequence[int],
    coverage_floor: int,
    session_rows: int | None,
    in_session: bool,
) -> np.ndarray:
    n = ra.shape[0]
    out = np.full(len(lags), np.nan)
    session = np.arange(n) // session_rows if in_session else None
    for i, k in enumerate(lags):
        if k < 1:
            raise ValueError(f"lags start at 1, got {k}")
        span = k - 1
        if span >= n:
            continue
        a = ra[: n - span]
        b = rt[span:]
        both = np.isfinite(a) & np.isfinite(b)
        if in_session:
            both &= (session[: n - span] == session[span:])[:, None]
        cnt = both.sum(axis=1)
        keep = cnt >= coverage_floor
        if not keep.any():
            continue
        a, b, both, cnt = a[keep], b[keep], both[keep], cnt[keep]
        a0 = np.where(both, a, 0.0)
        b0 = np.where(both, b, 0.0)
        a_dm = np.where(both, a0 - (a0.sum(axis=1) / cnt)[:, None], 0.0)
        b_dm = np.where(both, b0 - (b0.sum(axis=1) / cnt)[:, None], 0.0)
        cov = (a_dm * b_dm).sum(axis=1)
        den = np.sqrt((a_dm * a_dm).sum(axis=1) * (b_dm * b_dm).sum(axis=1))
        with np.errstate(invalid="ignore", divide="ignore"):
            r = np.where(den > 0, cov / den, np.nan)
        if np.isfinite(r).any():
            out[i] = float(np.nanmean(r))
    return out


def _pair_corr(ra: np.ndarray, rt: np.ndarray, coverage_floor: int) -> np.ndarray:
    """[n, n] C[i, j]: the Pearson correlation of alpha-rank row i with target-rank row j over the
    names finite in both, NaN below coverage_floor common names or without variance. Six masked
    GEMMs (counts and the five sums); BLAS runs at one thread so the bytes do not depend on the
    thread count. The ranks are half-integers, so every sum is exact in float64."""
    fa, ft = np.isfinite(ra), np.isfinite(rt)
    a, b = np.where(fa, ra, 0.0), np.where(ft, rt, 0.0)
    fa, ft = fa.astype(np.float64), ft.astype(np.float64)
    with _BLAS_LOCK, threadpool_limits(limits=1, user_api="blas"):
        cnt = fa @ ft.T
        sa = a @ ft.T
        sb = fa @ b.T
        saa = (a * a) @ ft.T
        sbb = fa @ (b * b).T
        sab = a @ b.T
    with np.errstate(invalid="ignore", divide="ignore"):
        sab -= sa * sb / cnt
        saa -= sa * sa / cnt
        sbb -= sb * sb / cnt
        saa *= sbb
        np.sqrt(saa, out=saa)
        sab /= saa
    sab[~((saa > 0) & (cnt >= coverage_floor))] = np.nan
    return sab


def _curves_from_pairs(
    corr: np.ndarray,
    shifts: Sequence[int],
    lags: Sequence[int],
    session_rows: int | None,
    in_session: bool,
) -> np.ndarray:
    """[len(shifts), len(lags)] IC curves from one pair matrix: the curve at shift s, lag k is the
    mean over rows t of C[(t - s) mod n, t + k - 1] (alpha circularly shifted by s, the same pairs
    `_curve_from_ranks` forms), restricted to t in one session with t + k - 1 when in_session."""
    n = corr.shape[0]
    session = np.arange(n) // session_rows if in_session else None
    out = np.full((len(shifts), len(lags)), np.nan)
    for si, s in enumerate(shifts):
        for li, k in enumerate(lags):
            if k < 1:
                raise ValueError(f"lags start at 1, got {k}")
            span = k - 1
            if span >= n:
                continue
            t = np.arange(n - span)
            v = corr[(t - int(s)) % n, t + span]
            if session is not None:
                v = v[session[: n - span] == session[span:]]
            v = v[np.isfinite(v)]
            if v.size:
                out[si, li] = float(v.mean())
    return out


def lag_ic_curve(
    alpha: np.ndarray,
    target: np.ndarray,
    lags: Sequence[int],
    *,
    coverage_floor: int,
    session_rows: int | None = None,
    in_session: bool = False,
) -> np.ndarray:
    """[len(lags)] IC_k for each lag k (definition in the module docstring)."""
    _check(alpha, target, coverage_floor, session_rows)
    if in_session and session_rows is None:
        raise ValueError("in_session needs session_rows")
    return _curve_from_ranks(
        _row_ranks(alpha), _row_ranks(target), lags, coverage_floor, session_rows, in_session
    )


def lag_term_structure(
    alpha: np.ndarray,
    target: np.ndarray,
    *,
    shifts: np.ndarray,
    coverage_floor: int,
    session_rows: int = 1,
    in_session: bool = False,
    k_max: int | None = None,
) -> LagTermStructure:
    """The curve at lags 1 .. k_max with its joint band over `shifts` (rows, whole sessions).
    k_max defaults to K_DAILY on a daily clock and to session_rows - 1 in session; an intraday
    clock requires in_session."""
    _check(alpha, target, coverage_floor, session_rows)
    if session_rows > 1 and not in_session:
        raise ValueError("an intraday clock (session_rows > 1) requires in_session=True")
    if k_max is None:
        k_max = K_DAILY if session_rows == 1 else session_rows - 1
    if k_max < 1:
        raise ValueError(f"k_max must be >= 1, got {k_max}")
    lags = np.arange(1, k_max + 1)
    ra = _row_ranks(alpha)
    rt = _row_ranks(target)
    shifts = np.asarray(shifts, dtype=np.int64)
    for s in shifts:
        if s % session_rows:
            raise ValueError(f"shift {int(s)} is not a whole number of {session_rows}-row sessions")
    if alpha.shape[0] <= MAX_PAIR_ROWS:
        curves = _curves_from_pairs(
            _pair_corr(ra, rt, coverage_floor),
            [0, *(int(s) for s in shifts)],
            lags,
            session_rows,
            in_session,
        )
        ic, shift_curves = curves[0], curves[1:]
    else:  # per-shift path: exact, slow, no n x n matrix
        ic = _curve_from_ranks(ra, rt, lags, coverage_floor, session_rows, in_session)
        shift_curves = [
            _curve_from_ranks(
                shift_panel(ra, int(s)), rt, lags, coverage_floor, session_rows, in_session
            )
            for s in shifts
        ]
    maxima = [float(np.nanmax(np.abs(curve))) for curve in shift_curves if np.isfinite(curve).any()]
    band = float(np.quantile(maxima, BAND_LEVEL)) if maxima else float("nan")
    return LagTermStructure(
        lags=lags, ic=ic, band=band, band_level=BAND_LEVEL, n_shifts=len(maxima), k_max=k_max
    )

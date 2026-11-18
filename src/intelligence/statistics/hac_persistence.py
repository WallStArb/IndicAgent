"""Persistence-widened HAC tests (todo 586; docs/plans/2026-11-17-persistence-robust-e17-statistic-design.md).

Opt-in companions of `hac.hac_mean_test` and `hac.hac_total_test`, kept in their own module so the
certified definitions in `hac.py` stay byte-identical. The Bartlett bandwidth is
newey_west_lag(n) + P, with P the integrated autocorrelation time of the tested weights; P = 0 is
the original statistic exactly (the unit tests pin that equality).
"""

from __future__ import annotations

import math

import numpy as np
from scipy.stats import t as student_t

from src.intelligence.statistics.hac import HacTestResult, newey_west_lag

# The longest persistence lag estimated is S / 10 (at least ten independent blocks); part of the
# statistic's definition, APR-exempt (design note 2026-11-17).
PERSISTENCE_BLOCKS = 10


def weight_persistence_lags(weights: np.ndarray) -> int:
    """P, the integrated autocorrelation time in sessions of a [sessions, names] weight array.

    Columns are demeaned and pooled; rho_k is the pooled autocorrelation for k = 1..K, K =
    floor(S / PERSISTENCE_BLOCKS); P = ceil(sum of rho_k up to the first k with rho_k <= 0).
    0 for white weights.
    """
    d = np.nan_to_num(np.asarray(weights, dtype=np.float64))
    s_n = d.shape[0]
    max_lag = s_n // PERSISTENCE_BLOCKS
    if max_lag < 1:
        return 0
    d = d - d.mean(axis=0)
    denom = float((d * d).sum())
    if not denom > 0:
        return 0
    size = 1 << (2 * s_n - 1).bit_length()
    spec = np.fft.rfft(d, n=size, axis=0)
    acov = np.fft.irfft((spec * spec.conj()).sum(axis=1), n=size)[1 : max_lag + 1]
    rho = acov / denom
    stop = np.flatnonzero(rho <= 0)
    tau = float(rho[: stop[0]].sum()) if stop.size else float(rho.sum())
    return int(math.ceil(tau)) if tau > 0 else 0


def persistent_mean_test(values: np.ndarray, persistence_lags: int) -> HacTestResult:
    """`hac.hac_mean_test` with the Bartlett lag newey_west_lag(n) + persistence_lags."""
    x = np.asarray(values, dtype=np.float64)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2:
        raise ValueError(f"HAC test needs at least 2 finite values, got {n}")
    mean = float(x.mean())
    d = x - mean
    lag = newey_west_lag(n) + persistence_lags
    variance = float(d @ d) / n
    for k in range(1, lag + 1):
        variance += 2.0 * (1.0 - k / (lag + 1)) * float(d[k:] @ d[:-k]) / n
    if not variance > 0:
        raise ValueError("HAC test undefined: non-positive long-run variance")
    se = math.sqrt(variance / n)
    t = mean / se
    return HacTestResult(mean, se, t, float(student_t.sf(t, n - 1)), lag, n)


def persistent_total_test(
    total: float,
    influence: np.ndarray,
    tested: int,
    overlap_lags: int,
    persistence_lags: int,
) -> HacTestResult:
    """`hac.hac_total_test` with the taper bandwidth newey_west_lag(n) + persistence_lags."""
    x = np.asarray(influence, dtype=np.float64)
    x = x[np.isfinite(x)]
    n = len(x)
    if n < 2 or tested < 2:
        raise ValueError(f"HAC test needs at least 2 finite values, got {n} and {tested}")
    d = x - x.mean()
    lag = newey_west_lag(n) + persistence_lags
    variance = float(d @ d) / n
    for k in range(1, overlap_lags + lag + 1):
        weight = 1.0 if k <= overlap_lags else 1.0 - (k - overlap_lags) / (lag + 1)
        variance += 2.0 * weight * float(d[k:] @ d[:-k]) / n
    if not variance > 0:
        raise ValueError("HAC test undefined: non-positive long-run variance")
    se_total = math.sqrt(n * variance)
    t = total / se_total
    return HacTestResult(
        total / tested,
        se_total / tested,
        t,
        float(student_t.sf(t, tested - 1)),
        overlap_lags + lag,
        tested,
    )

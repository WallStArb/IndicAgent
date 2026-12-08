"""Segment disclosure (todo 747; design docs/plans/2026-12-06-segment-disclosure-design.md).

A segment is disclosure, never a test or a gate: the pooled statistic stays the test statistic,
and a segment's series is the pooled series' terms summed over the names that carry its label.

This module holds the labels (Task 1) and the per-name terms of the tested series (Task 2). Each axis is a per-name variable at row d that reads
bars through row d only, split per row into terciles of the cross-section:

- liquidity: trailing median of close times volume (the stage 2 universe's own statistic);
- idiosyncratic volatility: trailing sample standard deviation of the S1 residual bar return.

A trailing statistic is masked (NaN) until its window holds `window` finite values, so a short
history, or a window that holds a missing bar, is `unclassified` rather than a label computed from
fewer bars. `window` counts panel rows: sessions on a daily panel. Pure functions over arrays.
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from src.intelligence.research.timing import MIN_HISTORY_SESSIONS, timing_influence, timing_series

UNCLASSIFIED = -1  # a name with no variable, without a position, or on a row with no split
_COLUMN_CHUNK = 256  # names per block, so the [rows, names, window] view stays small


def _trailing(
    values: np.ndarray, window: int, reduce: Callable[[np.ndarray], np.ndarray]
) -> np.ndarray:
    """[n, m] reduce over rows d-window+1 .. d of each column, NaN where that window is short or
    holds a non-finite value."""
    if window < 1:
        raise ValueError(f"window must be positive, got {window}")
    n, m = values.shape
    out = np.full((n, m), np.nan)
    if n < window:
        return out
    for start in range(0, m, _COLUMN_CHUNK):
        block = values[:, start : start + _COLUMN_CHUNK]
        view = sliding_window_view(block, window, axis=0)  # [n - window + 1, cols, window]
        full = np.isfinite(view).all(axis=-1)
        with np.errstate(invalid="ignore"):
            reduced = reduce(np.where(full[..., None], view, 0.0))
        out[window - 1 :, start : start + _COLUMN_CHUNK] = np.where(full, reduced, np.nan)
    return out


def liquidity_variable(close: np.ndarray, volume: np.ndarray, *, window: int) -> np.ndarray:
    """[n, m] trailing median of close * volume over the `window` rows ending at d."""
    return _trailing(close * volume, window, lambda view: np.median(view, axis=-1))


def idio_vol_variable(residual_bar: np.ndarray, *, window: int) -> np.ndarray:
    """[n, m] trailing sample standard deviation (ddof 1) of the residual bar return over the
    `window` rows ending at d."""
    if window < 2:
        raise ValueError(f"window must be at least 2 for a sample sd, got {window}")
    return _trailing(residual_bar, window, lambda view: np.std(view, axis=-1, ddof=1))


def tercile_labels(variable: np.ndarray, has_position: np.ndarray, *, min_names: int) -> np.ndarray:
    """[n, m] int8: 0, 1, 2 for the low, middle and high tercile of each row's cross-section,
    UNCLASSIFIED elsewhere.

    Eligible on row d: the name has a position there and a finite variable. `has_position` is the
    book's row flag [n] or a per-name flag [n, m]. Ties are ordered by the panel's symbol order (a
    stable sort), so the split is deterministic. Eligible name k of e in that order goes to
    tercile floor(3 k / e). A row with fewer than `min_names` eligible names has no split."""
    n, m = variable.shape
    if has_position.shape == (n,):
        has_position = np.broadcast_to(has_position[:, None], (n, m))
    elif has_position.shape != (n, m):
        raise ValueError(f"has_position must be [{n}] or [{n}, {m}], got {has_position.shape}")
    eligible = has_position & np.isfinite(variable)
    labels = np.full((n, m), UNCLASSIFIED, dtype=np.int8)
    for d in np.flatnonzero(eligible.sum(axis=1) >= max(min_names, 1)):
        names = np.flatnonzero(eligible[d])
        order = names[np.argsort(variable[d, names], kind="stable")]
        labels[d, order] = (3 * np.arange(order.size)) // order.size
    return labels


def timing_terms(
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    *,
    bars_per_session: int,
    warmup_sessions: int,
    memory_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
) -> np.ndarray:
    """[n_sessions, m] name j's part of the E17 tested series D_s, NaN rows on untested sessions.

    Column j is `timing_series` itself, called on name j's columns alone. That is exact, not a
    re-derivation: a cell's term w * (fwd - fbar_L) on a live cell reads only its own name's
    weights and returns (fbar_L, the history count and `live` are per name), and the tested
    sessions depend on `trade` alone. So the `live` rule and fbar_L have one source, the certified
    function, and timing.py stays untouched (it is in every battery pass's code key). A row sums
    over names to `timing_series` up to rounding."""
    return np.column_stack(
        [
            timing_series(
                weights[:, j : j + 1],
                fwd[:, j : j + 1],
                has_position,
                trade,
                bars_per_session=bars_per_session,
                warmup_sessions=warmup_sessions,
                memory_sessions=memory_sessions,
                min_history_sessions=min_history_sessions,
            )
            for j in range(weights.shape[1])
        ]
    ).reshape(-1, weights.shape[1])


def influence_terms(
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    *,
    warmup_sessions: int,
    memory_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
) -> np.ndarray:
    """[scored sessions, m] name j's part of each psi_t of `timing_influence` (a daily series),
    by the same per-name call: rbar_j, count, `live` and the later-session share c_tj are all per
    name. A row sums over names to the influence series up to rounding."""
    if trade.shape != (weights.shape[0],):
        raise ValueError(
            f"trade must be [{weights.shape[0]}] (one row per session), got {trade.shape}"
        )
    return np.column_stack(
        [
            timing_influence(
                weights[:, j : j + 1],
                fwd[:, j : j + 1],
                has_position,
                trade,
                warmup_sessions=warmup_sessions,
                memory_sessions=memory_sessions,
                min_history_sessions=min_history_sessions,
            )[0]
            for j in range(weights.shape[1])
        ]
    ).reshape(-1, weights.shape[1])

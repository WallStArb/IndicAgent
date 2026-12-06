"""The persistence-robust E17 book test (todo 586; design 2026-11-17, not adopted).

`persistent_timing_test` scores the same tested series as `timing.timing_test` and replaces only the
standard error: the bandwidth is widened by the tested weights' persistence P, and a daily series
(bars_per_session 1) takes its standard error from the influence series for a book as well as for a
member. Lives beside `timing.py`, which stays untouched so its certified definitions do not move.
`persistent_book_timing` is `book.book_timing` with this test as its last step.
"""

from __future__ import annotations

import dataclasses
import math

import numpy as np

from src.intelligence.research.book import BookResult
from src.intelligence.research.combiner import Combiner
from src.intelligence.research.construction import ConstructionRule
from src.intelligence.research.evaluate import SESSIONS_PER_YEAR
from src.intelligence.research.horizon import HorizonRule
from src.intelligence.research.timing import (
    MIN_HISTORY_SESSIONS,
    TimingResult,
    timing_influence,
    timing_series,
)
from src.intelligence.statistics.hac_persistence import (
    persistent_mean_test,
    persistent_total_test,
    weight_persistence_lags,
)


@dataclasses.dataclass(frozen=True)
class PersistentTimingResult(TimingResult):
    """`TimingResult` plus the persistence lag P of the tested weights that widened the bandwidth:
    StepM re-tests the stored series at the same lags (`statistics/stepm_persistent.py`)."""

    persistence_lags: int = 0
    # [n_sessions] influence series, NaN where not scored: the series the daily statistic used, which
    # the ledger stores for StepM (todo 669); None on an intraday series (mean test on D_s)
    influence: np.ndarray | None = dataclasses.field(default=None, compare=False, repr=False)


def persistent_timing_test(
    weights: np.ndarray,
    fwd: np.ndarray,
    has_position: np.ndarray,
    trade: np.ndarray,
    *,
    bars_per_session: int,
    warmup_sessions: int,
    memory_sessions: int,
    min_history_sessions: int = MIN_HISTORY_SESSIONS,
    overlap_sessions: int | None = None,
) -> PersistentTimingResult:
    """E17 test with the persistence-widened standard error. `overlap_sessions` is the daily
    target overlap (horizon - 1), used on a daily series only."""
    kw = dict(
        warmup_sessions=warmup_sessions,
        memory_sessions=memory_sessions,
        min_history_sessions=min_history_sessions,
    )
    series = timing_series(
        weights, fwd, has_position, trade, bars_per_session=bars_per_session, **kw
    )
    per_session = np.where(has_position[:, None], weights, 0.0).reshape(
        len(series), bars_per_session, -1
    )
    persistence = weight_persistence_lags(per_session.mean(axis=1)[np.isfinite(series)])
    full_influence = None
    if bars_per_session == 1:
        influence, total, tested = timing_influence(weights, fwd, has_position, trade, **kw)
        hac = persistent_total_test(total, influence, tested, overlap_sessions or 0, persistence)
        full_influence = np.full(len(series), np.nan)
        full_influence[trade] = influence
    else:
        if overlap_sessions is not None:
            raise ValueError("overlap_sessions is the daily statistic: bars_per_session must be 1")
        hac = persistent_mean_test(series, persistence)
    x = series[np.isfinite(series)]
    sd = float(np.std(x, ddof=1))
    sharpe = float(np.mean(x)) / sd * math.sqrt(SESSIONS_PER_YEAR) if sd > 0 else float("nan")
    return PersistentTimingResult(
        hac=hac,
        annualized_sharpe=sharpe,
        warmup_sessions=warmup_sessions,
        memory_sessions=memory_sessions,
        min_history_sessions=min_history_sessions,
        series=series,
        persistence_lags=persistence,
        influence=full_influence,
    )


def persistent_book_timing(
    stack: np.ndarray,
    fwd: np.ndarray,
    vol: np.ndarray,
    trade: np.ndarray,
    *,
    combiner: Combiner,
    rule: ConstructionRule,
    bars_per_session: int,
    warmup_sessions: int,
    memory_sessions: int,
    overlap_sessions: int | None = None,
    horizon_rule: HorizonRule = HorizonRule(),
    tradable: np.ndarray | None = None,
    row_session_dates: np.ndarray | None = None,
) -> BookResult:
    """`book.book_timing` ending in `persistent_timing_test` (same combine, construction and
    horizon rule). `row_session_dates` is handed to the combiner (the anchored-refit combiners
    read it; todo 442)."""
    combined = combiner.combine(stack, fwd, row_session_dates=row_session_dates)
    weights, has_position = rule.weights(combined, vol=vol, fwd=fwd, plan=None)
    weights, has_position = horizon_rule.apply(weights, has_position, tradable)
    timing = persistent_timing_test(
        weights,
        fwd,
        has_position,
        trade,
        bars_per_session=bars_per_session,
        warmup_sessions=warmup_sessions,
        memory_sessions=memory_sessions,
        overlap_sessions=overlap_sessions,
    )
    return BookResult(timing, combined, weights, has_position)

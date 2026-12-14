"""Short interest members (logs/lead/prereg-draft-short-interest.md, family 1; draft, unfiled).

Two Level 3 kernels over the point-in-time `short_interest` versions (todo 736): S1 days to
cover and S2 its relative change since the previous settlement date's figure. Pure functions
over arrays; the caller reads the versions (never `short_interest_current`, which hides
revisions) and supplies each session's decision time, the open of session d+1 in UTC, so a figure
is read only when its `available_at` is at or before that time. Nothing here reads a return.

No fill: a name with no figure known at d is NaN; a figure whose settlement date is more than
`max_age_days` before the session is NaN (pinned in the prereg, never swept); the change is NaN
unless the previous settlement date is itself within `max_age_days` of the current one and its
figure is positive. A revision replaces the earlier version of the same settlement date only from
its own `available_at` onward.
"""

from __future__ import annotations

import numpy as np

from src.intelligence.research.families.common import centred_rank

_DAY = np.timedelta64(1, "D")


def short_interest_asof(
    decision_at: np.ndarray,
    settlement: np.ndarray,
    available_at: np.ndarray,
    value: np.ndarray,
    *,
    max_age_days: int,
) -> tuple[np.ndarray, np.ndarray]:
    """One name. `decision_at` datetime64[s] [S] ascending; `settlement` datetime64[D],
    `available_at` datetime64[s] and `value` float, all [V] (versions in any order).
    Returns (level, change), each [S]: the figure of the latest settlement date known at each
    decision time, and its relative change from the previous settlement date's figure."""
    if max_age_days < 1:
        raise ValueError(f"max_age_days must be positive, got {max_age_days}")
    n = len(decision_at)
    level = np.full(n, np.nan)
    change = np.full(n, np.nan)
    if len(value) == 0 or n == 0:
        return level, change
    order = np.argsort(available_at, kind="stable")
    known: dict[np.datetime64, float] = {}
    j = 0
    for i in range(n):
        while j < len(order) and available_at[order[j]] <= decision_at[i]:
            known[settlement[order[j]]] = float(value[order[j]])
            j += 1
        if not known:
            continue
        current = max(known)
        session = decision_at[i].astype("datetime64[D]")
        if (session - current) / _DAY > max_age_days:
            continue
        v = known[current]
        if not np.isfinite(v):
            continue
        level[i] = v
        earlier = [s for s in known if s < current]
        if not earlier:
            continue
        previous = max(earlier)
        p = known[previous]
        if (current - previous) / _DAY <= max_age_days and np.isfinite(p) and p > 0:
            change[i] = v / p - 1.0
    return level, change


def short_interest_panel(
    decision_at: np.ndarray,
    versions: list[tuple[np.ndarray, np.ndarray, np.ndarray]],
    *,
    max_age_days: int,
) -> tuple[np.ndarray, np.ndarray]:
    """[S, m] level and change for m names; `versions[k]` is (settlement, available_at, value)
    of name k (an empty tuple of empty arrays for a name with none)."""
    level = np.full((len(decision_at), len(versions)), np.nan)
    change = np.full_like(level, np.nan)
    for k, (settlement, available_at, value) in enumerate(versions):
        level[:, k], change[:, k] = short_interest_asof(
            decision_at, settlement, available_at, value, max_age_days=max_age_days
        )
    return level, change


def _signed_rank_member(source: np.ndarray, *, bars_per_session: int, coverage_floor: int):
    """Sign -1 applied inside (higher short interest ranks lower), then the centred rank."""
    if bars_per_session != 1:
        raise ValueError(f"short interest members need the 1d panel, got {bars_per_session}")
    return centred_rank(-np.asarray(source, dtype=float), coverage_floor=coverage_floor)


def days_to_cover_member(
    source: np.ndarray, *, bars_per_session: int, coverage_floor: int
) -> np.ndarray:
    """S1: -days_to_cover, centred-ranked per row. `source` is the level array [S, m] of
    `short_interest_panel`, read through a `panel_source` member (todo 736)."""
    return _signed_rank_member(
        source, bars_per_session=bars_per_session, coverage_floor=coverage_floor
    )


def days_to_cover_change_member(
    source: np.ndarray, *, bars_per_session: int, coverage_floor: int
) -> np.ndarray:
    """S2: -(relative change in days to cover), centred-ranked per row; `source` is the change
    array of `short_interest_panel`."""
    return _signed_rank_member(
        source, bars_per_session=bars_per_session, coverage_floor=coverage_floor
    )

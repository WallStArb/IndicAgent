"""One price scale for bars captured on different nights (plan 188-02, "Splits").

The vendor serves `adjustment=split` before we record the split, so a recorded split does not show
which scale a stored bar is on. The fetch time and the served prices do:

- A fetch from before the close of the split's `effective_date` (the last session on the old
  scale) is on the old scale: the split had not happened. A later fetch that covers one of its
  sessions must agree, else it refuses.
- A later fetch is compared with a proven tail: a fetch made after the first new-scale session
  closed and after we recorded the split, that differs by the factor from a fetch of the first
  kind. A ratio of the factor means the old scale, a ratio of 1 the new one, anything else refuses.
  A tail that is not proven may itself be unadjusted, so it settles nothing.

A refusal is one fetch of one name, never the run. Two splits within one tail of each other can refuse
fetches a cleverer rule would place; that is rare and is counted, not guessed.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from src.intelligence.bars.sessions import nyse_sessions


@dataclass(frozen=True)
class FetchRecord:
    """One name's closes by session as served at `fetched_at`. `reflects` names the splits already
    in the prices, which only the base snapshot of a freeze records."""

    fetched_at: datetime
    closes: Mapping[date, float] = field(repr=False)
    reflects: frozenset[str] = frozenset()


@dataclass(frozen=True)
class RecordedSplitRecord:
    """One `corporate_action` market split. `factor` is old-scale over new-scale price."""

    action_id: str
    effective_date: date
    factor: float
    recorded_at: datetime

    def __post_init__(self) -> None:
        if not (math.isfinite(self.factor) and self.factor > 0):
            raise ValueError(f"split {self.action_id}: unusable factor")


def on_one_scale(
    fetches: Sequence[FetchRecord],
    splits: Sequence[RecordedSplitRecord],
    cutoff: datetime,
    tolerance: float,
) -> list[dict[date, float] | None]:
    """Each fetch's closes on the scale of `cutoff`, or None where the scale cannot be shown.

    All `fetches` are of one name. `splits` are its market splits in force at the cutoff; one not
    recorded or not executed by then is not applied. `tolerance` is the relative error allowed on
    a ratio."""
    if any(fetch.fetched_at > cutoff for fetch in fetches):
        raise ValueError("a fetch is later than the cutoff")
    scaled: list[dict[date, float] | None] = [dict(fetch.closes) for fetch in fetches]
    for split in sorted(splits, key=lambda s: (s.effective_date, s.action_id)):
        old_close, new_open, new_close = _boundary(split.effective_date)
        if split.recorded_at > cutoff or new_open > cutoff:
            continue
        # Splits before this one are already applied, so only this one can separate two fetches.
        before = [c for f, c in zip(fetches, scaled, strict=True) if c and f.fetched_at < old_close]
        # Any later tail counts against a fetch; only a proven one places a fetch.
        tails = [
            closes
            for fetch, closes in zip(fetches, scaled, strict=True)
            if closes and fetch.fetched_at >= max(new_close, split.recorded_at)
        ]
        proven = [
            tail
            for tail in tails
            if any(_on_old_scale(old, tail, split, tolerance) is True for old in before)
        ]
        result = list(scaled)
        for i, (fetch, closes) in enumerate(zip(fetches, scaled, strict=True)):
            if not closes or split.action_id in fetch.reflects:
                continue
            if min(closes) > split.effective_date:
                continue
            if fetch.fetched_at < old_close:
                shared = [t for t in tails if _ratio(closes, t, split.effective_date) is not None]
                old = (
                    True
                    if not shared
                    or any(_on_old_scale(closes, tail, split, tolerance) is True for tail in shared)
                    else None
                )
            else:
                readings = {_on_old_scale(closes, tail, split, tolerance) for tail in proven}
                readings.discard(None)
                old = readings.pop() if len(readings) == 1 else None
            if old is None:
                result[i] = None
            elif old:
                result[i] = {
                    day: price / split.factor if day <= split.effective_date else price
                    for day, price in closes.items()
                }
        scaled = result
    return scaled


def _boundary(effective_date: date) -> tuple[datetime, datetime, datetime]:
    """The close of the last old-scale session, and the open and close of the first new one."""
    year = effective_date.year
    sessions = nyse_sessions(date(year - 1, 12, 1), date(year + 1, 1, 31))
    if effective_date not in sessions:
        raise ValueError(f"split effective date {effective_date} is not a session")
    following = min(day for day in sessions if day > effective_date)
    return sessions[effective_date][1], *sessions[following]


def _ratio(
    closes: Mapping[date, float], other: Mapping[date, float], through: date
) -> float | None:
    """`closes` over `other` on their last shared session up to `through` with two usable prices."""
    for day in sorted(closes.keys() & other.keys(), reverse=True):
        a, b = closes[day], other[day]
        if day <= through and math.isfinite(a) and math.isfinite(b) and a > 0 and b > 0:
            return a / b
    return None


def _on_old_scale(
    closes: Mapping[date, float],
    tail: Mapping[date, float],
    split: RecordedSplitRecord,
    tolerance: float,
) -> bool | None:
    """True on the old scale, False on the tail's, None when the ratio shows neither or both."""
    ratio = _ratio(closes, tail, split.effective_date)
    if ratio is None:
        return None
    old = math.isclose(ratio, split.factor, rel_tol=tolerance)
    new = math.isclose(ratio, 1.0, rel_tol=tolerance)
    return None if old == new else old

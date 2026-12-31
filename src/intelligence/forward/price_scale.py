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

A wrong split record can still place a fetch wrongly, so fetches that end up disagreeing on a shared
session are all refused. What stays open: a fetch that shares no session with any other.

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
    replaces: frozenset[str] = frozenset()  # the ids this record supersedes

    def __post_init__(self) -> None:
        if not (math.isfinite(self.factor) and self.factor > 0):
            raise ValueError(f"split {self.action_id}: unusable factor")


def scale_divisors(
    fetches: Sequence[FetchRecord],
    splits: Sequence[RecordedSplitRecord],
    cutoff: datetime,
    tolerance: float,
) -> list[dict[date, float] | None]:
    """Per fetch, what to divide each session's prices by to reach the scale of `cutoff`, or None
    where the scale cannot be shown.

    All `fetches` are of one name. `splits` are its market splits in force at the cutoff; one not
    recorded or not executed by then is not applied. `tolerance` is the relative error allowed
    between two prices of one session."""
    if any(fetch.fetched_at > cutoff for fetch in fetches):
        raise ValueError("a fetch is later than the cutoff")
    divisors: list[dict[date, float] | None] = [dict.fromkeys(f.closes, 1.0) for f in fetches]
    for split in sorted(splits, key=lambda s: (s.effective_date, s.action_id)):
        boundary = _boundary(split.effective_date)
        if boundary is None:
            return [None] * len(fetches)
        old_close, new_open, new_close = boundary
        if split.recorded_at > cutoff or new_open > cutoff:
            continue
        # Splits before this one are already applied, so only this one can separate two fetches.
        scaled = [_scaled(f, d) for f, d in zip(fetches, divisors, strict=True)]
        before = [c for f, c in zip(fetches, scaled, strict=True) if c and f.fetched_at < old_close]
        # Any later tail counts against a fetch; only a proven one places a fetch.
        proven_from = max(new_close, split.recorded_at)
        tails = [
            c for f, c in zip(fetches, scaled, strict=True) if c and f.fetched_at >= proven_from
        ]
        compared = [
            (tail, _on_old_scale(old, tail, split, tolerance))
            for tail in tails
            for old in before
            if _ratio(old, tail, split.effective_date) is not None
        ]
        proven = [tail for tail, old in compared if old is True]
        disproved = bool(compared) and not proven
        for i, (fetch, closes) in enumerate(zip(fetches, scaled, strict=True)):
            if not closes or min(closes) > split.effective_date:
                continue
            if fetch.reflects & (split.replaces | {split.action_id}):
                continue
            readings = {_on_old_scale(closes, tail, split, tolerance) for tail in proven}
            if fetch.fetched_at < old_close:
                shares_a_tail = any(_ratio(closes, t, split.effective_date) for t in tails)
                old = True in readings if shares_a_tail else not disproved
                placed: bool | None = True if old else None
            else:
                readings.discard(None)
                placed = readings.pop() if len(readings) == 1 else None
            current = divisors[i]
            if placed is None or current is None:
                divisors[i] = None
            elif placed:
                divisors[i] = {
                    day: d * split.factor if day <= split.effective_date else d
                    for day, d in current.items()
                }
    return _agreeing(fetches, divisors, tolerance)


def _agreeing(
    fetches: Sequence[FetchRecord],
    divisors: Sequence[dict[date, float] | None],
    tolerance: float,
) -> list[dict[date, float] | None]:
    """The last check, which trusts no split record: fetches that end with different prices for one
    finished session are all refused, since nothing says which is right. It catches a wrong
    effective date or factor, a vendor that adjusts early and a split nobody recorded, wherever two
    fetches overlap. A large price correction refuses too."""
    by_day: dict[date, list[tuple[int, float]]] = {}
    for i, (fetch, own) in enumerate(zip(fetches, divisors, strict=True)):
        for day, price in (_scaled(fetch, own) or {}).items():
            by_day.setdefault(day, []).append((i, price))
    refused: set[int] = set()
    for day, prices in by_day.items():
        if len(prices) < 2:
            continue
        close = _session_bounds(day)[day][1]
        final = [(i, p) for i, p in prices if fetches[i].fetched_at >= close and _usable(p)]
        values = [p for _, p in final]
        if values and not math.isclose(min(values), max(values), rel_tol=tolerance):
            refused.update(i for i, _ in final)
    return [None if i in refused else own for i, own in enumerate(divisors)]


def _scaled(fetch: FetchRecord, divisors: dict[date, float] | None) -> dict[date, float] | None:
    if divisors is None:
        return None
    return {day: price / divisors[day] for day, price in fetch.closes.items()}


def _usable(price: float) -> bool:
    return math.isfinite(price) and price > 0


def _session_bounds(day: date) -> dict[date, tuple[datetime, datetime]]:
    return nyse_sessions(date(day.year - 1, 12, 1), date(day.year + 1, 1, 31))


def _boundary(effective_date: date) -> tuple[datetime, datetime, datetime] | None:
    """The close of the last old-scale session, and the open and close of the first new one. None
    when the recorded date is no session, so the record cannot be right."""
    sessions = _session_bounds(effective_date)
    if effective_date not in sessions:
        return None
    following = min(day for day in sessions if day > effective_date)
    return sessions[effective_date][1], *sessions[following]


def _ratio(
    closes: Mapping[date, float], other: Mapping[date, float], through: date
) -> float | None:
    """`closes` over `other` on their last shared session up to `through` with two usable prices."""
    for day in sorted(closes.keys() & other.keys(), reverse=True):
        a, b = closes[day], other[day]
        if day <= through and _usable(a) and _usable(b):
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

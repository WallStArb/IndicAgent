"""Whether one name's dividends are known for one session (plan 188-02, "Dividend coverage").

Coverage often arrives nights after its session, and total-return prices are NaN outside it. So a
session's flag may be upgraded for a fixed number of sessions, and is then final: every later run
reads the same flag, and a session still uncovered is a real hole.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from src.intelligence.bars.sessions import nyse_sessions


@dataclass(frozen=True)
class CoverageSpanRecord:
    """One source's claim: the ex-dates it examined, both ends included, less its gaps.

    `declarations` are the (ex-date, declared on) pairs of its events, from Massive only. An event
    declared after its ex-date was not knowable then, so its session is not covered by that claim:
    the rule of `research/dividends.py`, which the block run's prices follow."""

    source: Literal["yahoo", "massive"]
    covered_from: date
    covered_to: date
    gaps: tuple[tuple[date, date], ...]
    declarations: tuple[tuple[date, date], ...]

    def __post_init__(self) -> None:
        if self.source != "massive" and self.declarations:
            raise ValueError(f"declaration dates on a {self.source} claim")
        for first, last in ((self.covered_from, self.covered_to), *self.gaps):
            if last < first:
                raise ValueError(f"a coverage span or gap ends {last} before it starts {first}")

    def covers(self, day: date, previous: date) -> bool:
        """Whether the claim knows the session `day`; `previous` is the session before it, since an
        ex-date that is no session belongs to the next one."""
        inside = self.covered_from <= day <= self.covered_to
        in_gap = any(first <= day <= last for first, last in self.gaps)
        late = any(previous < ex <= day and declared > ex for ex, declared in self.declarations)
        return inside and not in_gap and not late


@dataclass(frozen=True)
class CoverageCaptureRecord:
    """One night's claims for one name, only from the sources the research panel reads. A night on
    which the name had no claim is a capture with no spans, not a missing capture."""

    captured_at: datetime
    spans: tuple[CoverageSpanRecord, ...]

    def __post_init__(self) -> None:
        if self.captured_at.tzinfo is None:
            raise ValueError("the capture time has no time zone")


@dataclass(frozen=True)
class DividendFlagResult:
    """`final` is False while a later capture may still change the flag. `late` marks a covered
    session whose coverage was not yet known at the next open, when its signal was entered."""

    covered: bool
    final: bool
    late: bool


def dividend_flag(
    session: date,
    captures: Sequence[CoverageCaptureRecord],
    cutoff: datetime,
    lag_sessions: int,
) -> DividendFlagResult:
    """The flag of `session` as a run with this input cutoff reads it: the latest capture made by
    the cutoff and before the open that follows session + `lag_sessions`. The latest and not the
    best, because a source may withdraw a claim."""
    if lag_sessions < 0:
        raise ValueError("the coverage lag cannot be negative")
    if len({capture.captured_at for capture in captures}) != len(captures):
        raise ValueError("two captures at one time")
    around = nyse_sessions(date(session.year - 1, 12, 1), date(session.year + 1, 12, 31))
    if session not in around:
        raise ValueError(f"{session} is not a session")
    if cutoff < around[session][1]:
        raise ValueError(f"the input cutoff is before the close of {session}")
    opens = [bounds[0] for day, bounds in sorted(around.items()) if day > session]
    entry_open, deadline = opens[0], opens[lag_sessions]
    previous = max(day for day in around if day < session)
    read = [c for c in captures if c.captured_at <= cutoff]
    return DividendFlagResult(
        covered=(covered := _covered(session, previous, read, deadline)),
        final=cutoff >= deadline,
        late=covered and not _covered(session, previous, read, entry_open),
    )


def _covered(
    session: date, previous: date, captures: Sequence[CoverageCaptureRecord], before: datetime
) -> bool:
    known = [c for c in captures if c.captured_at < before]
    if not known:
        return False
    latest = max(known, key=lambda c: c.captured_at)
    return any(span.covers(session, previous) for span in latest.spans)

"""Dry plans for todos 848 and 851. ``extend`` runs a pit span back over month-ends the snapshots
listed the ticker without any identifier; ``run_spans`` places the runs the map dropped because
the instrument was already live. Pure compute, no I/O; nothing here is installed.

``plan_pit_map`` starts a span at the run's first month-end, and a record with neither composite
FIGI nor CIK never starts a run. The amendment (lead ruling 2026-12-25) walks back one month-end
at a time and stops at the first month where any of these fails:

1. the day files trade the ticker from that month to the span with no absence of ``gap_sessions``
   or more sessions and no close-to-close step of ``price_jump`` times (the identity check's two
   values; a step on a recorded split date still stops, counted apart);
2. no other live span holds the ticker or the symbol, and the month's record carries no
   identifier;
3. the month's one active record has an overlapping name and the type of the record at the
   span start. A name that differs goes to a reviewed list, never into the plan; it is judged
   before the type, so every name mismatch is listed.

A month the ticker is not in the active list stops the walk: no identity evidence.
"""

from __future__ import annotations

from bisect import bisect_left
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from src.intelligence.bars.ticker_entity_map_pit import (
    MASSIVE_ARCHIVE_START,
    P1_NAME_OVERLAP,
    PitRecord,
    _name_tokens,
    _names_overlap,
)

# Words that say what an instrument is, not whose it is. The pit rule's overlap test runs beside a
# CIK match; here the name is the evidence, so a match on these alone is no match.
_GENERIC = frozenset(
    "ads adr american depositary receipts reptg rep sponsored new technology technologies fund "
    "funds trust etf etn index holdings holding group international global capital financial "
    "energy resources ishares spdr proshares powershares direxion vaneck market vectors first "
    "select sector portfolio series daily bull bear".split()
)  # fmt: skip

# why the walk stopped
ABSENT = "absent_from_active"
KEYED = "keyed_record"
TWICE = "listed_twice"
TYPE_MISSING = "type_missing"
TYPE_DIFFERS = "type_differs"
NAME_DIFFERS = "name_differs"
OLDER_HOLDER = "may_be_the_older_holder"  # the months name the keyed record before them as well
HELD = "held_by_live_span"
GAP = "trading_gap"
STEP = "price_step"
SPLIT_STEP = "price_step_on_split"
FIRST_TRADE = "first_trade"  # the month is before the ticker's first traded session
FIRST_SNAPSHOT = "first_snapshot"  # nothing stopped it: every month passed
NO_ANCHOR = "no_anchor_record"


@dataclass(frozen=True)
class Extension:
    """One span's proposal: ``new_start`` equals ``old_start`` when nothing is added."""

    symbol: str
    ticker: str
    old_start: date
    new_start: date
    months: int
    stop: str
    other_name: str = ""  # the name that differed, for the reviewed list
    anchor_name: str = ""
    weakest: float = 1.0  # the weakest name overlap among the months added


def name_overlap(a: str | None, b: str | None) -> float:
    """The shared share of the smaller name's distinguishing words, and 0 unless the pit rule's
    own overlap test passes too: this test only ever refuses more than that one."""
    ta, tb = _name_tokens(a) - _GENERIC, _name_tokens(b) - _GENERIC
    if not (_names_overlap(a, b) and ta and tb):
        return 0.0
    return len(ta & tb) / min(len(ta), len(tb))


def trading_floor(
    closes: Mapping[date, float],
    sessions: Sequence[date],
    start: date,
    *,
    gap_sessions: int,
    price_jump: float,
    split_days: Collection[date] = (),
) -> tuple[date | None, str]:
    """``(floor, why)``: the earliest session from which the ticker trades to ``start`` without a
    break. ``closes`` holds the ticker's traded sessions. None when it did not trade before."""
    at = {day: i for i, day in enumerate(sessions)}
    traded = sorted(closes)
    before = [d for d in traded if d < start]
    if not before:
        return None, FIRST_TRADE
    newer = next((d for d in traded if d >= start), before[-1])
    for day in reversed(before):
        if day == newer:
            continue
        if at[newer] - at[day] - 1 >= gap_sessions:
            return (newer, GAP) if newer < start else (None, GAP)
        if not 1 / price_jump < closes[newer] / closes[day] < price_jump:
            why = SPLIT_STEP if newer in split_days else STEP
            return (newer, why) if newer < start else (None, why)
        newer = day
    return newer, FIRST_TRADE


def extend(
    symbol: str,
    ticker: str,
    start: date,
    *,
    month_ends: Sequence[date],
    records: Mapping[date, Sequence[PitRecord]],
    floor: date,
    floor_reason: str,
    held: Collection[tuple[date, date | None]],
) -> Extension:
    """Walk back from ``start``. ``records`` holds the ticker's active records by month-end,
    ``held`` the other live spans of this ticker or symbol."""

    added: list[str | None] = []  # the names of the months added

    def done(new: date, months: int, stop: str, other: str = "") -> Extension:
        weakest = min((name_overlap(n, anchor_name) for n in added[:months]), default=1.0)
        return Extension(symbol, ticker, start, new, months, stop, other, anchor_name, weakest)

    anchors = records.get(start, ())
    anchor_name = anchors[0].name or "" if anchors else ""
    if len(anchors) != 1:
        return done(start, 0, NO_ANCHOR)
    anchor = anchors[0]
    new, months = start, 0
    for month in sorted((m for m in month_ends if m < start), reverse=True):
        rows = records.get(month, ())
        if not rows:
            return done(new, months, ABSENT)
        if len(rows) > 1:
            return done(new, months, TWICE)
        record = rows[0]
        if record.composite_figi or record.cik:
            older = record.name
            if any(name_overlap(n, older) >= name_overlap(n, anchor.name) for n in added):
                return done(start, 0, OLDER_HOLDER, older or "")
            return done(new, months, KEYED)
        if name_overlap(record.name, anchor.name) < P1_NAME_OVERLAP:
            return done(new, months, NAME_DIFFERS, record.name or "")
        if not (record.type and anchor.type):
            return done(new, months, TYPE_MISSING)
        if record.type != anchor.type:
            return done(new, months, TYPE_DIFFERS)
        if month < floor:
            return done(new, months, floor_reason)
        if any(a < new and (b is None or month < b) for a, b in held):
            return done(new, months, HELD)
        new, months = month, months + 1
        added.append(record.name)
    # a run in the first snapshot starts at the archive start (the pit rule's own start)
    if months and new == min(month_ends):
        new = max(floor, MASSIVE_ARCHIVE_START)
    return done(new, months, FIRST_SNAPSHOT)


@dataclass(frozen=True)
class DroppedRun:
    """A pit run the map dropped as ``already_live`` for an instrument: the FIGI (or the
    instrument's own ticker) already said it is that instrument. ``first`` and ``last`` are the
    first and last month-end snapshots that listed it."""

    symbol: str
    ticker: str
    first: date
    last: date


@dataclass(frozen=True)
class RunSpan:
    symbol: str
    ticker: str
    start: date
    end: date | None  # None open
    sessions: int
    longest_gap: int  # sessions absent inside the span; reviewed, identity is the run's


def _cut(base: tuple[date, date], cuts: Sequence[tuple[date, date | None]]) -> list:
    pieces = [base]
    for c0, c1 in cuts:
        nxt = []
        for a0, a1 in pieces:
            hi = c1 or date.max
            nxt += [(x, y) for x, y in ((a0, min(a1, c0)), (max(a0, hi), a1)) if x < y]
        pieces = nxt
    return pieces


def run_spans(
    runs: Sequence[DroppedRun],
    *,
    month_ends: Sequence[date],
    traded: Mapping[str, Sequence[date]],
    sessions: Sequence[date],
    spans: Mapping[str, Sequence[tuple[str, date, date | None]]],
) -> list[RunSpan]:
    """The spans todos 848 and 851 are missing, for one or more instruments.

    ``spans`` holds every live span as ``(ticker, start, end)`` by symbol. A run covers from the
    month-end before its first listing to the month-end after its last (the trading days decide
    where inside), stops before the instrument's first span, and never takes days another span or
    an earlier planned run holds for the ticker. ``traded`` holds sorted traded sessions."""
    months = sorted(month_ends)
    at = {day: i for i, day in enumerate(sessions)}
    taken: dict[str, list[tuple[date, date | None]]] = {}
    for rows in spans.values():
        for ticker, start, end in rows:
            taken.setdefault(ticker, []).append((start, end))
    out: list[RunSpan] = []
    for run in sorted(runs, key=lambda r: (r.symbol, r.first, r.ticker)):
        i, j = bisect_left(months, run.first), bisect_left(months, run.last)
        lo = months[i - 1] + timedelta(days=1) if i else MASSIVE_ARCHIVE_START
        hi = months[j + 1] if j + 1 < len(months) else date.max
        # a rename inside one instrument: this run starts after the one before it ended
        earlier = [s for s in out if s.symbol == run.symbol and s.end and s.end <= run.first]
        lo = max([lo, *(s.end for s in earlier if s.end)])
        first_span = min((a for _, a, _ in spans.get(run.symbol, ())), default=date.max)
        days = traded.get(run.ticker, ())
        for a0, a1 in _cut((lo, min(hi, first_span)), taken.get(run.ticker, ())):
            mine = [d for d in days if a0 <= d < a1]
            if not mine:
                continue
            if a1 == first_span != date.max:
                end = a1  # it runs into the instrument's own span
            elif mine[-1] == sessions[-1] and a1 > sessions[-1]:
                end = None  # still trading where the day files stop, and nothing bounds it
            else:
                end = mine[-1] + timedelta(days=1)
            gap = max((at[b] - at[a] - 1 for a, b in zip(mine, mine[1:], strict=False)), default=0)
            out.append(RunSpan(run.symbol, run.ticker, mine[0], end, len(mine), gap))
            taken.setdefault(run.ticker, []).append((mine[0], end))
    return out

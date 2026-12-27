"""Canonical bar selection from raw rows by policy, a pure function (phase 191 plan 02).

Design: docs/plans/2026-10-12-unified-raw-bar-table-design.md (Canonical section). For each
(symbol, timeframe, timestamp) the canonical row is the one the highest-ranked vendor holds in
`ohlcv_raw`; within a vendor the kind with the lowest CVR `bar_kind` sort_order wins. The ranking
comes from `bar_source_policy` (the symbol-specific row covering the slot date beats the
timeframe default, then primary_source, then fallback_source).

Selection is a function of the raw rows and the policy only, never of write order: shuffling the
candidates cannot change the result. A missing policy row raises (a slot without a policy fails
loud, as the daily rule does). A slot no ranked vendor holds yields nothing (missing is NaN, no
fill). Rows of vendor `derived` and kinds `smart_adjusted` and `iex_rth` are never selected:
`iex_rth` is Alpaca's feed=iex answer, IEX prints only (SPY 5m volume about 4% of consolidated,
measured 2026-10-26), kept in raw but not admitted to canonical until a basis study admits it.

Two rules added at the selection gate (plan 191-07, review of plans 04 and 05):
- Session. A kind that is defined as regular-hours (`sip_rth`, D-191-A; `iex_rth`, the same
  window on feed=iex, though never selected today) is a candidate only on
  the regular trading hours grid (open inclusive, close exclusive, 5 minute step from the NYSE
  open, early closes included). Raw keeps every bar a vendor served, Alpaca's extended-hours bars
  among them (the RTH-window kinds also hold pre- and post-market stamps); such a stamp is never a
  candidate, so extended-hours bars cannot enter canonical 5m or the 15m/1h derivation that reads
  it. The rule is by kind, not by vendor-blind calendar: IBKR answers an RTH request with its own
  session (bars to 16:00 ET on early-close days, a 14:30 UTC open on 2006-12-27 where the calendar
  says 14:32) and canonical holds exactly those, so a calendar filter on every vendor would drop
  real canonical rows.
- Dates. A policy span is matched by the NYSE session date (America/New_York calendar date of the
  stamp), not the UTC date: a post-close stamp after 00:00 UTC belongs to the session it closes.

Session-level fallback (second review of plan 191-07, finding 3). A fallback never fills single
slots of a session the primary served: vendors differ in what they count (Alpaca SIP volume runs
1.1 to 2x IBKR's on the same bar), so a session spliced from two vendors puts a step into every
volume feature and the 15m/1h derivation (52 of 57 series on 2026-10-09, Alpaca mornings and IBKR
afternoons). Per (symbol, timeframe, session date) the session's slots are those any ranked vendor
holds; a vendor is complete when it holds all of them. The session is taken whole from the first
ranked vendor that is complete. When none is, it is taken from the vendor holding the most of
them (ties by rank) and the slots only another vendor holds are left out (`dropped`: the writer
retracts a canonical row there, missing is NaN). Every session not taken from the primary is
recorded in `SelectionOutcome.choices`, as is a session whose chosen vendor holds fewer slots than
the calendar's regular-hours grid.

Pure Ring 1: no database access, no services imports.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from zoneinfo import ZoneInfo

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.vendor_kind import (
    KIND_ALPACA_RAW,
    KIND_ALPACA_RTH,
    VENDOR_DERIVED,
)

NEVER_SELECTED_KINDS = frozenset({"smart_adjusted", "iex_rth"})

# The kind gate (todo 770): the two Alpaca SIP kinds never compete. A series with no cutover
# record, and every session before its from_session, never selects sip_raw; from from_session on
# it never selects sip_rth. There is no fallback from one to the other.
_NEVER_BEFORE_CUTOVER = NEVER_SELECTED_KINDS | {KIND_ALPACA_RAW}
_NEVER_FROM_CUTOVER = NEVER_SELECTED_KINDS | {KIND_ALPACA_RTH}


@dataclass(frozen=True)
class CutoverRow:
    """One bar_kind_cutover row. from_session None is a revert of the row it supersedes."""

    cutover_id: str
    symbol: str
    timeframe: str
    from_session: date | None
    recorded_at: datetime
    supersedes: str | None


def cutovers_known_at(rows: Iterable[CutoverRow], horizon: datetime) -> dict[tuple[str, str], date]:
    """(symbol, timeframe) -> from_session of the cutover in force at `horizon`: the rows recorded
    by then, less those a row recorded by then supersedes. Two rows in force for one series raise.
    """
    if horizon.tzinfo is None:
        raise ValueError("horizon must be timezone-aware")
    known = [row for row in rows if row.recorded_at <= horizon]
    superseded = {row.supersedes for row in known if row.supersedes is not None}
    out: dict[tuple[str, str], date] = {}
    for row in known:
        if row.cutover_id in superseded or row.from_session is None:
            continue
        key = (row.symbol, row.timeframe)
        if key in out:
            raise ValueError(f"more than one bar_kind_cutover row is in force for {key}")
        out[key] = row.from_session
    return out


def never_selected_kinds(day: date, from_session: date | None) -> frozenset[str]:
    """The kinds session `day` of a series cut over at `from_session` (None: not) never selects."""
    if from_session is not None and day >= from_session:
        return _NEVER_FROM_CUTOVER
    return _NEVER_BEFORE_CUTOVER


# Timeframes with a regular-hours session grid, with the step in minutes, and the raw kinds
# defined as regular-hours only (the others are the vendor's own answer to an RTH request).
# sip_rth and iex_rth are the same vendor-aggregate class, one per feed: the feed changes the
# volume basis, never the session shape, so both are session-bound.
RTH_GRID_STEP_MINUTES: dict[str, int] = {"5m": 5}
SESSION_BOUND_KINDS = frozenset({KIND_ALPACA_RTH, KIND_ALPACA_RAW, "iex_rth", "sip_flat_agg"})
SESSION_TZ = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class PolicyRow:
    """A bar_source_policy row (symbol None is the timeframe default)."""

    timeframe: str
    symbol: str | None
    valid_from: date
    valid_to: date | None
    primary_source: str
    fallback_source: str | None

    def covers(self, slot_date: date) -> bool:
        return self.valid_from <= slot_date and (self.valid_to is None or slot_date < self.valid_to)


@dataclass(frozen=True)
class Candidate:
    """One vendor-served row of ohlcv_raw."""

    timestamp: datetime
    symbol: str
    timeframe: str
    vendor: str
    kind: str
    open: float
    high: float
    low: float
    close: float
    volume: int | None
    # When the vendor served the row. Read only by the ex_date rule of split_rescale; not part
    # of a candidate's identity.
    served_at: datetime | None = field(default=None, compare=False)


@lru_cache(maxsize=16)
def rth_grid_stamps(timeframe: str, first_year: int, last_year: int) -> frozenset[datetime]:
    """Every regular-hours stamp of `timeframe` for the NYSE sessions of [first_year, last_year].

    Open inclusive, close exclusive: a 16:00 ET close gives 09:30..15:55 (78 five minute stamps),
    a 13:00 ET early close gives 09:30..12:55. Bounds come from the calendar, never a count.
    """
    step = timedelta(minutes=RTH_GRID_STEP_MINUTES[timeframe])
    stamps: set[datetime] = set()
    for open_ts, close_ts in nyse_sessions(
        date(first_year, 1, 1), date(last_year, 12, 31)
    ).values():
        stamp = open_ts
        while stamp < close_ts:
            stamps.add(stamp.astimezone(UTC))
            stamp += step
    return frozenset(stamps)


def partition_session(
    candidates: Iterable[Candidate],
) -> tuple[list[Candidate], list[Candidate]]:
    """(on-grid, off-grid) candidates. Only session-bound kinds (`sip_rth`, `iex_rth`) at a
    timeframe with a session grid are tested; every other candidate is on-grid."""
    held = list(candidates)
    years: dict[str, list[int]] = {}
    for c in held:
        if c.timeframe in RTH_GRID_STEP_MINUTES and c.kind in SESSION_BOUND_KINDS:
            y = c.timestamp.astimezone(UTC).year
            span = years.setdefault(c.timeframe, [y, y])
            span[0], span[1] = min(span[0], y), max(span[1], y)
    # One calendar year of slack each side: a stamp near a year boundary may belong to the
    # neighbouring year's session in New York time.
    grids = {tf: rth_grid_stamps(tf, lo - 1, hi + 1) for tf, (lo, hi) in years.items()}
    on_grid: list[Candidate] = []
    off_grid: list[Candidate] = []
    for c in held:
        grid = grids.get(c.timeframe) if c.kind in SESSION_BOUND_KINDS else None
        (off_grid if grid is not None and c.timestamp not in grid else on_grid).append(c)
    return on_grid, off_grid


def session_date(timestamp: datetime) -> date:
    """The NYSE session date of a stamp: its America/New_York calendar date."""
    return timestamp.astimezone(SESSION_TZ).date()


def rank_vendors(
    policy_rows: Iterable[PolicyRow], symbol: str, timeframe: str, slot_date: date
) -> list[str]:
    """Vendors in selection order for a slot; LookupError when no policy row covers it."""
    covering = [p for p in policy_rows if p.timeframe == timeframe and p.covers(slot_date)]
    for scope in (symbol, None):
        scoped = [p for p in covering if p.symbol == scope]
        if len(scoped) > 1:
            raise ValueError(
                f"{len(scoped)} bar_source_policy rows cover {symbol} {timeframe} {slot_date}"
            )
        if scoped:
            row = scoped[0]
            return [row.primary_source] + ([row.fallback_source] if row.fallback_source else [])
    raise LookupError(f"no bar_source_policy row covers {symbol} {timeframe} {slot_date}")


def select_slot(
    candidates: Iterable[Candidate],
    ranking: Sequence[str],
    kind_order: Mapping[str, int],
    never: frozenset[str] = _NEVER_BEFORE_CUTOVER,
) -> Candidate | None:
    """The winning candidate of one slot, or None when no ranked vendor holds it."""
    eligible = [
        c
        for c in candidates
        if c.vendor != VENDOR_DERIVED and c.kind not in never and c.vendor in ranking
    ]
    for vendor in ranking:
        held = [c for c in eligible if c.vendor == vendor]
        if held:
            unknown = sorted({c.kind for c in held} - kind_order.keys())
            if unknown:
                raise KeyError(f"kind(s) {unknown} have no CVR bar_kind sort_order")
            return min(held, key=lambda c: (kind_order[c.kind], c.kind))
    return None


@lru_cache(maxsize=64)
def grid_by_session(timeframe: str, year: int) -> dict[date, frozenset[datetime]]:
    """Session date -> its regular-hours grid stamps, for the sessions of `year`."""
    out: dict[date, set[datetime]] = defaultdict(set)
    for stamp in rth_grid_stamps(timeframe, year, year):
        out[session_date(stamp)].add(stamp)
    return {day: frozenset(stamps) for day, stamps in out.items()}


def session_grid(timeframe: str, day: date) -> frozenset[datetime] | None:
    """The calendar's regular-hours stamps of session `day`; None for a timeframe without a
    session grid or a date that is no NYSE session."""
    if timeframe not in RTH_GRID_STEP_MINUTES:
        return None
    return grid_by_session(timeframe, day.year).get(day)


@dataclass(frozen=True)
class SessionChoice:
    """A session not taken whole from its primary vendor, or taken whole but holding fewer
    slots than the calendar's grid (module docstring; third review of plan 191-07, finding 4).
    Persisted in bar_session_choice by services/bar_selection.py."""

    symbol: str
    timeframe: str
    session: date
    ranking: tuple[str, ...]
    vendor: str  # the vendor the session was taken from
    complete: bool  # False: no ranked vendor held every slot; the others' slots were dropped
    n_slots: int  # the session's slots (held by any ranked vendor)
    n_vendor_slots: int  # of those, the chosen vendor's
    n_grid_slots: int | None = None  # the calendar's regular-hours slots (None: no grid)
    n_vendor_grid_slots: int | None = None  # of those, the chosen vendor's
    dropped: tuple[datetime, ...] = ()  # slots another vendor held that the session left out
    # the ranked-first vendor's regular-hours slots: 0 says the primary held nothing that
    # session (a fallback by absence), more says it held part (a fallback by shortfall)
    n_primary_grid_slots: int | None = None

    @property
    def fallback(self) -> bool:
        return self.vendor != self.ranking[0]

    @property
    def partial(self) -> bool:
        """The chosen vendor holds fewer regular-hours slots than the calendar has."""
        return self.n_grid_slots is not None and (self.n_vendor_grid_slots or 0) < self.n_grid_slots


@dataclass(frozen=True)
class SelectionOutcome:
    """The result of selecting a candidate set: winners plus the counts a loader must report."""

    winners: list[Candidate]
    n_slots: int  # on-grid slots with at least one candidate
    n_unselected: (
        int  # of those, slots no ranked vendor holds: a policy gap (see unselected_vendors)
    )
    n_off_grid: int  # candidates dropped by the session rule
    # slots of a session another ranked vendor held but the chosen vendor did not (no complete
    # vendor): no winner, and the writer retracts a canonical row there
    dropped: tuple[tuple[str, str, datetime], ...] = ()
    # every slot whose candidates exist but none is selectable (the n_unselected policy gaps and
    # the n_excluded never-selected kinds): canonical holds no row there, and the writer retracts
    # one written before (canonical = f(raw, policy))
    unselected: tuple[tuple[str, str, datetime], ...] = ()
    # of those, slots whose every candidate is a never-selected kind (iex_rth, smart_adjusted): a
    # deliberate exclusion, reported but not a failure (D-191-L follow-up)
    n_excluded: int = 0
    # sessions not taken whole from the primary, or holding fewer slots than the calendar grid
    choices: tuple[SessionChoice, ...] = ()
    # the n_unselected slots counted by (vendors holding a selectable kind there, slot is on the
    # regular-hours session grid)
    unselected_vendors: Counter[tuple[frozenset[str], bool]] = field(default_factory=Counter)
    sessions: tuple[date, ...] = ()  # every session date selected (the choices' scope)


def select_slots(
    candidates: Iterable[Candidate],
    policy_rows: Sequence[PolicyRow],
    kind_order: Mapping[str, int],
    cutovers: Mapping[tuple[str, str], date] | None = None,
) -> SelectionOutcome:
    """Select the winner of every on-grid slot present in `candidates`, one vendor per session
    (module docstring), with the counts. `cutovers` is `cutovers_known_at` of the series' records
    at the run's horizon; a series absent from it has none."""
    on_grid, off_grid = partition_session(candidates)
    sessions: dict[tuple[str, str, date], dict[datetime, list[Candidate]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for c in on_grid:
        sessions[(c.symbol, c.timeframe, session_date(c.timestamp))][c.timestamp].append(c)
    scopes: dict[tuple[str, str], list[PolicyRow]] = {}
    winners: list[Candidate] = []
    dropped: list[tuple[str, str, datetime]] = []
    unselected: list[tuple[str, str, datetime]] = []
    choices: list[SessionChoice] = []
    unselected_vendors: Counter[tuple[frozenset[str], bool]] = Counter()
    n_slots = n_unselected = n_excluded = 0
    for (symbol, timeframe, day), slots in sorted(sessions.items()):
        scoped = scopes.get((symbol, timeframe))
        if scoped is None:
            # the table holds a row per decision of every series; rank over this one's only
            scoped = scopes[(symbol, timeframe)] = [
                p for p in policy_rows if p.timeframe == timeframe and p.symbol in (None, symbol)
            ]
        ranking = rank_vendors(scoped, symbol, timeframe, day)
        n_slots += len(slots)
        never = never_selected_kinds(day, (cutovers or {}).get((symbol, timeframe)))
        # per slot, each ranked vendor's best candidate
        by_vendor: dict[str, dict[datetime, Candidate]] = {v: {} for v in ranking}
        for ts, here in slots.items():
            for vendor in ranking:
                best = select_slot(here, [vendor], kind_order, never)
                if best is not None:
                    by_vendor[vendor][ts] = best
        session_slots = set().union(*(set(v) for v in by_vendor.values()))
        grid = session_grid(timeframe, day)
        for ts in sorted(slots):
            if ts in session_slots:
                continue
            unselected.append((symbol, timeframe, ts))
            holders = frozenset(c.vendor for c in slots[ts] if c.kind not in never)
            if not holders:
                n_excluded += 1
            else:
                n_unselected += 1
                unselected_vendors[holders, grid is not None and ts in grid] += 1
        if not session_slots:
            continue
        # Completeness is judged on the calendar's regular-hours slots where the timeframe has a
        # grid: a vendor's after-close bar (IBKR SPY 16:00 to 16:10 ET) is no slot another
        # vendor owes, so it never makes a regular-hours vendor incomplete (third review, low).
        judged = session_slots & grid if grid is not None else session_slots
        complete = [v for v in ranking if judged <= set(by_vendor[v])]
        if complete:
            chosen = complete[0]
        else:
            most = max(len(judged & set(by_vendor[v])) for v in ranking)
            chosen = next(v for v in ranking if len(judged & set(by_vendor[v])) == most)
        left_out = tuple(ts for ts in sorted(session_slots) if ts not in by_vendor[chosen])
        choice = SessionChoice(
            symbol,
            timeframe,
            day,
            tuple(ranking),
            chosen,
            bool(complete),
            len(session_slots),
            len(by_vendor[chosen]),
            None if grid is None else len(grid),
            None if grid is None else len(grid & set(by_vendor[chosen])),
            left_out,
            None if grid is None else len(grid & set(by_vendor[ranking[0]])),
        )
        if choice.fallback or not choice.complete or choice.partial:
            choices.append(choice)
        for ts in sorted(session_slots):
            if ts not in by_vendor[chosen]:
                dropped.append((symbol, timeframe, ts))
                continue
            winners.append(by_vendor[chosen][ts])
    return SelectionOutcome(
        winners,
        n_slots,
        n_unselected,
        len(off_grid),
        tuple(dropped),
        unselected=tuple(unselected),
        n_excluded=n_excluded,
        choices=tuple(choices),
        unselected_vendors=unselected_vendors,
        sessions=tuple(sorted({day for (_s, _t, day) in sessions})),
    )


def select_all(
    candidates: Iterable[Candidate],
    policy_rows: Sequence[PolicyRow],
    kind_order: Mapping[str, int],
) -> list[Candidate]:
    """The winner of every on-grid slot present in `candidates`, sorted by (symbol, timeframe, timestamp)."""
    return select_slots(candidates, policy_rows, kind_order).winners

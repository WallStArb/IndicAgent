"""Massive cash dividends, second rule: records mapped by company, coverage without lookahead.

Pure, and used only by services/dividend_event_writer.py under ``--massive-rule v2``. Plan,
frozen thresholds and rule text: docs/plans/2026-12-24-dividend-data-fix.md. The first rule
stays untouched in massive_dividends.py, whose source is inside certified code keys; nothing in
research/ or the feature factory may import this module.

Mapping. Massive files some renamed companies' old dividends under their current ticker and
leaves others under the ticker of the day, sometimes both under one ticker (CB), so neither the
ex-date holder nor a later holder owns a reused ticker's records by position alone. For a record
(ticker, ex-date):

1. Nobody held the ticker on the ex-date: it belongs to the later holder, under the symbol it
   traded as then. That symbol is the later holder's own, or is reached by a chain of renames
   inside one CIK (each earlier symbol's last span ends at most MAX_SNAPSHOT_GAP_DAYS before the
   next one starts). No single such symbol: ambiguous.
2. A security held it, and no other company took it later: the holder owns it. A later holder with
   the holder's CIK, or known to have been listed only after the ex-date, is no contender.
3. A security held it and a contender took it later: contested. The holder never keeps it and the
   contender never receives it by having been listed. The one per-record evidence we hold is the
   contender's own filing of the same ex-date and amount under the ticker it traded as then: the
   record is that dividend's copy. Without it the date is unknown for everyone it could belong to.

A contested date is unknown for the holder either way, and still counts as a listed ex-date in its
payment interval, event state and statement veto: losing the record never makes the holder a
non-payer, and a later reuse of its ticker changes no day of the holder except that ex-date.

A CIK names a company only for common stock and ADRs; a fund's CIK is its trust, so it never
links two funds under different tickers.

Events. Records of one (symbol, ex-date) collapse as in the first rule, except that equal amounts
with two known, different distribution types are two payments and are summed. One dividend filed
under two tickers of a company is one payment; the two filings must agree or the date is dropped.

Coverage. Inside the symbol's own ticker spans from RULE_START a session without an event is a
zero, but only in a claimed group (security type, era, no event yet or after an event). The groups
are an input, those that passed the validation, never a default. Unknown whatever the group: a
dropped ex-date, an event declared after its ex-date, an ambiguous record's date, days between
spans, the overdue window after the last event, and everything from the filing date of a cash flow
statement that shows common dividends in a year with no listed event. The state of a day reads
only events on or before it and statements filed on or before it.
"""

from __future__ import annotations

import math
import statistics
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta

from src.intelligence.bars import massive_dividends as v1
from src.intelligence.bars.massive_dividends import (
    Coverage,
    DividendRecord,
    Hole,
    MassiveEvent,
    SpanIndex,
)
from src.intelligence.bars.massive_symbol_map import TickerSpan
from src.intelligence.bars.ticker_entity_map_pit import (
    MASSIVE_ARCHIVE_START,
    MAX_SNAPSHOT_GAP_DAYS,
)

RULE_ID = "massive-dividend-coverage-v2"
RULE_START = MASSIVE_ARCHIVE_START

DROP_AMBIGUOUS = "ambiguous_owner"
DROP_COPY = "copy_of_later_holder"  # contested, and the contender's own ticker lists it too

# Hole reasons (dividend_event_coverage_gap.reasons, migrations 608 and 696).
GAP_LATE = "declared_after_ex_date"
GAP_AMBIGUOUS = "ambiguous_owner"
GAP_OVERDUE = "overdue_window"
GAP_UNPROVEN = "unproven_group"
GAP_VETO = "statement_veto"

# Types whose CIK names one company (a fund's CIK is its trust).
COMPANY_TYPES = frozenset({"CS", "ADRC"})
CLAIMABLE_TYPES = ("CS", "ETF", "ADRC")
ERAS: Mapping[str, tuple[date, date]] = {
    "2003-2006": (RULE_START, date(2006, 12, 31)),
    "2007-2012": (date(2007, 1, 1), date(2012, 12, 31)),
    "2013-2025": (date(2013, 1, 1), date(2025, 12, 31)),
}
NO_EVENT_YET = "no_event_yet"
AFTER_EVENT = "after_event"
STATES = (NO_EVENT_YET, AFTER_EVENT)
_UNTYPED = (None, "", "unknown")
_ONE_DAY = timedelta(days=1)


@dataclass(frozen=True)
class OverdueRule:
    """The preregistered constants of rule v2 (plan of 2026-12-24); a change is a new rule id."""

    overdue_from: float = 1.25
    overdue_to: float = 2.25
    median_gaps: int = 8
    min_gaps: int = 2


RULE = OverdueRule()


@dataclass(frozen=True)
class Group:
    """One claimable stratum: security type, era and whether the name has had an event."""

    security_type: str
    era: str
    state: str

    def __post_init__(self) -> None:
        if (
            self.security_type not in CLAIMABLE_TYPES
            or self.era not in ERAS
            or self.state not in STATES
        ):
            raise ValueError(f"not a group of {RULE_ID}: {self}")

    @classmethod
    def parse(cls, text: str) -> Group:
        """``CS|2013-2025|after_event``."""
        parts = text.split("|")
        if len(parts) != 3:
            raise ValueError(f"group {text!r} is not type|era|state")
        return cls(*parts)


@dataclass(frozen=True)
class SymbolIdentity:
    """What is known about who a symbol is; empty or None where nothing captured says."""

    symbol: str
    ciks: frozenset[str]
    security_type: str | None
    listed_on: date | None  # the vendor's first listing date of the company


@dataclass(frozen=True)
class Attribution:
    """Who a record belongs to by ticker history. `symbol` None: `reason` says why, `involved` who
    it might be. `holder` is set when the ex-date holder's record is contested, and `contender` the
    only other symbol it could then belong to."""

    symbol: str | None
    reason: str | None = None
    involved: tuple[str, ...] = ()
    holder: str | None = None
    contender: str | None = None


class CompanyIndex:
    """Ticker spans and identities: the record-to-symbol mapping of the module docstring."""

    def __init__(
        self, spans: Iterable[TickerSpan], identities: Iterable[SymbolIdentity], capture_date: date
    ) -> None:
        known = [s for s in spans if s.valid_from <= capture_date]
        self.spans = SpanIndex(known)
        self.by_symbol = self.spans.by_symbol
        self.identities = {i.symbol: i for i in identities}
        self._holders: dict[str, list[TickerSpan]] = defaultdict(list)
        for span in known:
            self._holders[span.ticker].append(span)
        by_cik: dict[str, set[str]] = defaultdict(set)
        for symbol in self.by_symbol:
            for cik in self._identity(symbol).ciks:
                by_cik[cik].add(symbol)
        self._by_cik = by_cik

    def _identity(self, symbol: str) -> SymbolIdentity:
        return self.identities.get(symbol) or SymbolIdentity(symbol, frozenset(), None, None)

    def security_type(self, symbol: str) -> str | None:
        return self._identity(symbol).security_type

    def company(self, symbol: str) -> set[str]:
        """The symbols that are common lines of this symbol's company, itself included. A symbol
        of a shared CIK whose type is unknown is kept: it can only add doubt."""
        me = self._identity(symbol)
        if me.security_type not in COMPANY_TYPES:
            return {symbol}
        mates = {m for cik in me.ciks for m in self._by_cik[cik]}
        return {symbol} | {
            m
            for m in mates
            if self.security_type(m) is None or self.security_type(m) in COMPANY_TYPES
        }

    def company_ciks(self, symbol: str) -> frozenset[str]:
        """The CIKs whose company statements speak for this symbol; none for a fund, a preferred
        or an unknown type."""
        me = self._identity(symbol)
        return me.ciks if me.security_type in COMPANY_TYPES else frozenset()

    def _listed(self, symbol: str, day: date) -> bool:
        return any(span.covers(day) for span in self.by_symbol[symbol])

    def _renamed_from(self, symbol: str, day: date) -> str | None:
        """The symbol `symbol`'s company traded under on `day`, followed rename by rename; None
        when a step has no predecessor or more than one."""
        company, seen = self.company(symbol), {symbol}
        while not self._listed(symbol, day):
            start = self.by_symbol[symbol][0].valid_from
            before = []
            for mate in company - seen:
                end = self.by_symbol[mate][-1].valid_to
                if end is not None and 0 <= (start - end).days <= MAX_SNAPSHOT_GAP_DAYS:
                    before.append(mate)
            if len(before) != 1 or self.security_type(before[0]) is None:
                return None
            symbol = before[0]
            seen.add(symbol)
        return symbol

    def _listed_after(self, symbol: str, day: date) -> bool:
        """True only when the evidence says the company was first listed after `day`."""
        listed_on = self._identity(symbol).listed_on
        if listed_on is None:
            return False
        firsts = [self.by_symbol[m][0].valid_from for m in self.company(symbol)]
        return min(listed_on, *firsts) > day

    def owner(self, ticker: str, day: date) -> Attribution:
        """The symbol a record filed under `ticker` with ex-date `day` belongs to."""
        holder = self.spans.symbol_of(ticker, day)
        later = {s.symbol for s in self._holders.get(ticker, ()) if s.valid_from > day} - {holder}
        claimants: set[str] = set()
        involved = {holder} if holder else set()
        doubt = False
        for symbol in sorted(later):
            if self._listed(symbol, day):
                claimants.add(symbol)
                continue
            mates = {m for m in self.company(symbol) if self._listed(m, day)}
            if mates:
                involved |= mates
                # The ex-date holder itself, the company's only line then, needs no rename link.
                only = holder if mates == {holder} else None
                found = only or (self._renamed_from(symbol, day) if len(mates) == 1 else None)
                if found is None:
                    doubt = True
                else:
                    claimants.add(found)
            elif (
                holder is not None
                and not self._identity(holder).ciks & self._identity(symbol).ciks
                and not self._listed_after(symbol, day)
            ):
                doubt = True
        involved |= claimants
        rivals = claimants - {holder}
        if holder is not None and (doubt or rivals):
            contender = next(iter(rivals)) if len(rivals) == 1 and not doubt else None
            return Attribution(None, DROP_AMBIGUOUS, tuple(sorted(involved)), holder, contender)
        if doubt or len(rivals) > 1:
            return Attribution(None, DROP_AMBIGUOUS, tuple(sorted(involved)))
        owner = holder or next(iter(claimants), None)
        return Attribution(owner, None if owner else v1.DROP_UNMAPPED)


@dataclass
class Collapsed(v1.Collapsed):
    """The first rule's collapse output plus what the company mapping refused."""

    ambiguous_dates: dict[str, set[date]] = field(default_factory=dict)
    # ex-dates of contested records, by the symbol that held the ticker then
    contested_dates: dict[str, set[date]] = field(default_factory=dict)
    # records shown to be a copy per (ex-date holder, contender), and per ticker left ambiguous
    copies: Counter = field(default_factory=Counter)
    # records per owner filed under a ticker nobody held on the ex-date (the first rule lost them)
    recovered: Counter = field(default_factory=Counter)
    ambiguous_tickers: Counter = field(default_factory=Counter)


def collapse_events(
    records: Iterable[DividendRecord], index: CompanyIndex, capture_date: date
) -> Collapsed:
    """Map records to symbols by company and collapse them to one event per (symbol, ex-date).
    Every dropped record is counted by reason. Independent of record order."""
    out = Collapsed()
    by_key: dict[tuple[str, date], list[DividendRecord]] = defaultdict(list)
    undecided: list[tuple[DividendRecord, Attribution]] = []
    for rec in records:
        if rec.ex_date > capture_date:
            out.drops[v1.DROP_AFTER_CAPTURE] += 1
            continue
        got = index.owner(rec.ticker, rec.ex_date)
        if got.symbol is None:
            if got.reason == DROP_AMBIGUOUS:
                undecided.append((rec, got))
            else:
                out.drops[got.reason] += 1
            continue
        if index.spans.symbol_of(rec.ticker, rec.ex_date) is None:
            out.recovered[got.symbol] += 1
        by_key[(got.symbol, rec.ex_date)].append(rec)
    for rec, got in undecided:
        unknown_for = set(got.involved)
        if got.holder is not None:
            out.contested_dates.setdefault(got.holder, set()).add(rec.ex_date)
        if got.contender is not None and any(
            own.cash_amount == rec.cash_amount and own.currency == rec.currency
            for own in by_key.get((got.contender, rec.ex_date), ())
        ):
            out.drops[DROP_COPY] += 1
            out.copies[(got.holder, got.contender)] += 1
            unknown_for = set() if got.holder is None else {got.holder}
        else:
            out.drops[DROP_AMBIGUOUS] += 1
            out.ambiguous_tickers[rec.ticker] += 1
        for symbol in unknown_for:
            out.ambiguous_dates.setdefault(symbol, set()).add(rec.ex_date)
    for (symbol, ex_date), recs in sorted(by_key.items()):
        out.reported_dates.setdefault(symbol, set()).add(ex_date)
        reason, amount = _day_amount(recs)
        if reason is not None:
            out.drops[reason] += len(recs)
            out.dropped_dates.setdefault(symbol, set()).add(ex_date)
            continue
        declared = [r.declared_on for r in recs if r.declared_on is not None]
        out.events.setdefault(symbol, []).append(
            MassiveEvent(
                symbol=symbol,
                ex_date=ex_date,
                amount=amount,
                declared_on=min(declared) if declared else None,
                record_ids=tuple(sorted(r.record_id for r in recs)),
                pages=tuple(sorted({r.page for r in recs})),
            )
        )
    return out


def _day_amount(recs: Sequence[DividendRecord]) -> tuple[str | None, float]:
    """(drop reason, 0.0) or (None, the cash paid) for one symbol's records of one ex-date."""
    if any(r.currency != v1.USD for r in recs):
        return v1.DROP_NON_USD, 0.0
    if any(
        r.cash_amount is None or not math.isfinite(r.cash_amount) or r.cash_amount <= 0
        for r in recs
    ):
        return v1.DROP_BAD_AMOUNT, 0.0
    by_ticker: dict[str, list[DividendRecord]] = defaultdict(list)
    for rec in recs:
        by_ticker[rec.ticker].append(rec)
    totals: set[float] = set()
    for filed in by_ticker.values():
        payments = _payments(filed)
        if payments is None:
            return v1.DROP_CONFLICTING, 0.0
        totals.add(math.fsum(payments))
    if len(totals) != 1:
        return v1.DROP_CONFLICTING, 0.0
    return None, totals.pop()


def _payments(recs: Sequence[DividendRecord]) -> list[float] | None:
    """The separate payments among one ticker's records of one ex-date, or None when two records
    cannot be told apart as one dividend or two (the first rule's restatement test, applied
    between records whose types do not prove two payments)."""
    types_by_amount: dict[float, set[str]] = defaultdict(set)
    for i, a in enumerate(recs):
        x = v1._amount(a)
        types_by_amount[x].update(t for t in (a.distribution_type,) if t and t not in _UNTYPED)
        for b in recs[i + 1 :]:
            two_types = a.distribution_type != b.distribution_type and not (
                a.distribution_type in _UNTYPED or b.distribution_type in _UNTYPED
            )
            if not two_types and v1._restated([a, b]):
                return None
    return sorted(x for x, types in types_by_amount.items() for _ in range(max(1, len(types))))


@dataclass(frozen=True)
class StatementYear:
    """A full fiscal year whose cash flow statement shows common dividends paid."""

    period_end: date
    filed_on: date

    @property
    def period_start(self) -> date:
        end = self.period_end
        day = 28 if (end.month, end.day) == (2, 29) else end.day
        return date(end.year - 1, end.month, day) + _ONE_DAY


@dataclass(frozen=True)
class NameFacts:
    """What Massive listed for one symbol, by ex-date, and its company's statement years."""

    reported: frozenset[date] = frozenset()  # every listed ex-date: stored, dropped, contested
    dropped: frozenset[date] = frozenset()
    late: frozenset[date] = frozenset()  # declared after the ex-date
    ambiguous: frozenset[date] = frozenset()
    statements: tuple[StatementYear, ...] = ()


def name_facts(
    collapsed: Collapsed,
    symbol: str,
    statements: Iterable[StatementYear] = (),
    dropped: Collection[date] = (),
) -> NameFacts:
    """The coverage inputs of one symbol. `dropped` adds ex-dates the caller could not store (no
    prior close)."""
    return NameFacts(
        reported=frozenset(collapsed.reported_dates.get(symbol, ()))
        | frozenset(collapsed.contested_dates.get(symbol, ())),
        dropped=frozenset(collapsed.dropped_dates.get(symbol, ())) | frozenset(dropped),
        late=frozenset(
            e.ex_date
            for e in collapsed.events.get(symbol, ())
            if e.declared_on is not None and e.declared_on > e.ex_date
        ),
        ambiguous=frozenset(collapsed.ambiguous_dates.get(symbol, ())),
        statements=tuple(statements),
    )


def past_interval(days: Sequence[date], i: int) -> float | None:
    """Median of the last `median_gaps` gaps between the ex-dates up to and including days[i];
    None with fewer than `min_gaps` gaps."""
    past = days[max(0, i - RULE.median_gaps) : i + 1]
    gaps = [(b - a).days for a, b in zip(past, past[1:], strict=False)]
    return float(statistics.median(gaps)) if len(gaps) >= RULE.min_gaps else None


def _overdue(days: Sequence[date], end: date) -> list[Hole]:
    holes = []
    for i, last in enumerate(days):
        interval = past_interval(days, i)
        if interval is None:
            continue
        start = last + timedelta(days=math.ceil(RULE.overdue_from * interval))
        stop = last + timedelta(days=math.floor(RULE.overdue_to * interval))
        until = days[i + 1] - _ONE_DAY if i + 1 < len(days) else end
        if start <= min(stop, until):
            holes.append(Hole(start, min(stop, until), (GAP_OVERDUE,)))
    return holes


def _unproven(
    days: Sequence[date],
    start: date,
    end: date,
    security_type: str | None,
    claimed: Collection[Group],
) -> list[Hole]:
    """The event-free stretches of [start, end] that lie in no claimed group."""
    proven = [
        (era_from, era_to, state)
        for era, (era_from, era_to) in ERAS.items()
        for state in STATES
        if security_type in CLAIMABLE_TYPES and Group(security_type, era, state) in claimed
    ]
    holes = []
    edges = [start - _ONE_DAY, *days, end + _ONE_DAY]
    for i, (a, b) in enumerate(zip(edges, edges[1:], strict=False)):
        state = NO_EVENT_YET if i == 0 else AFTER_EVENT
        cursor, stop = a + _ONE_DAY, b - _ONE_DAY
        for era_from, era_to, proven_state in proven:
            if proven_state != state or era_to < cursor or era_from > stop:
                continue
            if era_from > cursor:
                holes.append(Hole(cursor, era_from - _ONE_DAY, (GAP_UNPROVEN,)))
            cursor = era_to + _ONE_DAY
        if cursor <= stop:
            holes.append(Hole(cursor, stop, (GAP_UNPROVEN,)))
    return holes


def _veto_from(facts: NameFacts, spans: Sequence[TickerSpan]) -> date | None:
    """The first filing date of a statement that contradicts the listed events. Only a fiscal
    year the symbol itself was listed through can: outside it the ex-date may be another
    symbol's, or before any listing."""
    filings = []
    for year in facts.statements:
        if year.filed_on <= year.period_end:
            raise ValueError(f"statement filed before its period ended: {year}")
        first, last = year.period_start, year.period_end
        if (
            any(s.valid_from <= first for s in spans)
            and any(s.valid_to is None or s.valid_to > last for s in spans)
            and not any(first <= d <= last for d in facts.reported)
        ):
            filings.append(year.filed_on)
    return min(filings, default=None)


def unknown_stretches(
    facts: NameFacts,
    spans: Sequence[TickerSpan],
    security_type: str | None,
    capture_date: date,
    claimed: Collection[Group],
) -> tuple[date, date, list[Hole]] | None:
    """(first day, last day, unknown stretches with one reason each, unmerged) of a symbol, or
    None when its spans hold no day from RULE_START to the capture date."""
    ordered = sorted(spans, key=lambda s: s.valid_from)
    if not ordered:
        return None
    start = max(ordered[0].valid_from, RULE_START)
    last_to = ordered[-1].valid_to
    end = min(capture_date, last_to - _ONE_DAY) if last_to is not None else capture_date
    if start > end:
        return None
    days = sorted(facts.reported)
    if days and not start <= days[0] <= days[-1] <= end:
        raise ValueError(f"{ordered[0].symbol}: ex-dates outside its spans {start} to {end}")
    holes = [
        Hole(day, day, (reason,))
        for reason, dates in (
            (v1.GAP_DROPPED, facts.dropped),
            (GAP_LATE, facts.late),
            (GAP_AMBIGUOUS, facts.ambiguous),
        )
        for day in dates
    ]
    for a, b in zip(ordered, ordered[1:], strict=False):
        if a.valid_to is None or a.valid_to > b.valid_from:
            raise ValueError(f"{a.symbol}: overlapping ticker spans {a} and {b}")
        if b.valid_from > a.valid_to:
            holes.append(Hole(a.valid_to, b.valid_from - _ONE_DAY, (v1.GAP_SPAN,)))
    holes += _overdue(days, end)
    holes += _unproven(days, start, end, security_type, claimed)
    veto = _veto_from(facts, ordered)
    if veto is not None:
        holes.append(Hole(veto, date.max - _ONE_DAY, (GAP_VETO,)))
    clipped = [
        Hole(max(h.gap_from, start), min(h.gap_to, end), h.reasons)
        for h in holes
        if h.gap_to >= start and h.gap_from <= end
    ]
    return start, end, clipped


def coverage(
    facts: NameFacts,
    spans: Sequence[TickerSpan],
    security_type: str | None,
    capture_date: date,
    claimed: Collection[Group],
) -> Coverage | None:
    """The claim of rule v2 for one symbol; None when no day of it is known."""
    found = unknown_stretches(facts, spans, security_type, capture_date, claimed)
    if found is None:
        return None
    start, end, stretches = found
    holes = tuple(v1._merge(stretches))
    if holes and holes[0].gap_from == start and holes[0].gap_to == end:
        return None
    return Coverage(start, end, holes)

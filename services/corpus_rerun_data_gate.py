"""The corpus rerun data gate (186-32, todo 593; the 584 rule, owner and lead 2026-11-04).

No corpus compute runs until every corpus-universe name's history is continuous where the compute
reads it (the names ever in `universe_membership`, `services.corpus_universe`): for each judged
name-year, every exchange-calendar session inside the name's membership span holds a tradeable 1d
bar and 5m coverage from the policy primary of its era, within the APR tolerances. Continuity, not
the earliest row: a name whose first 5m bar sits at its 1d start but with a hole mid-history fails.

Scope (materiality ruling, owner 2026-11-20; lead ruling 2026-11-21). A gate judges only what a
counted test can read, so a dead name is not charged for the years after it died:
- Membership span of a name: from the first day of its first `universe_membership` month to its
  last `as_of` (a month-end), inclusive. Sessions are counted only inside
  [max(proven start, calendar first session, span start), min(horizon, span end)]; a name that
  leaves and re-enters is counted over the whole span, so the gap years' sessions fall in years
  that are not judged.
- 1d term (scope C): a name-year is judged only if the name has a `universe_membership` row dated
  in that year. A year with no row is not judged, whatever bars exist.
- 5m term (scope B): judged only for a year in which the name has a `tier_5m` row, and (the
  1d-first run) only when the run's scope is `all`. Under scope `1d` the 5m term is still computed
  and reported (`failing_5m_not_gating`), but it does not gate and the record's `scope` says so;
  the step runner then refuses the intraday stages (services/corpus_rerun.py), and a `1d` run's
  chain holds none (the 1d-first run, runbook).
- A name whose proven start lies after its last membership month holds no readable session (the
  compute starts a name at its proven start): it is neither judged nor refused, and the record
  lists it in `names_member_before_proven_start`.
- 1d residual tolerance (ledger 2026-11-21b): a 1d name-year gates only when its missing share of
  judged sessions is above BOTH the APR `max_missing_1d_session_fraction` and the pre-registered
  constant RESIDUAL_1D_MISSING_FRACTION (5 percent), so the stricter of the two decides: with the
  APR at 0.01 the 5 percent constant is the effective gate, and an APR raised above it is. A
  name-year above the APR value and at or below the constant is a residual: reported in
  `residual_1d_name_years` with its counts, never failing the verdict. The constant is a module
  constant, not an APR key or a CLI argument (a tunable gate invites tuning after seeing results).
  It applies to the 1d term only: the 5m term and its APR tolerance are untouched.
- Named exceptions (ledger 2026-11-21b): a name-year in the APR list
  `infra.corpus_rerun.data_gate.held_name_years` ({symbol, year, evidence}) that would otherwise
  fail does not gate, on either term, and is reported in `held_name_years` with its evidence. A
  held entry that would not fail is not reported; an entry for any other name-year excuses nothing.
- Named holds of names without a proven start (ledger 2026-11-21g): a name in the APR list
  `infra.corpus_rerun.data_gate.held_names` ({symbol, evidence}) that has no proven start is neither
  judged nor refused and is reported in `held_names_by_list` with its evidence. Only the
  no-proven-start refusal is excusable this way; an entry for a name that has a start excuses nothing.
- The other thresholds are the pre-registered APR constants, unchanged. The names without a proven start,
  sessions or 1d sessions are refused or held exactly as before.

- Sessions are the exchange calendar's, keyed by contract_details session_id (resolved as
  src/core/bar_normalizer.py resolves it, never the contract's exchange, which is SMART for every
  name), from max(proven start, the calendar's first session) to the horizon, clipped to the
  membership span (above), so the 1d and 5m
  checks share one session list and a missing 1d bar cannot hide a missing 5m session. 1d bars
  before the calendar's first session are counted per name, never dropped unreported.
- The 5m (vendor, kind) of a session is its bar_source_policy_current primary (a symbol row beats
  the default) mapped through daily_rule.primary_pair with the Alpaca 5m era start read from the
  policy. A session is covered when its in-session bars reach
  infra.corpus_rerun.data_gate.min_session_bar_fraction of its own expected slots (its own open
  to close, so half days are shorter: bar-complete), when it lies inside an ohlcv_empty_history
  span of that vendor, or when it lies inside a completed answer of that (vendor, kind)
  (answer-complete, lead ruling 2026-11-05: a thin name's no-trade slots are the vendor's answer,
  not a hole). A completed answer is a complete ask of the vendor's coverage evidence
  (gap_plan.COVERAGE_EVIDENCE) in the ohlcv_ask_current view (migration 581, todo 596): one row
  per ask, complete when it has a terminal page, a gap-free page count and no failed or timeout
  page, each page's request row committed with its bars. An ask that held back partial bars
  answers its window only up to them, so it does not count. Request rows from before 581 (no
  ask_id) are not in the view and never count: a pre-581 page claims the rest of its window,
  records no next-page token and is written before the next page is asked. A session with
  bars inside a completed answer is answer-complete; one with no bars inside it is no_trades
  (lead ruling 2026-11-05: each 581 page commits with its bars, so a complete ask has no lost
  insert, whatever it served on other days).
  ohlcv_load never proves completeness: its requested range is the span of the bars served
  (requested_start = first_bar on every 5m row). Some bars and no evidence is partial, none is
  missing. One exception (ledger amendment, lead record 2026-12-03): in the Massive era from
  DAY_FILE_ANSWER_START, a session whose minute file the name's own 5m load lineage lists is
  answered by that file (a Massive minute file lists a ticker's minute only when it traded): with
  some bars it is answer-complete. The lineage lists a file only for a name it held a minute of,
  so a session with no bar is never answered this way and stays missing.
- A name with no proven start, no session, or no tradeable 1d session fails, unless the one
  recorded rule holds it: 1d empty-history spans of each 1d policy era's primary provider cover
  every calendar session from the calendar's first session to the horizon.

The fetch layer is set-based SQL (one 5m query per (vendor, kind), no per-name loop); `evaluate`
is pure. Nothing is written: the step runner (186-31) persists the result to corpus_run.
"""

from __future__ import annotations

import bisect
import dataclasses
import time
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

import structlog

from services.backfill_feature_factory import (
    default_data_horizon,
    filter_etf_contracts,
    proven_starts,
)
from services.corpus_rerun_apr import DATA_GATE_SCOPES, SCOPE_ALL, CorpusRerunApr
from services.corpus_universe import corpus_universe
from src.config.settings import Settings
from src.core.market_calendar import MarketCalendar, get_market_calendar
from src.intelligence.bars.daily_rule import PolicyRow, primary_pair
from src.intelligence.bars.gap_plan import COVERAGE_EVIDENCE
from src.intelligence.bars.vendor_kind import VENDOR_ALPACA, raw_kind_for_canonical

_logger = structlog.get_logger(__name__)

# Names per read query. Every fetch below filters `symbol = ANY(<names>)` over a hypertable view or
# a raw table. Measured on market_data_ohlcv_tradeable (1d): 200 names 1 s, 600 names 5 s, 1,000
# names 14 s, 4,000 names over 170 s, a growth that follows rows x names (the array is tested per
# row); the full universe stalled past the 30 minute statement timeout. Every query groups by
# symbol, so reading the names in chunks returns the same rows (checked equal on 600 names).
# Result-neutral, so not an APR key.
_NAME_CHUNK = 250


def _name_chunks(names: Sequence[str]) -> Iterator[list[str]]:
    for lo in range(0, len(names), _NAME_CHUNK):
        yield list(names[lo : lo + _NAME_CHUNK])


# Pre-registered gate constant (ledger 2026-11-21b, set after seeing the 31 failures and said so
# there): a 1d name-year whose missing share of judged sessions is at or below this is a disclosed
# residual and does not fail the verdict. Not an APR key and not a CLI argument: an operator-tunable
# gate threshold invites tuning after seeing results. See the module docstring for how it
# interacts with `max_missing_1d_session_fraction`.
RESIDUAL_1D_MISSING_FRACTION = 0.05

TF_5M = "5m"
TF_1D = "1d"
_SLOT = timedelta(minutes=5)

# contract_details session_id -> calendar key, as src/core/bar_normalizer.py resolves it (session
# 'nyse' is judged on the NYSE calendar). A session_id outside this map has no calendar here.
SESSION_CALENDAR: dict[str, str] = {"nyse": "NYSE"}

BAR_COMPLETE = "bar_complete"
ANSWER_COMPLETE = "answer_complete"
COVERED_EMPTY = "covered_empty"
NO_TRADES = "no_trades"
PARTIAL = "partial"

# The Massive day-file answer (ledger 2026-12-03d, lead record): a Massive-era session with bars
# whose minute file the name's own 5m load lineage lists counts answer-complete. PRE-REGISTERED
# gate constants, declared in that entry before the gate rerun they judge; changed only by a dated
# amendment, never tuned. The two-vendor evidence reaches DAY_FILE_MEASURED_FROM (Alpaca SIP
# history) on; the sessions before it, back to the archive start, are covered by the entry's
# stated assumption and counted apart (`day_file_answer_assumed`) so the assumed share is disclosed.
DAY_FILE_ANSWER_START = date(2003, 9, 10)  # the Massive archive's first session
DAY_FILE_MEASURED_FROM = date(2016, 1, 4)
DAY_FILE_VENDOR = "massive"

SURVIVORSHIP_CAVEAT_CODE = "survivorship_pre_alpaca_era_5m"
SURVIVORSHIP_CAVEAT_SOURCE = "todo 534 owner decision 2026-11-04"
SURVIVORSHIP_CAVEAT_TEXT = (
    "The universe was chosen today, so every result whose sample includes 5m history before the "
    "Alpaca era is survivorship-biased: names that stopped trading before today are absent."
)


# ---------------------------------------------------------------------------
# Value types
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Session:
    day: date
    open: datetime
    close: datetime

    @property
    def expected_slots(self) -> float:
        return (self.close - self.open) / _SLOT


@dataclass(frozen=True)
class Segment:
    """A run of one name's sessions [lo, hi) whose 5m primary serves under one (vendor, kind)."""

    lo: date
    hi: date
    vendor: str
    kind: str

    @property
    def era(self) -> str:
        return era_label(self.vendor, self.kind)


@dataclass(frozen=True)
class NameScope:
    """What the compute reads of one name: the years with a `universe_membership` row (1d), the
    years with a `tier_5m` row (5m), and its membership span [first, last] in days."""

    years_1d: frozenset[int]
    years_5m: frozenset[int]
    first: date  # first day of the first membership month
    last: date  # last as_of (a month-end), inclusive


@dataclass(frozen=True)
class EmptySpan:
    """One ohlcv_empty_history row; it answers the sessions from verified_from through
    empty_through (UTC dates, inclusive), as the 1d verdict audit reads it."""

    symbol: str
    timeframe: str
    provider: str
    empty_from: date
    verified_from: date
    empty_through: date

    def covers(self, day: date) -> bool:
        return self.verified_from <= day <= self.empty_through


@dataclass(frozen=True)
class CompletedAsk:
    """One complete ask of the coverage evidence: it answered [start, end) with n_bars bars."""

    symbol: str
    start: datetime
    end: datetime
    n_bars: int


@dataclass(frozen=True)
class Answers:
    """One (symbol, era)'s complete asks, merged, [start, end)."""

    starts: tuple[datetime, ...] = ()
    ends: tuple[datetime, ...] = ()

    def covers(self, session: Session) -> bool:
        i = bisect.bisect_right(self.starts, session.open) - 1
        return i >= 0 and session.close <= self.ends[i]


@dataclass
class NameYearTally:
    """Session counts of one (symbol, year, era). Before the 5m rows stream in, every session
    inside an empty-history span counts covered_empty and every other session inside a complete
    answer counts no_trades (the assumption of no bars); a streamed row replaces that assumption
    with its own class."""

    sessions: int = 0
    with_1d: int = 0
    bar_complete: int = 0
    answer_complete: int = 0
    no_trades: int = 0
    covered_empty: int = 0
    partial: int = 0
    # of answer_complete, the sessions only a Massive day file answered (ledger 2026-12-03d),
    # measured (on or after DAY_FILE_MEASURED_FROM) or assumed (before it); never a class of its own
    day_file_measured: int = 0
    day_file_assumed: int = 0

    @property
    def missing(self) -> int:
        return (
            self.sessions
            - self.bar_complete
            - self.answer_complete
            - self.no_trades
            - self.covered_empty
            - self.partial
        )

    @property
    def uncovered(self) -> int:
        return self.partial + self.missing

    def add(self, other: NameYearTally) -> None:
        for f in _TALLY_FIELDS:
            setattr(self, f, getattr(self, f) + getattr(other, f))

    @property
    def uncovered_by_bars(self) -> int:
        """Uncovered when completed answers are not counted (the bar basis alone)."""
        return self.sessions - self.bar_complete - self.covered_empty


TallyKey = tuple[str, int, str]  # (symbol, year, era)
_TALLY_FIELDS = (
    "sessions",
    "with_1d",
    "bar_complete",
    "answer_complete",
    "no_trades",
    "covered_empty",
    "partial",
    "day_file_measured",
    "day_file_assumed",
)


@dataclass
class EraCounts:
    names: int = 0
    names_at_depth: int = 0
    names_at_depth_by_bars: int = 0
    names_partial: int = 0
    names_none: int = 0
    name_years: int = 0
    failing_name_years: int = 0
    sessions: int = 0
    sessions_with_1d: int = 0
    bar_complete: int = 0
    answer_complete: int = 0
    no_trades: int = 0
    covered_empty: int = 0
    partial_sessions: int = 0
    missing_sessions: int = 0
    # of answer_complete, the Massive day-file answers (ledger 2026-12-03d): measured span, assumed span
    day_file_answer_measured: int = 0
    day_file_answer_assumed: int = 0


@dataclass(frozen=True)
class FailingNameYear:
    symbol: str
    year: int
    sessions: int
    missing_1d: int
    partial_5m: int
    missing_5m: int


@dataclass(frozen=True)
class HeldNameYear(FailingNameYear):
    """A name-year that would fail but is held by a named exception, with its evidence."""

    evidence: str


@dataclass(frozen=True)
class DataGateResult:
    ok: bool
    horizon: datetime
    calendar_key: str
    calendar_first_session: date
    alpaca_5m_era_start: date
    thresholds: dict[str, float]
    names_checked: int
    eras: dict[str, EraCounts]
    names_without_proven_start: tuple[str, ...]
    names_with_zero_sessions: tuple[str, ...]
    # Members whose proven start lies after their last membership month: the compute starts a
    # name at its proven start, so it reads none of their membership years. Disclosed, not gated.
    names_member_before_proven_start: tuple[str, ...]
    names_with_zero_1d_sessions: tuple[str, ...]
    held_names: dict[str, tuple[EmptySpan, ...]]
    failing_name_years: tuple[FailingNameYear, ...]
    pre_calendar_1d_sessions: dict[str, int]
    pre_calendar_1d_sessions_total: int
    scope: str
    caveat: dict[str, Any] | None = None
    # Name-years judged on the 5m term that fail it without failing the gate (scope `1d` only).
    failing_5m_not_gating: tuple[FailingNameYear, ...] = ()
    intraday_names: int = (
        0  # names the 5m term judged (the 5m tier); the rest have the 1d term only
    )
    # Disclosed, not gating: 1d name-years above the APR tolerance and within the residual
    # constant, and the named exceptions with their evidence (module docstring).
    residual_1d_name_years: tuple[FailingNameYear, ...] = ()
    held_name_years: tuple[HeldNameYear, ...] = ()
    # Names with no proven start held by the APR list `held_names` (ledger 2026-11-21g), by symbol
    # with their evidence: neither judged nor refused.
    held_names_by_list: dict[str, str] = dataclasses.field(default_factory=dict)

    def as_record(self) -> dict[str, Any]:
        """The JSON-safe record the runner stores in corpus_run.data_gate."""
        record: dict[str, Any] = _json_safe(asdict(self))
        return record


def _json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_json_safe(v) for v in value]
    if isinstance(value, date):  # datetime is a date
        return value.isoformat()
    return value


def era_label(vendor: str, kind: str) -> str:
    return f"{vendor}/{kind}"


# A name outside the 5m tier (amendment 2026-11-15) is judged on 1d alone: its sessions are one
# segment of this era, which has no 5m policy, no 5m answers and no 5m bars to count.
ONE_D_ONLY_ERA = era_label("none", "1d_only")


def one_d_only_segments(lo: date, hi: date) -> list[Segment]:
    """The single segment of a name that has no 5m term."""
    return [Segment(lo, hi, "none", "1d_only")]


# ---------------------------------------------------------------------------
# Calendar and policy (pure)
# ---------------------------------------------------------------------------


def resolve_calendar_key(universe: Sequence[Any], calendar: MarketCalendar) -> str:
    """The one calendar key the universe's session_ids resolve to. Raises, listing each name, on
    a session_id the calendar does not support (no partial gate), and on an empty universe (a
    gate over no names would pass vacuously)."""
    if not universe:
        raise ValueError("data gate: the corpus universe is empty")
    keys: set[str] = set()
    unsupported: list[str] = []
    for contract in universe:
        key = SESSION_CALENDAR.get(contract.session_id)
        if key is None or not calendar.supports_exchange(key):
            unsupported.append(f"{contract.symbol} (session_id {contract.session_id!r})")
        else:
            keys.add(key)
    if unsupported:
        raise ValueError(
            "data gate: no supported calendar for session_id of "
            f"{len(unsupported)} names: {', '.join(unsupported)}"
        )
    if len(keys) != 1:
        raise ValueError(f"data gate: one calendar per gate, the universe resolves to {keys}")
    return keys.pop()


def calendar_sessions(calendar: MarketCalendar, key: str, horizon: datetime) -> list[Session]:
    """The calendar's sessions from its first session that close at or before the horizon."""
    sessions: list[Session] = []
    day = calendar.first_session(key)
    while day <= horizon.date():
        if calendar.is_trading_day(key, day):
            open_ts, close_ts = calendar.session_bounds(key, day)
            if close_ts <= horizon:
                sessions.append(Session(day, open_ts.to_pydatetime(), close_ts.to_pydatetime()))
        day += timedelta(days=1)
    return sessions


def _policy_at(rows: Sequence[PolicyRow], symbol: str, day: date) -> PolicyRow:
    covering = [r for r in rows if r.covers(day)]
    for scope in (symbol, None):
        matched = [r for r in covering if r.symbol == scope]
        if len(matched) > 1:
            raise LookupError(f"bar_source_policy rows overlap for ({scope}) on {day}")
        if matched:
            return matched[0]
    raise LookupError(f"no bar_source_policy row covers {symbol} on {day}")


def policy_segments(
    rows: Sequence[PolicyRow], symbol: str, lo: date, hi: date, split_at: Iterable[date] = ()
) -> list[tuple[date, date, PolicyRow]]:
    """[lo, hi) cut where any policy row of the name (or the default) starts or ends, and at
    `split_at`; each piece with the row that governs it (a symbol row beats the default)."""
    cuts = {lo, hi, *split_at}
    for r in rows:
        if r.symbol in (None, symbol):
            cuts.add(r.valid_from)
            if r.valid_to is not None:
                cuts.add(r.valid_to)
    bounds = sorted(c for c in cuts if lo <= c <= hi)
    return [(a, b, _policy_at(rows, symbol, a)) for a, b in zip(bounds, bounds[1:], strict=False)]


def alpaca_5m_era_start(rows_5m: Sequence[PolicyRow]) -> date:
    """valid_from of the default 5m policy row whose primary is Alpaca."""
    starts = [
        r.valid_from for r in rows_5m if r.symbol is None and r.primary_source == VENDOR_ALPACA
    ]
    if len(starts) != 1:
        raise LookupError(f"expected one default 5m Alpaca policy row, found {len(starts)}")
    return starts[0]


def five_minute_segments(
    rows_5m: Sequence[PolicyRow], symbol: str, lo: date, hi: date, era_start: date
) -> list[Segment]:
    """The name's [lo, hi) by the (vendor, kind) its 5m primary serves under."""
    segments: list[Segment] = []
    for a, b, row in policy_segments(rows_5m, symbol, lo, hi, split_at=(era_start,)):
        vendor, kind = primary_pair(row.primary_source, a, era_start)
        if segments and segments[-1] == Segment(segments[-1].lo, a, vendor, kind):
            segments[-1] = Segment(segments[-1].lo, b, vendor, kind)
        else:
            segments.append(Segment(a, b, vendor, kind))
    return segments


def pre_era_keys(segments: Mapping[str, Sequence[Segment]], era_start: date) -> frozenset[TallyKey]:
    """The tally keys (symbol, year, era) of sessions the 5m policy serves before the Alpaca era.
    Tallies are by year, so a key that sessions on both sides of the era start would share (the
    same name and label in the era start's year) cannot be split; that policy shape refuses
    rather than let the caveat count post-era sessions as pre-era."""
    pre: set[TallyKey] = set()
    post: set[TallyKey] = set()
    for symbol, segs in segments.items():
        for seg in segs:
            if seg.era == ONE_D_ONLY_ERA:  # no 5m sessions: nothing for the 5m caveat to count
                continue
            keys = pre if seg.lo < era_start else post
            last = seg.hi - timedelta(days=1)
            keys.update((symbol, year, seg.era) for year in range(seg.lo.year, last.year + 1))
    if pre & post:
        raise LookupError(
            f"5m sessions before and after {era_start} share a (name, year, era) tally: "
            f"{sorted(pre & post)[:5]}; the survivorship caveat cannot split them"
        )
    return frozenset(pre)


def name_scopes(rows: Iterable[tuple[str, int, bool, date, date]]) -> dict[str, NameScope]:
    """Per name, from (symbol, year, any tier_5m in the year, first as_of, last as_of of the year)
    rows of `universe_membership`: the judged years and the membership span."""
    years: dict[str, dict[int, bool]] = defaultdict(dict)
    spans: dict[str, tuple[date, date]] = {}
    for symbol, year, tier, lo, hi in rows:
        years[symbol][year] = years[symbol].get(year, False) or tier
        first, last = spans.get(symbol, (lo, hi))
        spans[symbol] = (min(first, lo), max(last, hi))
    return {
        symbol: NameScope(
            years_1d=frozenset(by_year),
            years_5m=frozenset(y for y, tier in by_year.items() if tier),
            first=spans[symbol][0].replace(day=1),
            last=spans[symbol][1],
        )
        for symbol, by_year in years.items()
    }


def clip_segments(
    segments: Mapping[str, Sequence[Segment]], scopes: Mapping[str, NameScope]
) -> dict[str, list[Segment]]:
    """Each name's segments cut to its membership span; a name without a membership row, or whose
    span holds none of its segments, keeps none (so the gate reports it as having no sessions)."""
    out: dict[str, list[Segment]] = {}
    for symbol, segs in segments.items():
        scope = scopes.get(symbol)
        if scope is None:
            continue
        end = scope.last + timedelta(days=1)
        clipped = [
            replace(seg, lo=max(seg.lo, scope.first), hi=min(seg.hi, end))
            for seg in segs
            if max(seg.lo, scope.first) < min(seg.hi, end)
        ]
        if clipped:
            out[symbol] = clipped
    return out


def _sessions_in(days: Sequence[date], lo: date, hi_inclusive: date) -> int:
    return bisect.bisect_right(days, hi_inclusive) - bisect.bisect_left(days, lo)


def hold_spans(
    rows_1d: Sequence[PolicyRow],
    symbol: str,
    days: Sequence[date],
    spans_1d: Mapping[tuple[str, str], Sequence[EmptySpan]],
) -> tuple[EmptySpan, ...] | None:
    """The one recorded hold: 1d empty-history spans whose provider is the 1d policy primary of
    the era they answer, together covering every calendar session in `days`. Returns the spans
    used, or None (a span of another provider holds nothing)."""
    if not days:
        return None
    used: list[EmptySpan] = []
    for lo, hi, row in policy_segments(rows_1d, symbol, days[0], days[-1] + timedelta(days=1)):
        segment_days = days[bisect.bisect_left(days, lo) : bisect.bisect_left(days, hi)]
        if not segment_days:
            continue
        spans = spans_1d.get((symbol, row.primary_source), ())
        if not all(any(s.covers(d) for s in spans) for d in segment_days):
            return None
        used.extend(s for s in spans if s not in used)
    return tuple(used)


# ---------------------------------------------------------------------------
# Tallies (pure)
# ---------------------------------------------------------------------------


def merge_answers(asks: Iterable[CompletedAsk]) -> dict[str, Answers]:
    """Per symbol, the merged windows of its complete asks."""
    windows: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
    for ask in asks:
        if ask.start < ask.end:
            windows[ask.symbol].append((ask.start, ask.end))
    answers: dict[str, Answers] = {}
    for symbol, found in windows.items():
        merged: list[tuple[datetime, datetime]] = []
        for start, end in sorted(found):
            if merged and start <= merged[-1][1]:
                merged[-1] = (merged[-1][0], max(merged[-1][1], end))
            else:
                merged.append((start, end))
        answers[symbol] = Answers(tuple(a for a, _ in merged), tuple(b for _, b in merged))
    return answers


def day_file_answers(
    ranges: Iterable[tuple[str, date, date]],
    sessions_by_day: Mapping[date, Session],
    start: date,
    end: date,
) -> dict[str, Answers]:
    """Per symbol, the sessions its Massive 5m load rows span, from `start` to before `end`, as
    answers (first session open to last session close of each row's [first_bar, last_bar]).

    The same answer as the files the row's lineage lists, on every session the answer can touch:
    a load row lists a day file for its symbol exactly when the file held a minute of the ticker
    (ops_massive_load's MonthBatch adds the entry with the first row), so every session with
    Massive bars lies inside some load row's [first_bar, last_bar], and the rule applies only to a
    session with bars (record_session_bars). A span covers zero-bar sessions too, and those stay
    missing because the zero-bar pre-count never reads these answers. An unloaded name has no row
    and is answered nothing. No detail text is parsed."""
    days = sorted(sessions_by_day)
    asks = []
    for symbol, first, last in ranges:
        lo = bisect.bisect_left(days, max(first, start))
        hi = bisect.bisect_right(days, last) - 1
        while hi >= lo and days[hi] >= end:
            hi -= 1
        if hi >= lo:
            asks.append(
                CompletedAsk(
                    symbol, sessions_by_day[days[lo]].open, sessions_by_day[days[hi]].close, 0
                )
            )
    return merge_answers(asks)


def classify_session(
    bars: int, expected_slots: float, fraction: float, in_span: bool, answered: bool
) -> str:
    """A session with bars: bar-complete when its bars reach `fraction` of its expected slots,
    else covered by an empty-history answer, else answer-complete inside a completed answer,
    else partial."""
    if bars >= fraction * expected_slots:
        return BAR_COMPLETE
    if in_span:
        return COVERED_EMPTY
    return ANSWER_COMPLETE if answered else PARTIAL


def _zero_bar_class(
    session: Session, spans: Sequence[EmptySpan], answers: Answers | None
) -> str | None:
    """What a session with no bars counts as: covered_empty, no_trades or (None) missing."""
    if any(s.covers(session.day) for s in spans):
        return COVERED_EMPTY
    if answers is not None and answers.covers(session):
        return NO_TRADES
    return None


def session_tallies(
    segments: Mapping[str, Sequence[Segment]],
    sessions: Sequence[Session],
    spans_5m: Mapping[tuple[str, str], Sequence[EmptySpan]],
    answers: Mapping[tuple[str, str], Answers],
) -> dict[TallyKey, NameYearTally]:
    """Sessions per (symbol, year, era), each session a zero-bar class would cover (inside an
    empty-history span or a complete ask) counted as that class until its bars stream in."""
    days = [x.day for x in sessions]
    tallies: dict[TallyKey, NameYearTally] = defaultdict(NameYearTally)
    for symbol, name_segments in segments.items():
        for seg in name_segments:
            last = seg.hi - timedelta(days=1)
            for year in range(seg.lo.year, last.year + 1):
                lo = max(seg.lo, date(year, 1, 1))
                hi = min(last, date(year, 12, 31))
                n = _sessions_in(days, lo, hi)
                if n:
                    tallies[(symbol, year, seg.era)].sessions += n
            spans = spans_5m.get((symbol, seg.vendor), ())
            vendor_answers = answers.get((symbol, seg.era))
            if not spans and vendor_answers is None:
                continue
            # Only sessions between the first and last evidence date can be covered.
            lo = min(
                [s.verified_from for s in spans]
                + ([vendor_answers.starts[0].date()] if vendor_answers else [])
            )
            hi = max(
                [s.empty_through for s in spans]
                + ([vendor_answers.ends[-1].date()] if vendor_answers else [])
            )
            for session in sessions[
                bisect.bisect_left(days, max(seg.lo, lo)) : bisect.bisect_left(
                    days, min(seg.hi, hi + timedelta(days=1))
                )
            ]:
                kind = _zero_bar_class(session, spans, vendor_answers)
                if kind is not None:
                    tally = tallies[(symbol, session.day.year, seg.era)]
                    setattr(tally, kind, getattr(tally, kind) + 1)
    return dict(tallies)


def record_session_bars(
    tallies: Mapping[TallyKey, NameYearTally],
    era: str,
    vendor: str,
    rows: Iterable[tuple[str, date, int]],
    sessions_by_day: Mapping[date, Session],
    spans_5m: Mapping[tuple[str, str], Sequence[EmptySpan]],
    answers: Mapping[tuple[str, str], Answers],
    fraction: float,
    day_files: Mapping[tuple[str, str], Answers] | None = None,
) -> None:
    """Fold one (vendor, kind)'s (symbol, session day, in-session bar count) rows into the
    tallies, replacing the zero-bar class the session was pre-counted under. `day_files` (the
    Massive day-file answers) answer a session with bars only: they never took part in the
    zero-bar pre-count, so they are not subtracted from it."""
    day_files = day_files or {}
    for symbol, day, bars in rows:
        tally = tallies[(symbol, day.year, era)]
        session = sessions_by_day[day]
        spans = spans_5m.get((symbol, vendor), ())
        vendor_answers = answers.get((symbol, era))
        assumed = _zero_bar_class(session, spans, vendor_answers)
        if assumed is not None:
            setattr(tally, assumed, getattr(tally, assumed) - 1)
        files = day_files.get((symbol, era))
        asked = vendor_answers is not None and vendor_answers.covers(session)
        filed = files is not None and files.covers(session)
        kind = classify_session(
            bars,
            session.expected_slots,
            fraction,
            any(s.covers(day) for s in spans),
            asked or filed,
        )
        if kind == ANSWER_COMPLETE and filed and not asked:
            if day >= DAY_FILE_MEASURED_FROM:
                tally.day_file_measured += 1
            else:
                tally.day_file_assumed += 1
        setattr(tally, kind, getattr(tally, kind) + 1)


# ---------------------------------------------------------------------------
# Evaluate (pure)
# ---------------------------------------------------------------------------


def evaluate(
    tallies: Mapping[TallyKey, NameYearTally],
    universe: Sequence[str],
    starts: Mapping[str, date],
    holds: Mapping[str, tuple[EmptySpan, ...]],
    pre_calendar: Mapping[str, int],
    apr: CorpusRerunApr,
    *,
    horizon: datetime,
    calendar_key: str,
    first_session: date,
    era_start: date,
    pre_keys: frozenset[TallyKey],
    scopes: Mapping[str, NameScope],
    scope: str,
) -> DataGateResult:
    """Judge the tallies of the judged name-years (see the module docstring for the scope). A name
    without a start, sessions or 1d sessions refuses unless held; a name-year fails when its
    1d-missing share of sessions passes its APR tolerance and the residual constant (a share in
    between is a disclosed residual), or, under scope `all` and in a `tier_5m`
    year, its 5m-uncovered share does (a name whose only era is `ONE_D_ONLY_ERA` has no 5m term).
    A failing name-year named in `apr.held_name_years` is held, not failed. On a pass the result
    carries the survivorship caveat with its counts.
    """
    if scope not in DATA_GATE_SCOPES:
        raise ValueError(f"data gate scope {scope!r} is not one of {DATA_GATE_SCOPES}")
    tallies = {k: t for k, t in tallies.items() if k[0] in scopes and k[1] in scopes[k[0]].years_1d}
    by_name: dict[str, dict[TallyKey, NameYearTally]] = defaultdict(dict)
    for key, tally in tallies.items():
        by_name[key[0]][key] = tally

    without_start = sorted(s for s in universe if s not in starts)
    before_start = sorted(
        s for s in universe if s in starts and s in scopes and starts[s] > scopes[s].last
    )
    zero_sessions = sorted(
        s for s in universe if s in starts and not by_name.get(s) and s not in before_start
    )
    zero_1d = sorted(
        s for s in universe if by_name.get(s) and not any(t.with_1d for t in by_name[s].values())
    )
    refused_or_held = set(without_start) | set(zero_sessions) | set(zero_1d)
    held = {s: holds[s] for s in sorted(refused_or_held) if s in holds}
    listed = {h.symbol: h.evidence for h in apr.held_names}
    held_by_list = {s: listed[s] for s in sorted(set(without_start) - set(held)) if s in listed}
    refused = refused_or_held - set(held) - set(held_by_list)

    tol_5m = apr.max_missing_session_fraction
    tol_1d = apr.max_missing_1d_session_fraction
    eras: dict[str, EraCounts] = defaultdict(EraCounts)
    held_evidence = {(h.symbol, h.year): h.evidence for h in apr.held_name_years}
    failing: list[FailingNameYear] = []
    not_gating: list[FailingNameYear] = []
    residual: list[FailingNameYear] = []
    held_failing: list[HeldNameYear] = []
    for symbol in sorted(set(by_name) - refused_or_held):
        years_5m = scopes[symbol].years_5m
        name_eras: dict[str, NameYearTally] = defaultdict(NameYearTally)
        years: dict[int, list[tuple[str, NameYearTally]]] = defaultdict(list)
        for (_, year, era), t in by_name[symbol].items():
            years[year].append((era, t))
            if era == ONE_D_ONLY_ERA or year in years_5m:
                name_eras[era].add(t)
        for era, t in name_eras.items():
            counts = eras[era]
            counts.names += 1
            if era == ONE_D_ONLY_ERA:  # 1d term only: no 5m depth to classify
                counts.sessions += t.sessions
                counts.sessions_with_1d += t.with_1d
                continue
            counts.names_at_depth_by_bars += t.uncovered_by_bars <= tol_5m * t.sessions
            if t.uncovered <= tol_5m * t.sessions:
                counts.names_at_depth += 1
            elif t.bar_complete + t.answer_complete == 0:
                counts.names_none += 1
            else:
                counts.names_partial += 1
            counts.sessions += t.sessions
            counts.sessions_with_1d += t.with_1d
            counts.bar_complete += t.bar_complete
            counts.answer_complete += t.answer_complete
            counts.no_trades += t.no_trades
            counts.covered_empty += t.covered_empty
            counts.partial_sessions += t.partial
            counts.missing_sessions += t.missing
            counts.day_file_answer_measured += t.day_file_measured
            counts.day_file_answer_assumed += t.day_file_assumed
        for year, parts in sorted(years.items()):
            sessions = sum(t.sessions for _, t in parts)
            missing_1d = sessions - sum(t.with_1d for _, t in parts)
            partial = sum(t.partial for era, t in parts if era != ONE_D_ONLY_ERA)
            missing = sum(t.missing for era, t in parts if era != ONE_D_ONLY_ERA)
            over_1d = missing_1d > tol_1d * sessions
            fails_1d = over_1d and missing_1d > RESIDUAL_1D_MISSING_FRACTION * sessions
            fails_5m = year in years_5m and partial + missing > tol_5m * sessions
            fails = fails_1d or (fails_5m and scope == SCOPE_ALL)
            entry = FailingNameYear(symbol, year, sessions, missing_1d, partial, missing)
            held_by = held_evidence.get((symbol, year))
            if fails and held_by is not None:
                held_failing.append(HeldNameYear(*dataclasses.astuple(entry), held_by))
                fails = False
            for era, _ in parts:
                if era == ONE_D_ONLY_ERA or year in years_5m:  # era rows count what they judge
                    eras[era].name_years += 1
                    eras[era].failing_name_years += fails
            if fails:
                failing.append(entry)
            elif fails_5m and scope != SCOPE_ALL:
                not_gating.append(entry)
            if over_1d and not fails_1d:
                residual.append(entry)

    ok = not refused and not failing
    pre_calendar_nonzero = {s: n for s, n in sorted(pre_calendar.items()) if n}
    return DataGateResult(
        ok=ok,
        horizon=horizon,
        calendar_key=calendar_key,
        calendar_first_session=first_session,
        alpaca_5m_era_start=era_start,
        thresholds={
            "max_missing_session_fraction": tol_5m,
            "max_missing_1d_session_fraction": tol_1d,
            "residual_1d_missing_fraction": RESIDUAL_1D_MISSING_FRACTION,
            "min_session_bar_fraction": apr.min_session_bar_fraction,
        },
        names_checked=len(universe),
        eras=dict(sorted(eras.items())),
        names_without_proven_start=tuple(without_start),
        names_with_zero_sessions=tuple(zero_sessions),
        names_member_before_proven_start=tuple(before_start),
        names_with_zero_1d_sessions=tuple(zero_1d),
        held_names=held,
        failing_name_years=tuple(failing),
        failing_5m_not_gating=tuple(not_gating),
        residual_1d_name_years=tuple(residual),
        held_name_years=tuple(held_failing),
        held_names_by_list=held_by_list,
        scope=scope,
        pre_calendar_1d_sessions=pre_calendar_nonzero,
        pre_calendar_1d_sessions_total=sum(pre_calendar_nonzero.values()),
        caveat=(
            _survivorship_caveat(
                {
                    k: t
                    for k, t in tallies.items()
                    if k[0] not in refused_or_held and k[1] in scopes[k[0]].years_5m
                },
                pre_keys,
            )
            if ok
            else None
        ),
    )


def _survivorship_caveat(
    tallies: Mapping[TallyKey, NameYearTally], pre_keys: frozenset[TallyKey]
) -> dict[str, Any]:
    """The caveat over the sessions served before the Alpaca era, whatever (vendor, kind) the 5m
    policy in force names there (`pre_keys`, from the policy's segments)."""
    per_name: dict[str, NameYearTally] = defaultdict(NameYearTally)
    for key, t in tallies.items():
        if key in pre_keys:
            per_name[key[0]].add(t)
    return {
        "code": SURVIVORSHIP_CAVEAT_CODE,
        "source": SURVIVORSHIP_CAVEAT_SOURCE,
        "text": SURVIVORSHIP_CAVEAT_TEXT,
        "counts": {
            "names_with_1d_before_alpaca_era": len(per_name),
            "names_pre_era_all_5m": sum(t.bar_complete == t.sessions for t in per_name.values()),
            "names_pre_era_partly_empty_history": sum(
                t.covered_empty > 0 for t in per_name.values()
            ),
            "pre_era_sessions_by_5m": sum(t.bar_complete for t in per_name.values()),
            "pre_era_sessions_by_completed_answer": sum(
                t.answer_complete + t.no_trades for t in per_name.values()
            ),
            "pre_era_sessions_by_empty_history": sum(t.covered_empty for t in per_name.values()),
        },
    }


# ---------------------------------------------------------------------------
# Fetch layer (set-based SQL, reads only)
# ---------------------------------------------------------------------------

_POLICY_SQL = """
SELECT timeframe, symbol, valid_from, valid_to, ingress_mode, primary_source, fallback_source
FROM bar_source_policy_current WHERE timeframe = %s
"""

_EMPTY_SPANS_SQL = """
SELECT symbol, timeframe, provider, (empty_from AT TIME ZONE 'UTC')::date,
       (verified_from AT TIME ZONE 'UTC')::date, (empty_through AT TIME ZONE 'UTC')::date
FROM ohlcv_empty_history WHERE timeframe = %s
"""

# Sessions of each name's segments that hold a tradeable 1d bar (1d bars stamp 00:00 UTC).
_1D_COUNTS_SQL = """
WITH seg AS (
    SELECT * FROM unnest(%(symbols)s::text[], %(los)s::date[], %(his)s::date[], %(eras)s::text[])
        AS g(symbol, lo, hi, era)
), cal AS (SELECT unnest(%(days)s::date[]) AS day),
bar AS (
    SELECT DISTINCT symbol, ("timestamp" AT TIME ZONE 'UTC')::date AS day
    FROM market_data_ohlcv_tradeable
    WHERE timeframe = %(tf)s AND symbol = ANY(%(names)s) AND "timestamp" < %(horizon)s
)
SELECT g.symbol, extract(year FROM b.day)::int, g.era, count(*)::int
FROM bar b JOIN cal c ON c.day = b.day
JOIN seg g ON g.symbol = b.symbol AND b.day >= g.lo AND b.day < g.hi
GROUP BY 1, 2, 3
"""

_MEMBERSHIP_SQL = """
SELECT symbol, extract(year FROM as_of)::int, bool_or(tier_5m), min(as_of), max(as_of)
FROM universe_membership GROUP BY 1, 2
"""

_MEMBER_MONTHS_SQL = """
SELECT symbol, count(*)::int, bool_or(tier_5m) FROM universe_membership GROUP BY 1
"""

_PRE_CALENDAR_SQL = """
SELECT symbol, count(DISTINCT ("timestamp" AT TIME ZONE 'UTC')::date)::int
FROM market_data_ohlcv_tradeable
WHERE timeframe = %(tf)s AND symbol = ANY(%(names)s) AND "timestamp" < %(first)s
GROUP BY 1
"""

# In-session 5m bars of one (vendor, kind) per (symbol, session) over each name's segments of it.
_5M_SESSION_BARS_SQL = """
WITH seg AS (
    SELECT * FROM unnest(%(symbols)s::text[], %(los)s::date[], %(his)s::date[])
        AS g(symbol, lo, hi)
), cal AS (
    SELECT * FROM unnest(%(days)s::date[], %(opens)s::timestamptz[], %(closes)s::timestamptz[])
        AS c(day, open_ts, close_ts)
)
SELECT r.symbol, c.day, count(*)::int
FROM ohlcv_raw r
JOIN cal c ON c.day = (r."timestamp" AT TIME ZONE 'UTC')::date
          AND r."timestamp" >= c.open_ts AND r."timestamp" < c.close_ts
JOIN seg g ON g.symbol = r.symbol AND c.day >= g.lo AND c.day < g.hi
WHERE r.timeframe = %(tf)s AND r.vendor = %(vendor)s AND r.kind = %(kind)s
  AND r.symbol = ANY(%(names)s) AND r."timestamp" >= %(ts_lo)s AND r."timestamp" < %(ts_hi)s
GROUP BY r.symbol, c.day
"""


# The complete asks of one coverage evidence triple, from ohlcv_ask_current (migration 581): one
# row per ask with the asked window [ask_start, ask_end), its bars over every page, and complete
# (a terminal page, no page missing, no failed or timeout page).
_COMPLETED_ASKS_SQL = """
SELECT symbol, ask_start, ask_end, n_bars
FROM ohlcv_ask_current
WHERE complete AND NOT has_partial
  AND timeframe = %(tf)s AND source = %(source)s AND route = %(route)s
  AND what_to_show = %(what)s AND symbol = ANY(%(names)s) AND ask_start < %(horizon)s
"""


def fetch_answers(
    conn: Any, pairs: Iterable[tuple[str, str]], names: Sequence[str], horizon: datetime
) -> dict[tuple[str, str], Answers]:
    """The completed 5m answers per (symbol, era) of each pair's coverage evidence triple."""
    evidence = {source: (source, route, what) for source, route, what in COVERAGE_EVIDENCE}
    answers: dict[tuple[str, str], Answers] = {}
    with conn.cursor() as cur:
        for vendor, kind in pairs:
            if vendor not in evidence:
                continue
            source, route, what = evidence[vendor]
            era = era_label(vendor, kind)
            for chunk in _name_chunks(names):
                cur.execute(
                    _COMPLETED_ASKS_SQL,
                    {
                        "tf": TF_5M,
                        "source": source,
                        "route": route,
                        "what": what,
                        "names": chunk,
                        "horizon": horizon,
                    },
                )
                asks = (CompletedAsk(*row) for row in cur.fetchall())
                for symbol, found in merge_answers(asks).items():
                    answers[(symbol, era)] = found
    return answers


# The (symbol, first_bar, last_bar) of every Massive 5m load row that reaches into the rule's span
# (day_file_answers says why the row's span answers what its lineage's file list does). Also read
# by the intraday slot_coverage audit (services/bar_integrity_intraday, todo 770).
DAY_FILE_SQL = """
SELECT l.symbol, l.first_bar, l.last_bar
FROM ohlcv_load l
WHERE l.timeframe = %(tf)s AND l.source = %(vendor)s AND l.outcome = 'applied'
  AND l.symbol = ANY(%(names)s)
  AND l.first_bar IS NOT NULL AND l.last_bar >= %(start)s AND l.first_bar < %(horizon)s
"""


def fetch_day_file_answers(
    conn: Any,
    pairs: Iterable[tuple[str, str]],
    names: Sequence[str],
    sessions_by_day: Mapping[date, Session],
    horizon: datetime,
) -> dict[tuple[str, str], Answers]:
    """The Massive day-file answers per (symbol, era) for each Massive 5m pair (none otherwise)."""
    eras = [era_label(v, k) for v, k in pairs if v == DAY_FILE_VENDOR]
    if not eras:
        return {}
    rows = fetch_day_file_rows(conn, names, horizon)
    found = day_file_answers(rows, sessions_by_day, DAY_FILE_ANSWER_START, horizon.date())
    return {(symbol, era): a for symbol, a in found.items() for era in eras}


def fetch_day_file_rows(
    conn: Any, names: Sequence[str], horizon: datetime
) -> list[tuple[str, date, date]]:
    """(symbol, first_bar, last_bar) of the names' Massive 5m load rows that reach from
    `DAY_FILE_ANSWER_START` to before the horizon."""
    rows: list[tuple[str, date, date]] = []
    with conn.cursor() as cur:
        for chunk in _name_chunks(names):
            cur.execute(
                DAY_FILE_SQL,
                {
                    "tf": TF_5M,
                    "vendor": DAY_FILE_VENDOR,
                    "names": chunk,
                    "start": DAY_FILE_ANSWER_START,
                    "horizon": horizon,
                },
            )
            rows.extend(cur.fetchall())
    return rows


def fetch_membership(conn: Any) -> dict[str, NameScope]:
    """The judged years and membership span of every name in `universe_membership`."""
    with conn.cursor() as cur:
        cur.execute(_MEMBERSHIP_SQL)
        return name_scopes(cur.fetchall())


def fetch_member_months(conn: Any) -> dict[str, tuple[int, bool]]:
    """Per name in `universe_membership`: its member-months (one row per month-end) and whether
    it was ever in the 5m tier. Reads only."""
    with conn.cursor() as cur:
        cur.execute(_MEMBER_MONTHS_SQL)
        return {symbol: (int(n), bool(tier)) for symbol, n, tier in cur.fetchall()}


def proven_start_disclosure(
    names_before_start: Iterable[str], member_months: Mapping[str, tuple[int, bool]]
) -> dict[str, int]:
    """The owner disclosure of ledger 2026-11-21b: the names whose proven start lies after their
    last membership month (the gate's `names_member_before_proven_start`), so the compute starts
    them past the months they were members, with their member-months and the share of all
    member-months. A name with no membership row is not counted (the gate never lists one)."""
    names = [s for s in names_before_start if s in member_months]
    return {
        "names": len(names),
        "names_in_5m_tier": sum(member_months[s][1] for s in names),
        "member_months": sum(member_months[s][0] for s in names),
        "member_months_total": sum(n for n, _ in member_months.values()),
    }


def fetch_policy(conn: Any, timeframe: str) -> list[PolicyRow]:
    with conn.cursor() as cur:
        cur.execute(_POLICY_SQL, (timeframe,))
        return [PolicyRow(*row) for row in cur.fetchall()]


def fetch_empty_spans(conn: Any, timeframe: str) -> dict[tuple[str, str], tuple[EmptySpan, ...]]:
    spans: dict[tuple[str, str], list[EmptySpan]] = defaultdict(list)
    with conn.cursor() as cur:
        cur.execute(_EMPTY_SPANS_SQL, (timeframe,))
        for row in cur.fetchall():
            span = EmptySpan(*row)
            spans[(span.symbol, span.provider)].append(span)
    return {key: tuple(value) for key, value in spans.items()}


def _segment_arrays(segments: Mapping[str, Sequence[Segment]]) -> dict[str, list[Any]]:
    flat = [(s, seg) for s, segs in segments.items() for seg in segs]
    return {
        "symbols": [s for s, _ in flat],
        "los": [seg.lo for _, seg in flat],
        "his": [seg.hi for _, seg in flat],
        "eras": [seg.era for _, seg in flat],
    }


def fetch_1d_counts(
    conn: Any, segments: Mapping[str, Sequence[Segment]], days: Sequence[date], horizon: datetime
) -> dict[TallyKey, int]:
    counts: dict[TallyKey, int] = {}
    with conn.cursor() as cur:
        for chunk in _name_chunks(sorted(segments)):
            cur.execute(
                _1D_COUNTS_SQL,
                {
                    **_segment_arrays({s: segments[s] for s in chunk}),
                    "days": list(days),
                    "tf": TF_1D,
                    "names": chunk,
                    "horizon": horizon,
                },
            )
            counts.update({(s, y, e): n for s, y, e, n in cur.fetchall()})
    return counts


def fetch_pre_calendar_1d(conn: Any, names: Sequence[str], first_session: date) -> dict[str, int]:
    """Tradeable 1d sessions before the calendar's first session, per name, from the start of its
    series: every proven start is at or after the first session (the 1d verdict judges from it),
    so counting from the start would report none of these bars."""
    first = datetime.combine(first_session, datetime.min.time(), tzinfo=UTC)
    counts: dict[str, int] = {}
    with conn.cursor() as cur:
        for chunk in _name_chunks(names):
            cur.execute(_PRE_CALENDAR_SQL, {"names": chunk, "tf": TF_1D, "first": first})
            counts.update(cur.fetchall())
    return counts


def iter_5m_session_bars(
    conn: Any,
    vendor: str,
    kind: str,
    segments: Mapping[str, Sequence[Segment]],
    sessions: Sequence[Session],
) -> Iterator[tuple[str, date, int]]:
    """(symbol, session day, in-session bar count) for every session of the names' segments of
    (vendor, kind) that holds any bar of it; streamed, never one corpus frame. `kind` is the
    canonical label of the segment (era); ohlcv_raw stores Massive 5m under its own raw kind
    (`sip_flat_agg`), so the query translates it (never `r.kind` = the canonical kind)."""
    pair_segments = {
        s: [seg for seg in segs if (seg.vendor, seg.kind) == (vendor, kind)]
        for s, segs in segments.items()
    }
    pair_segments = {s: segs for s, segs in pair_segments.items() if segs}
    if not pair_segments:
        return
    for chunk in _name_chunks(sorted(pair_segments)):
        arrays = _segment_arrays({s: pair_segments[s] for s in chunk})
        del arrays["eras"]
        lo, hi = min(arrays["los"]), max(arrays["his"])
        in_range = [x for x in sessions if lo <= x.day < hi]
        with conn.cursor() as cur:
            yield from cur.stream(
                _5M_SESSION_BARS_SQL,
                {
                    **arrays,
                    "days": [x.day for x in in_range],
                    "opens": [x.open for x in in_range],
                    "closes": [x.close for x in in_range],
                    "tf": TF_5M,
                    "vendor": vendor,
                    "kind": raw_kind_for_canonical(vendor, kind, TF_5M),
                    "names": chunk,
                    "ts_lo": datetime.combine(lo, datetime.min.time(), tzinfo=UTC),
                    "ts_hi": datetime.combine(hi, datetime.min.time(), tzinfo=UTC),
                },
            )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run_data_gate(
    conn: Any,
    settings: Settings,
    apr: CorpusRerunApr,
    *,
    scope: str,
    horizon: datetime | None = None,
    calendar: MarketCalendar | None = None,
) -> DataGateResult:
    """Measure the corpus universe (universe_membership; the rebuild's own) against the 584 rule,
    over the name-years the compute reads, under `scope` (`1d` or `all`). Reads only."""
    if scope not in DATA_GATE_SCOPES:
        raise ValueError(f"data gate scope {scope!r} is not one of {DATA_GATE_SCOPES}")
    started = time.monotonic()
    horizon = horizon or default_data_horizon()
    if horizon.tzinfo is None:
        raise ValueError("run_data_gate: horizon must be tz-aware")
    calendar = calendar or get_market_calendar()
    universe = filter_etf_contracts(corpus_universe(conn), None)
    intraday = {c.symbol for c in filter_etf_contracts(corpus_universe(conn, intraday=True), None)}
    key = resolve_calendar_key(universe, calendar)
    names = sorted({c.symbol for c in universe})
    starts = {s: ts.date() for s, ts in proven_starts(conn, names).items()}
    scopes = fetch_membership(conn)

    first = calendar.first_session(key)
    sessions = calendar_sessions(calendar, key, horizon)
    days = [x.day for x in sessions]
    end = days[-1] + timedelta(days=1) if days else first
    rows_5m, rows_1d = fetch_policy(conn, TF_5M), fetch_policy(conn, TF_1D)
    era_start = alpaca_5m_era_start(rows_5m)
    segments = clip_segments(
        {
            s: (
                five_minute_segments(rows_5m, s, max(start, first), end, era_start)
                if s in intraday
                else one_d_only_segments(max(start, first), end)
            )
            for s, start in starts.items()
            if max(start, first) < end
        },
        scopes,
    )
    spans_5m, spans_1d = fetch_empty_spans(conn, TF_5M), fetch_empty_spans(conn, TF_1D)

    pairs = sorted(
        {
            (seg.vendor, seg.kind)
            for segs in segments.values()
            for seg in segs
            if seg.era != ONE_D_ONLY_ERA
        }
    )
    sessions_by_day = {x.day: x for x in sessions}
    answers = fetch_answers(conn, pairs, sorted(intraday & set(names)), horizon)
    day_files = fetch_day_file_answers(
        conn, pairs, sorted(intraday & set(names)), sessions_by_day, horizon
    )
    clash = sorted(set(answers) & set(day_files))
    if clash:  # Massive has no ask evidence; a clash means the evidence table changed
        raise ValueError(f"both ask and day-file answers for {clash[:5]}: merge them first")
    # Day files answer only sessions with bars: they never enter the zero-bar assumption, so a
    # listed day with no tradeable bar (quarantined or filtered) stays missing.
    tallies = session_tallies(segments, sessions, spans_5m, answers)
    for tally_key, n in fetch_1d_counts(conn, segments, days, horizon).items():
        tallies[tally_key].with_1d = n
    for vendor, kind in pairs:
        rows = iter_5m_session_bars(conn, vendor, kind, segments, sessions)
        record_session_bars(
            tallies,
            era_label(vendor, kind),
            vendor,
            rows,
            sessions_by_day,
            spans_5m,
            answers,
            apr.min_session_bar_fraction,
            day_files,
        )

    holds = {
        s: spans
        for s in names
        if any(k[0] == s for k in spans_1d) and (spans := hold_spans(rows_1d, s, days, spans_1d))
    }
    pre_calendar = fetch_pre_calendar_1d(conn, names, first)
    result = evaluate(
        tallies,
        names,
        starts,
        holds,
        pre_calendar,
        apr,
        horizon=horizon,
        calendar_key=key,
        first_session=first,
        era_start=era_start,
        pre_keys=pre_era_keys(segments, era_start),
        scopes=scopes,
        scope=scope,
    )
    result = replace(result, intraday_names=len(intraday & set(starts)))
    _logger.info(
        "corpus_rerun_data_gate.measured",
        ok=result.ok,
        names=result.names_checked,
        intraday_names=result.intraday_names,
        scope=scope,
        failing_name_years=len(result.failing_name_years),
        failing_5m_not_gating=len(result.failing_5m_not_gating),
        day_file_answer_measured=sum(c.day_file_answer_measured for c in result.eras.values()),
        day_file_answer_assumed=sum(c.day_file_answer_assumed for c in result.eras.values()),
        refused=len(result.names_without_proven_start)
        + len(result.names_with_zero_sessions)
        + len(result.names_with_zero_1d_sessions)
        - len(result.held_names)
        - len(result.held_names_by_list),
        seconds=round(time.monotonic() - started, 1),
    )
    return result

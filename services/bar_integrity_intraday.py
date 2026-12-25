"""The intraday verdict core of the D7 audit (plan 185-40, data layer integrity design sections 5
and 6): a name's intraday inputs, read the way bar_derivation reads them, and the pure judgement
of its slot_coverage, digest_fresh, grid_recompute, stray_vendor_rows and split_horizon_fresh
verdicts. services/bar_reconciliation_audit.py loops the names, renders the verdicts as
integrity_monitor rows and judges coverage_cache under the fetcher lock (todo 702 split this out).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from time import perf_counter
from typing import Any, NamedTuple

import numpy as np

from services.bar_derivation import (
    _SELECT_5M_FLAGS_SQL,
    _SELECT_CURRENT_GRID_DIGESTS_SQL,
    _SESSION_MARGIN_DAYS,
    _derive_for_tf,
    _month_digest_rows,
)
from services.corpus_rerun_data_gate import (
    _DAY_FILE_SQL,
    DAY_FILE_ANSWER_START,
    DAY_FILE_VENDOR,
    Session,
    day_file_answers,
)
from src.config.apr_read import read_apr_value_async
from src.intelligence.bars.digest import EMPTY_INPUT_DIGEST, month_ranges
from src.intelligence.bars.gap_plan import (
    ANSWERED_OUTCOMES,
    COVERAGE_EVIDENCE,
    LOAD_COVERAGE_DESTINATIONS,
    LOAD_COVERAGE_OUTCOMES,
    LOAD_COVERAGE_SOURCES,
    AnsweredWindows,
    live_partials,
    load_range_windows,
)
from src.intelligence.bars.integrity_checks import (
    CHECK_GRID_RECOMPUTE,
    CHECK_SPLIT_HORIZON_FRESH,
    answered_slots,
    grid_recompute_findings,
    routed_horizon_stale,
    routed_seam_breaks,
    slot_coverage_by_year,
    split_horizon_stale,
)
from src.intelligence.bars.session_grid import GridBars
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.sources import GRID_SOURCE_TF, GRID_TIMEFRAMES
from src.intelligence.bars.split_rescale import (
    SplitFactor,
    split_inputs_5m,
    split_row,
    splits_known_at,
)
from src.intelligence.bars.ticker_entity_map_pit import MASSIVE_ARCHIVE_START
from src.intelligence.bars.vendor_kind import (
    DERIVED_PAIR,
    KIND_MASSIVE_CANONICAL,
    VENDOR_MASSIVE,
    raw_kind_for_canonical,
)
from src.intelligence.bars.write_contract import BarValues

# Same shape as services/bar_auditor.py's answered-window reader: a `bars` answer covers
# its window only when a stored row corroborates it (a lost insert never looks covered). The
# (source, route, what_to_show) triples are IBKR's SMART TRADES and the Alpaca nightly's SIP
# 5Min (todo 567: one definition of answered with the fetcher's planner; the triples zip in
# unnest, never the cross product, and a foreign vendor's rows never count). partial_bars
# rides along so a slot an answer served incomplete stays missing (gap_plan.live_partials,
# migration 479 finding 5), and a request whose own load the contract refused is no answer,
# the planner's rule (third review of plan 191-07, finding 3). The corroboration table is
# market_data_ohlcv, not the planner's ohlcv_raw, on purpose: the audit judges the canonical
# grid a slot landed in, the planner plans the vendor's own raw fetch.
_ANSWERED_5M_SQL = """
SELECT r.window_start, r.window_end, r.partial_bars, r.answered_at
FROM ohlcv_request r
WHERE r.symbol = $1 AND r.timeframe = $2
  AND (r.source, r.route, r.what_to_show)
    IN (SELECT * FROM unnest($3::text[], $4::text[], $5::text[]))
  AND r.outcome = ANY($6::text[]) AND r.window_start IS NOT NULL
  AND (
    r.outcome = 'no_data'
    OR EXISTS (
      SELECT 1 FROM market_data_ohlcv m
      WHERE m.symbol = r.symbol AND m.timeframe = r.timeframe
        AND m.timestamp >= r.window_start AND m.timestamp < r.window_end
    )
  )
  AND NOT EXISTS (
    SELECT 1 FROM ohlcv_load l
    WHERE l.symbol = r.symbol AND l.timeframe = r.timeframe AND l.source = r.source
      AND l.outcome = 'refused' AND l.loaded_at >= r.answered_at
      AND l.loaded_at <= r.answered_at + make_interval(secs => $7)
      AND NOT EXISTS (
        SELECT 1 FROM ohlcv_request q
        WHERE q.symbol = r.symbol AND q.timeframe = r.timeframe AND q.source = r.source
          AND q.answered_at > r.answered_at AND q.answered_at <= l.loaded_at
      )
  )
"""
# Applied vendor loads of the series: the requested day range of a successful Alpaca load answers
# every slot in it, a no-trade slot included (SIP serves a bar only for a slot with a trade).
# Two nightly test loads (SPY and AAPL, 2026-10-21..26) wrote iex_rth rows; each has a sip_rth twin
# for the identical range, and filtering them out of the SQL costs a scan of the 340-partition raw
# table per name (planning alone is 1.7 s), so they are not filtered.
_LOADED_RANGES_SQL = """
SELECT l.requested_start, l.requested_end
FROM ohlcv_load l
WHERE l.symbol = $1 AND l.timeframe = $2 AND l.source = ANY($3::text[])
  AND l.outcome = ANY($4::text[]) AND l.destination = ANY($5::text[])
"""
# Stored 5m stamps that hold an answer: real bars and zero-volume provider bars alike (the
# retired placeholder class is gone with the pair columns; plan 191-13). Raw table
# (allow-listed): the tradeable view hides zero volume.
_RAW_5M_SLOTS_SQL = """
SELECT "timestamp" FROM market_data_ohlcv
WHERE symbol = $1 AND timeframe = '5m'
"""
# The stored canonical 15m/1h rows of a name (raw table, allow-listed: grid_recompute reads every
# row the table holds, a stray vendor row included, so an identity difference is a finding). The
# months are UTC month starts as naive timestamps, NULL for every month (digest_scope's scope).
_STORED_GRID_SQL = """
SELECT timeframe, "timestamp", open, high, low, close, volume, vendor, kind
FROM market_data_ohlcv
WHERE symbol = $1 AND timeframe = ANY($2::text[])
  AND ($3::timestamp[] IS NULL OR EXISTS (
       SELECT 1 FROM unnest($3::timestamp[]) AS m
       WHERE "timestamp" >= m AT TIME ZONE 'UTC'
         AND "timestamp" < (m + interval '1 month') AT TIME ZONE 'UTC'))
"""
# The name's last canonical 1d bar: the independent evidence a name's 5m series is judged to end by
# (todo 770 ruling 2). The tradeable view is the canonical table without placeholder bars.
_LAST_1D_BAR_SQL = """
SELECT "timestamp" FROM market_data_ohlcv_tradeable
WHERE symbol = $1 AND timeframe = '1d' ORDER BY "timestamp" DESC LIMIT 1
"""
# The two reads behind the data gate's Massive day-file answer (ledger 2026-12-03d), applied to the
# slots of a session (todo 770): the sessions holding a traded canonical bar of that vendor, and the
# gate's own load-row query bound to asyncpg placeholders.
_TRADED_DAYS_SQL = """
SELECT DISTINCT ("timestamp" AT TIME ZONE 'UTC')::date AS day FROM market_data_ohlcv_tradeable
WHERE symbol = $1 AND timeframe = '5m' AND vendor = $2
"""
_DAY_FILE_RANGES_SQL = _DAY_FILE_SQL % {
    "tf": "$1",
    "vendor": "$2",
    "names": "$3::text[]",
    "start": "$4",
    "horizon": "$5",
}
_FIVE_MINUTES = timedelta(minutes=5)
CHECK_PARTIAL_SESSION_TAIL = "partial_session_tail"
# bar_derivation's tradeable 5m read plus the serving raw row's close and request id (the split
# horizon and route checks compare the canonical close with its raw close). The join key is the
# selection's own (vendor, kind, timestamp) raw row.
_MASSIVE_RAW_5M = raw_kind_for_canonical(VENDOR_MASSIVE, KIND_MASSIVE_CANONICAL, "5m")
_SELECT_5M_SQL = f"""
SELECT m."timestamp", m.open, m.high, m.low, m.close, m.volume, m.base, m.vendor, m.kind,
       r.close AS raw_close, r.request_id
FROM market_data_ohlcv_tradeable m
LEFT JOIN ohlcv_raw r
  ON r.symbol = m.symbol AND r.timeframe = m.timeframe
 AND r.vendor = m.vendor AND r."timestamp" = m."timestamp"
 AND r.kind = CASE WHEN m.kind = '{KIND_MASSIVE_CANONICAL}' THEN '{_MASSIVE_RAW_5M}' ELSE m.kind END
WHERE m.symbol = $1 AND m.timeframe = '5m'
ORDER BY m."timestamp"
"""
# Every split row of a name, as selection reads them (services/bar_selection.read_split_rows):
# split_horizon_fresh replays selection's rescale with the splits known at the run start.
_SELECT_SPLIT_ROWS_SQL = """
SELECT effective_date, factor, recorded_at, inferred_by, detail ? 'rows_file' AS rows_file,
       detail->'unadjusted_routes' AS routes, (to_jsonb(c) ->> 'ex_date')::date AS ex_date
FROM corporate_action_current c
WHERE symbol = $1 AND action_type IN ('split', 'reverse_split')
"""
_ROUTE_WINDOW_KEY = "infra.bars.split_event_route_window_sessions"
INTRADAY_DIGEST_TFS = (GRID_SOURCE_TF, *sorted(GRID_TIMEFRAMES))


def session_slots(
    sessions: Mapping[date, tuple[datetime, datetime]],
    minutes: int,
    start: datetime,
    end: datetime,
) -> list[datetime]:
    """Session-anchored slot starts in [start, end): open, open + minutes, ... before close.

    The derived 15m/1h grid's edges (D-15) and the 5m grid alike; half days and DST come
    from the session bounds."""
    interval = timedelta(minutes=minutes)
    slots: list[datetime] = []
    for _day, (open_dt, close_dt) in sorted(sessions.items()):
        slot = open_dt
        while slot < close_dt:
            if start <= slot < end:
                slots.append(slot)
            slot += interval
    return slots


def day_start(day: date) -> datetime:
    return datetime.combine(day, time.min, UTC)


@dataclass(frozen=True)
class FiveMinute:
    """A name's tradeable 5m bars with the rules of their non-quarantine flags, as
    bar_derivation reads them (quarantined bars are left out), whether each is ibkr-sourced and
    when its raw row was served (epoch seconds, NaN when unknown: the D7 freshness evidence)."""

    ts: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    rules: list[tuple[str, ...]]
    massive: np.ndarray  # bool per bar: a rescaled Massive bar (canonical kind sip_flat_adj)
    raw_close: np.ndarray  # the joined raw row's close, NaN when it has none
    massive_vendor: np.ndarray  # bool per bar: vendor massive, whatever its kind
    vendor: np.ndarray  # str per bar: the canonical row's vendor (route rescales, todo 625)
    kind: np.ndarray  # str per bar: the canonical row's kind
    request: np.ndarray  # per bar: the serving raw row's request id (None without one; todo 626)

    @classmethod
    def from_rows(
        cls, rows: Sequence[Mapping[str, Any]], flag_rows: Sequence[Mapping[str, Any]]
    ) -> FiveMinute:
        quarantined = {int(r["timestamp"].timestamp()) for r in flag_rows if r["quarantine"]}
        rules_by_ts: dict[int, set[str]] = defaultdict(set)
        for r in flag_rows:
            if not r["quarantine"]:
                rules_by_ts[int(r["timestamp"].timestamp())].add(r["rule"])
        kept = [r for r in rows if int(r["timestamp"].timestamp()) not in quarantined]
        ts = np.array([int(r["timestamp"].timestamp()) for r in kept], dtype=np.int64)

        def column(name: str) -> np.ndarray:
            return np.array([r[name] for r in kept], dtype=np.float64)

        return cls(
            ts,
            column("open"),
            column("high"),
            column("low"),
            column("close"),
            column("volume"),
            [tuple(sorted(rules_by_ts.get(int(t), ()))) for t in ts],
            np.array([r.get("kind") == KIND_MASSIVE_CANONICAL for r in kept], dtype=bool),
            np.array(
                [np.nan if r.get("raw_close") is None else r["raw_close"] for r in kept],
                dtype=np.float64,
            ),
            np.array([r["vendor"] == VENDOR_MASSIVE for r in kept], dtype=bool),
            np.array([r["vendor"] for r in kept], dtype=object),
            np.array([r.get("kind") for r in kept], dtype=object),
            np.array([r.get("request_id") for r in kept], dtype=object),
        )


@dataclass(frozen=True)
class IntradayInputs:
    """Everything the intraday verdicts read for one name; the loader fills it."""

    symbol: str
    five: FiveMinute
    stored_slots: Sequence[datetime]
    answered: AnsweredWindows
    # The stored canonical 15m/1h rows of the scoped months per timeframe (grid_recompute).
    stored_grid: Mapping[str, Mapping[datetime, BarValues]]
    current_digests: Mapping[str, Mapping[datetime, str]]
    scope: frozenset[datetime] | None
    stray: Mapping[str, int]
    # The recorded last session (listing_end_current); None while listed.
    listing_end: date | None = None
    # The date of the name's last canonical 1d bar; None when it has none. With no listing_end it
    # ends the judged span, and a 5m series that stops more than the grace before it fails.
    last_1d_bar: date | None = None
    # The market splits known at the run start (split_rescale.splits_known_at) and the splits a row
    # names a raw series unadjusted for (split_inputs_5m, by (vendor, kind)).
    splits: Sequence[SplitFactor] = ()
    routed: Mapping[tuple[str, str], Sequence[SplitFactor]] = field(default_factory=dict)
    # The (year, month) pairs the 5m tier covers (universe_membership tier_5m, shifted one month:
    # see slot_coverage_verdicts); None judges every month (a caller with no tier source).
    tier_months: frozenset[tuple[int, int]] | None = None
    # What the day-file answer reads: the sessions holding a traded canonical Massive 5m bar and
    # the name's applied Massive 5m load spans (symbol, first_bar, last_bar).
    day_file_vendor_days: frozenset[date] = frozenset()
    day_file_ranges: Sequence[tuple[str, date, date]] = ()


@dataclass(frozen=True)
class SlotCoveragePolicy:
    """The APR-backed values of slot_coverage beyond the coverage floor (migration 677): the
    sessions a name's 5m series may end before its last canonical 1d bar, the share of a session's
    expected slots below which a session counts as a partial-session tail, and the date from which
    a last 1d bar no longer shows that a name ended. The defaults mirror the seeds; the audit
    passes the APR values."""

    end_grace_sessions: int = 5
    partial_session_share: float = 0.25
    end_evidence_before: date = date(2026, 11, 13)


class IntradayVerdict(NamedTuple):
    timeframe: str
    check: str
    passed: bool
    metric: float | None
    threshold: float


async def answered_windows_5m(conn: Any, symbol: str, match_s: float) -> AnsweredWindows:
    """The 5m windows a vendor answered: IBKR SMART TRADES and Alpaca SIP 5Min request windows
    (a stored row corroborates a `bars` answer; a refused load is no answer) plus the requested
    range of every applied Alpaca load (a no-trade slot is an answer); one definition with the
    fetcher's planner (todo 567)."""
    sources, routes, whats = zip(*COVERAGE_EVIDENCE, strict=True)
    rows = list(
        await conn.fetch(
            _ANSWERED_5M_SQL,
            symbol,
            GRID_SOURCE_TF,
            list(sources),
            list(routes),
            list(whats),
            list(ANSWERED_OUTCOMES),
            match_s,
        )
    )
    windows = [(r[0], r[1]) for r in rows]
    loaded = await conn.fetch(
        _LOADED_RANGES_SQL,
        symbol,
        GRID_SOURCE_TF,
        list(LOAD_COVERAGE_SOURCES),
        list(LOAD_COVERAGE_OUTCOMES),
        list(LOAD_COVERAGE_DESTINATIONS),
    )
    windows += load_range_windows((r["requested_start"], r["requested_end"]) for r in loaded)
    return AnsweredWindows.from_rows(windows, partial=live_partials(rows))


class SessionCalendar:
    """NYSE sessions up to the audit's last completed one, built once and extended backwards only
    when a name starts earlier than anything seen so far."""

    def __init__(self, last: date) -> None:
        self._last = last + timedelta(days=_SESSION_MARGIN_DAYS)
        self._floor: date | None = None
        self._sessions: dict[date, tuple[datetime, datetime]] = {}

    def between(self, first: date, last: date) -> dict[date, tuple[datetime, datetime]]:
        first -= timedelta(days=_SESSION_MARGIN_DAYS)
        if self._floor is None or first < self._floor:
            self._floor = first - timedelta(days=365)
            self._sessions = nyse_sessions(self._floor, self._last)
        last += timedelta(days=_SESSION_MARGIN_DAYS)
        return {d: b for d, b in self._sessions.items() if first <= d <= last}


class ScopedGrids(NamedTuple):
    """The derivation of the scoped months, once: the 5m month digests, the derived 15m and 1h
    grids with their constituent rules, and the months actually checked."""

    five_digests: dict[datetime, str]
    grids: dict[str, tuple[GridBars, list[tuple[str, ...]]]]
    targets: frozenset[datetime]


def scoped_grids(
    five: FiveMinute,
    sessions: Mapping[date, tuple[datetime, datetime]],
    scope: frozenset[datetime] | None,
) -> ScopedGrids:
    """Derive 15m and 1h from the scoped months of the 5m bars by bar_derivation's own recipe.

    The checked months are the scope's months inside the 5m series' first-to-last range
    (all of them when scope is None). A month with no rows has no derived bar.
    """
    if not five.ts.size:
        return ScopedGrids({}, {}, frozenset())
    targets = frozenset(start for start, _ in month_ranges(five.ts))
    if scope is not None:
        targets &= scope
    if not targets:
        return ScopedGrids({}, {}, targets)
    months = five.ts.astype("datetime64[s]").astype("datetime64[M]")
    wanted = np.array([np.datetime64(f"{d.year:04d}-{d.month:02d}") for d in targets])
    rows = np.flatnonzero(np.isin(months, wanted))
    ts, o, h, lo, c, v = (
        a[rows] for a in (five.ts, five.open, five.high, five.low, five.close, five.volume)
    )
    rules = [five.rules[i] for i in rows]
    five_digests = {s: d for s, _, d, _ in _month_digest_rows(ts, o, h, lo, c, v, rules)}
    grids = {
        tf: _derive_for_tf(ts, o, h, lo, c, v, rules, dict(sessions), minutes)
        for tf, minutes in GRID_TIMEFRAMES.items()
    }
    return ScopedGrids(five_digests, grids, targets)


def scoped_digests(scoped: ScopedGrids) -> dict[str, dict[datetime, str]]:
    """Recomputed month digests per timeframe (5m, 15m, 1h) for the scoped months."""
    out: dict[str, dict[datetime, str]] = {tf: {} for tf in INTRADAY_DIGEST_TFS}
    out[GRID_SOURCE_TF] = scoped.five_digests
    for tf, (grid, grid_rules) in scoped.grids.items():
        out[tf] = {
            s: d
            for s, _, d, _ in _month_digest_rows(
                grid.ts_seconds, grid.open, grid.high, grid.low, grid.close, grid.volume, grid_rules
            )
        }
    return out


def derived_grid_values(grid: GridBars) -> dict[datetime, BarValues]:
    """A derived grid as the write contract's values per bucket start (bar_derivation's own
    conversion): what the grid stage would store."""
    return {
        datetime.fromtimestamp(int(ts), tz=UTC): BarValues(
            float(o), float(h), float(lo), float(c), int(v), *DERIVED_PAIR
        )
        for ts, o, h, lo, c, v in zip(
            grid.ts_seconds, grid.open, grid.high, grid.low, grid.close, grid.volume
        )
    }


def stale_intraday_months(
    recomputed: Mapping[datetime, str], current: Mapping[datetime, str], targets: Iterable[datetime]
) -> list[datetime]:
    """Checked months whose stored digest is missing or differs from the recompute. A month the
    recompute has no rows for is stale only when a non-empty digest is still stored for it."""
    stale = []
    for month in sorted(targets):
        fresh, stored = recomputed.get(month), current.get(month)
        if fresh is None:
            if stored not in (None, EMPTY_INPUT_DIGEST):
                stale.append(month)
        elif stored != fresh:
            stale.append(month)
    return stale


def slot_coverage_verdicts(
    inputs: IntradayInputs,
    calendar: SessionCalendar,
    end: datetime,
    min_slot_coverage: float,
    policy: SlotCoveragePolicy = SlotCoveragePolicy(),
) -> list[IntradayVerdict]:
    """slot_coverage: the worst year's share of expected 5m slots that hold a bar or an answer,
    over the months the name's 5m tier covers only (scope B, owner ruling 2026-11-20); then the
    partial_session_tail disclosure when a session is thin.

    Tier convention (src/intelligence/research/membership.py: a decision built at month-end t is
    effective for the sessions strictly after t, through the end of the next month): a
    universe_membership row with tier_5m true at as_of t makes the calendar month after t's
    month the name's tier month, the one the IC cross-section reads. The loader's whole-history
    year units (services/backfill_feature_factory.py) load more, but only these months can move
    a counted test. Slots of other months are neither expected nor counted, and a name with no
    tier month has no 5m obligation and passes with metric 1.0.

    With `tier_months` set, expected slots start at the earlier of the first stored slot and the
    first day of the name's first tier month (never before the Massive archive start, the first
    date the 5m feed can exist): a tier month before the name's first stored bar is a missing
    month, not an unjudged one. A name whose tier months all fall before its first slot fails
    with metric 0.0 for those months. `tier_months` None judges from the first stored slot on.

    End of the judged span (todo 770 ruling 2, amended 2026-12-14): the name's recorded
    listing_end, else its last canonical 1d bar when that bar is before
    `policy.end_evidence_before`, else the audit end. From that date the nightly stopped asking
    inactive names, so a 1d series that stops there shows a capture hole, not an end. The 5m series'
    own last bar is never the end: a series that stops early must not pass by shrinking its own
    span. When the end comes from the last 1d bar, the last `policy.end_grace_sessions` sessions
    before it are not expected (the nightly legs may lag each other); a recorded listing_end is
    proven and gets no grace. A series that stops earlier leaves its tail slots missing in the
    worst-year share, so the metric stays continuous and the threshold decides. The tier-month
    filter applies to the tail like any other slot.

    Day-file answer (ruling 2, classes C and D): a Massive minute file lists a ticker's minute
    only when it traded, so in a session holding a traded Massive bar and reached by the name's
    own Massive 5m load rows a slot with no bar is answered, the data gate's rule and reader
    (corpus_rerun_data_gate.day_file_answers). Any other session needs a completed ask or load
    range like before, and a session with no bar stays missing. The answer is disclosed, not
    hidden: a name with answered sessions holding under `policy.partial_session_share` of their
    expected slots gets a partial_session_tail row (always passed; metric = the thinnest such
    session's held share of its expected slots, threshold = `policy.partial_session_share`, both
    a share of slots per session, the row exists when metric < threshold), and the row count is
    the disclosed number of names.

    The `worst = 0.0` branch (no stored slot at all) is unreachable from the audit:
    `_INTRADAY_NAMES_SQL` selects only names holding 5m rows, so a tier name with no 5m rows gets
    no verdict and the gate reports it missing."""
    if inputs.tier_months is not None and not inputs.tier_months:
        return [IntradayVerdict(GRID_SOURCE_TF, "slot_coverage", True, 1.0, min_slot_coverage)]
    thinnest = 1.0
    if inputs.stored_slots:
        first = min(inputs.stored_slots)
        start = first
        if inputs.tier_months:
            first_tier = day_start(max(date(*min(inputs.tier_months), 1), MASSIVE_ARCHIVE_START))
            start = min(first, first_tier)
        sessions = calendar.between(start.date(), end.date())
        tape_end = inputs.last_1d_bar
        if tape_end is not None and tape_end >= policy.end_evidence_before:
            tape_end = None
        span_end = inputs.listing_end if inputs.listing_end is not None else tape_end
        judged_end = end if span_end is None else min(end, day_start(span_end + timedelta(days=1)))
        expected = session_slots(sessions, 5, start, judged_end)
        if inputs.listing_end is None and span_end is not None and policy.end_grace_sessions > 0:
            window_days = sorted(day for day in sessions if day <= span_end)
            exempt = set(window_days[-policy.end_grace_sessions :])
            expected = [x for x in expected if x.date() not in exempt]
        if inputs.tier_months is not None:
            expected = [x for x in expected if (x.year, x.month) in inputs.tier_months]
        answered = answered_slots(
            expected,
            set(inputs.stored_slots),
            inputs.answered,
            _FIVE_MINUTES,
            {day: close for day, (_open, close) in sessions.items()},
        )
        answered, thinnest = _apply_day_file_answers(
            expected,
            set(inputs.stored_slots),
            answered,
            _day_file_sessions(inputs, sessions),
        )
        worst = min(slot_coverage_by_year(expected, answered).values(), default=1.0)
    else:
        worst = 0.0  # a name listed for its 5m rows with none stored has no history at all
    verdicts = [
        IntradayVerdict(
            GRID_SOURCE_TF,
            "slot_coverage",
            worst >= min_slot_coverage,
            worst,
            min_slot_coverage,
        )
    ]
    if thinnest < policy.partial_session_share:
        verdicts.append(
            IntradayVerdict(
                GRID_SOURCE_TF,
                CHECK_PARTIAL_SESSION_TAIL,
                True,
                thinnest,
                policy.partial_session_share,
            )
        )
    return verdicts


def _day_file_sessions(
    inputs: IntradayInputs, sessions: Mapping[date, tuple[datetime, datetime]]
) -> set[date]:
    """The sessions the name's Massive day files answer: a traded bar and inside a load span."""
    by_day = {day: Session(day, open_, close) for day, (open_, close) in sessions.items()}
    end = max(by_day, default=DAY_FILE_ANSWER_START) + timedelta(days=1)
    answers = day_file_answers(inputs.day_file_ranges, by_day, DAY_FILE_ANSWER_START, end).get(
        inputs.symbol
    )
    if answers is None:
        return set()
    return {
        day for day in inputs.day_file_vendor_days if day in by_day and answers.covers(by_day[day])
    }


def _apply_day_file_answers(
    expected: Sequence[datetime],
    stored: set[datetime],
    answered: set[datetime],
    filed: set[date],
) -> tuple[set[datetime], float]:
    """Answer every expected slot of a day-file session; also return the thinnest such session's
    held share of its expected slots (1.0 when there is none). Slot-share unit, the unit of
    `partial_session_share`."""
    by_day: dict[date, list[datetime]] = defaultdict(list)
    for slot in expected:
        by_day[slot.date()].append(slot)
    widened = set(answered)
    thinnest = 1.0
    for day, slots in by_day.items():
        if day in filed:
            widened.update(slots)
            thinnest = min(thinnest, sum(1 for slot in slots if slot in stored) / len(slots))
    return widened, thinnest


async def _day_file_evidence(
    conn: Any, symbol: str
) -> tuple[frozenset[date], list[tuple[str, date, date]]]:
    """IntradayInputs' two day-file fields."""
    days = await conn.fetch(_TRADED_DAYS_SQL, symbol, DAY_FILE_VENDOR)
    ranges = await conn.fetch(
        _DAY_FILE_RANGES_SQL,
        GRID_SOURCE_TF,
        DAY_FILE_VENDOR,
        [symbol],
        DAY_FILE_ANSWER_START,
        date.max,
    )
    return (
        frozenset(r["day"] for r in days),
        [(r["symbol"], r["first_bar"], r["last_bar"]) for r in ranges],
    )


def name_scoped_grids(inputs: IntradayInputs, calendar: SessionCalendar) -> ScopedGrids:
    """scoped_grids over the sessions the name's 5m series spans."""
    five = inputs.five
    if five.ts.size:
        sessions = calendar.between(
            datetime.fromtimestamp(int(five.ts[0]), tz=UTC).date(),
            datetime.fromtimestamp(int(five.ts[-1]), tz=UTC).date(),
        )
    else:
        sessions = {}
    return scoped_grids(five, sessions, inputs.scope)


def digest_fresh_verdicts(inputs: IntradayInputs, scoped: ScopedGrids) -> list[IntradayVerdict]:
    """digest_fresh per timeframe: the scoped months whose stored digest is stale."""
    recomputed = scoped_digests(scoped)
    verdicts = []
    for tf in INTRADAY_DIGEST_TFS:
        stale = stale_intraday_months(
            recomputed[tf], inputs.current_digests.get(tf, {}), scoped.targets
        )
        verdicts.append(IntradayVerdict(tf, "digest_fresh", not stale, float(len(stale)), 0.0))
    return verdicts


def grid_recompute_verdicts(inputs: IntradayInputs, scoped: ScopedGrids) -> list[IntradayVerdict]:
    """grid_recompute per grid timeframe: buckets of the scoped months that differ, are missing
    or are extra between the stored rows and the derivation."""
    verdicts = []
    for tf in sorted(GRID_TIMEFRAMES):
        derived = derived_grid_values(scoped.grids[tf][0]) if tf in scoped.grids else {}
        stored = {
            ts: v
            for ts, v in inputs.stored_grid.get(tf, {}).items()
            if datetime(ts.year, ts.month, 1, tzinfo=UTC) in scoped.targets
        }
        findings = grid_recompute_findings(derived, stored)
        verdicts.append(
            IntradayVerdict(tf, CHECK_GRID_RECOMPUTE, not findings, float(len(findings)), 0.0)
        )
    return verdicts


def stray_vendor_verdicts(inputs: IntradayInputs) -> list[IntradayVerdict]:
    """stray_vendor_rows per grid timeframe: rows of a (vendor, kind) the derivation never writes."""
    verdicts = []
    for tf in sorted(GRID_TIMEFRAMES):
        n = inputs.stray.get(tf, 0)
        verdicts.append(IntradayVerdict(tf, "stray_vendor_rows", n == 0, float(n), 0.0))
    return verdicts


def split_horizon_verdict(
    inputs: IntradayInputs, split_continuity_rel_tol: float
) -> IntradayVerdict:
    """split_horizon_fresh: bars rescaled for an outdated split horizon, plus route seams that read
    double adjusted."""
    five = inputs.five
    stale = (
        split_horizon_stale(
            five.ts, five.close, five.raw_close, five.massive, inputs.splits, five.massive_vendor
        )
        + routed_horizon_stale(
            five.ts, five.close, five.raw_close, five.vendor, five.kind, inputs.routed
        )
        + routed_seam_breaks(
            five.ts,
            five.open,
            five.close,
            five.vendor,
            five.kind,
            inputs.routed,
            split_continuity_rel_tol,
            five.request,
        )
    )
    return IntradayVerdict(GRID_SOURCE_TF, CHECK_SPLIT_HORIZON_FRESH, stale == 0, float(stale), 0.0)


@contextmanager
def timed(timings: dict[str, float] | None, check: str) -> Iterator[None]:
    """Add the block's seconds to timings[check] (when timings are kept)."""
    started = perf_counter()
    yield
    if timings is not None:
        timings[check] = timings.get(check, 0.0) + (perf_counter() - started)


def judge_name_intraday(
    inputs: IntradayInputs,
    calendar: SessionCalendar,
    end: datetime,
    min_slot_coverage: float,
    split_continuity_rel_tol: float,
    *,
    timings: dict[str, float] | None = None,
    policy: SlotCoveragePolicy = SlotCoveragePolicy(),
) -> list[IntradayVerdict]:
    """The slot_coverage, digest_fresh, grid_recompute, stray_vendor_rows and split_horizon_fresh
    verdicts of one name (coverage_cache needs the fetcher lock and is judged for all names at
    once). Pure.

    grid_recompute compares the stored canonical 15m and 1h rows of the scoped months with the
    derivation of the current 5m bars, field by field and identity included (digest_fresh cannot
    see a stored row that drifts after the grid stage wrote its digest from the derived values);
    metric is the number of buckets that differ, are missing or are extra. A name whose 5m bars
    derive buckets but whose stored grid is empty fails: no stored rows is never a pass.

    split_horizon_fresh also counts a route row's canonical 5m seam that reads double adjusted
    (routed_seam_breaks, todo 626): the guard against a vendor restating a named series."""

    with timed(timings, "slot_coverage"):
        slot = slot_coverage_verdicts(inputs, calendar, end, min_slot_coverage, policy)
    with timed(timings, "digest_fresh"):  # the derivation counts as digest_fresh time
        scoped = name_scoped_grids(inputs, calendar)
        digests = digest_fresh_verdicts(inputs, scoped)
    with timed(timings, CHECK_GRID_RECOMPUTE):
        recompute = grid_recompute_verdicts(inputs, scoped)
    stray = stray_vendor_verdicts(inputs)
    with timed(timings, CHECK_SPLIT_HORIZON_FRESH):
        split = split_horizon_verdict(inputs, split_continuity_rel_tol)
    return [*slot, *digests, *recompute, *stray, split]


async def last_1d_bar(conn: Any, symbol: str) -> date | None:
    """The UTC date of the name's last canonical 1d bar, None when it has none."""
    stamp = await conn.fetchval(_LAST_1D_BAR_SQL, symbol)
    if stamp is None:
        return None
    return (stamp if stamp.tzinfo is None else stamp.astimezone(UTC)).date()


async def load_intraday_inputs(
    conn: Any,
    symbol: str,
    *,
    scope: frozenset[datetime] | None,
    stray: Mapping[str, int],
    listing_end: date | None = None,
    tier_months: frozenset[tuple[int, int]] | None = None,
    match_s: float,
    horizon: datetime,
    timings: dict[str, float] | None = None,
) -> IntradayInputs:
    with timed(timings, "load.five"):
        five = FiveMinute.from_rows(
            await conn.fetch(_SELECT_5M_SQL, symbol),
            await conn.fetch(_SELECT_5M_FLAGS_SQL, symbol),
        )
    with timed(timings, "load.splits"):
        # Every split row as selection reads it (split_rescale.split_row): the market splits that
        # rescale Massive bars and the rows that name a raw series unadjusted (todo 625).
        split_rows = [
            split_row(
                r["effective_date"],
                r["factor"],
                r["recorded_at"],
                r["inferred_by"],
                r["rows_file"],
                r["routes"],
                r.get("ex_date"),
            )
            for r in await conn.fetch(_SELECT_SPLIT_ROWS_SQL, symbol)
        ]
        splits = splits_known_at(split_rows, horizon)
        window = (
            await read_apr_value_async(conn, _ROUTE_WINDOW_KEY)
            if any(r.ex_date is not None for r in split_rows)
            else None
        )
        routed, _ = split_inputs_5m(split_rows, horizon, "5m", window)
    with timed(timings, "load.answered"):
        answered = await answered_windows_5m(conn, symbol, match_s)
    with timed(timings, "load.stored_grid"):
        stored_grid: dict[str, dict[datetime, BarValues]] = defaultdict(dict)
        months = None if scope is None else [m.replace(tzinfo=None) for m in sorted(scope)]
        for r in await conn.fetch(_STORED_GRID_SQL, symbol, sorted(GRID_TIMEFRAMES), months):
            stored_grid[r["timeframe"]][r["timestamp"]] = BarValues(
                r["open"], r["high"], r["low"], r["close"], r["volume"], r["vendor"], r["kind"]
            )
    with timed(timings, "load.digests"):
        digests: dict[str, dict[datetime, str]] = defaultdict(dict)
        for r in await conn.fetch(
            _SELECT_CURRENT_GRID_DIGESTS_SQL, symbol, list(INTRADAY_DIGEST_TFS)
        ):
            digests[r["timeframe"]][r["range_start"]] = r["digest"]
    with timed(timings, "load.day_files"):
        vendor_days, ranges = await _day_file_evidence(conn, symbol)
    with timed(timings, "load.slots"):
        stored_slots = [r["timestamp"] for r in await conn.fetch(_RAW_5M_SLOTS_SQL, symbol)]
    with timed(timings, "load.last_1d"):
        last_1d = await last_1d_bar(conn, symbol)
    return IntradayInputs(
        symbol=symbol,
        five=five,
        stored_slots=stored_slots,
        answered=answered,
        stored_grid=stored_grid,
        current_digests=digests,
        scope=scope,
        stray=stray,
        listing_end=listing_end,
        last_1d_bar=last_1d,
        splits=splits,
        routed=routed,
        tier_months=tier_months,
        day_file_vendor_days=vendor_days,
        day_file_ranges=ranges,
    )


async def load_slot_coverage_inputs(
    conn: Any,
    symbol: str,
    *,
    listing_end: date | None,
    tier_months: frozenset[tuple[int, int]] | None,
    match_s: float,
) -> IntradayInputs:
    """The inputs slot_coverage_verdicts reads and nothing else: the stored slots and the answered
    windows (the slot-coverage-only audit mode skips the grids, digests and splits)."""
    vendor_days, ranges = await _day_file_evidence(conn, symbol)
    return IntradayInputs(
        symbol=symbol,
        five=FiveMinute.from_rows([], []),
        stored_slots=[r["timestamp"] for r in await conn.fetch(_RAW_5M_SLOTS_SQL, symbol)],
        answered=await answered_windows_5m(conn, symbol, match_s),
        stored_grid={},
        current_digests={},
        scope=None,
        stray={},
        listing_end=listing_end,
        last_1d_bar=await last_1d_bar(conn, symbol),
        tier_months=tier_months,
        day_file_vendor_days=vendor_days,
        day_file_ranges=ranges,
    )

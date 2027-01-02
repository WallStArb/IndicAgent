"""The canonical vendor-row writer for direct timeframes (1m, 5m, 4h), phase 191 plan 02.

Design: docs/plans/2026-10-12-unified-raw-bar-table-design.md (Canonical section, single_writer).
Selection, not authoring: the canonical row of each slot is chosen from `ohlcv_raw` by
src/intelligence/bars/selection.py (a pure function of raw rows and bar_source_policy) and
written to market_data_ohlcv. 1d is the daily rule's and 15m/1h are the grid's, so they are
refused here.

The caller owns the connection and its transaction; this module never commits. Policy rows and
the CVR bar_kind sort_order arrive as arguments (read-only inputs the caller loads), which keeps
the writer testable. New slots INSERT; a slot whose selected row differs from the stored one is
replaced by a plain multi-row INSERT ... ON CONFLICT DO UPDATE (never an UPDATE statement), the
shape _history_fetch.py and the ingress contract already use. A replaced canonical row is not
logged to ohlcv_revision: ohlcv_raw holds both vendors' values, and canonical is rebuildable
from raw. A selected row with NULL volume is skipped and counted, not filled: market_data_ohlcv
volume is NOT NULL and missing is never a placeholder.

Review fixes (plan 191-07). Each (symbol, timeframe) is selected under a transaction-scoped advisory
lock taken in sorted symbol order, so two writers of different vendors on one series cannot
interleave their read-select-write steps; every insert, new slots included, carries the upsert
tail, so a row that appeared anyway is overwritten by the deterministic choice rather than
colliding on the canonical unique key. A slot with raw candidates but no ranked vendor is counted
(`unselected`), not hidden: a loader reports it, and fails on it when its own vendor holds the slot.
Extended-hours candidates are
dropped before ranking (src/intelligence/bars/selection.py, session rule) and counted `off_grid`.

Session-level fallback (second review of plan 191-07, finding 3). Selection takes each session
whole from one vendor (src/intelligence/bars/selection.py), so a write is widened to the whole
NYSE sessions its window touches (America/New_York midnight to midnight): a vendor switch is
written across the session, never half of it. Slots the chosen vendor does not hold when no
vendor is complete are retracted from canonical (`dropped`; missing is NaN, never the other
vendor's bar). Every session not taken plainly (from its primary, complete, holding every
calendar slot) is logged (`bar_selection.session_choice`), counted on the result and kept in
bar_session_choice (migration 480; third review of plan 191-07, finding 4), whose sole writer is
`record_session_choices`.

A series whose name is held for identity doubt (bar_hold reason identity_doubt, todo 650) is left
as it is, neither written nor retracted: its raw rows may be another security's. Only the ruling's
own policy write (`ruling=True`, ops_source_policy --add/--close) selects it while held.

A 5m session from the archive end on that the policy gives to Massive, or that selection would
take from it, is left the same way, neither written nor retracted, unless a recorded load vouches
for it (services/feed_load.py, todo 650): its identity or a split may be unresolved, or the name
was not loaded at all. `ruling` does not lift this.

Since plan 191-13 the canonical row carries the winning raw row's (vendor, kind) directly, the
same identity it held in ohlcv_raw.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import structlog

from services import feed_load
from services.bar_hold import REASON_IDENTITY_DOUBT, REASON_SPLIT_DOUBT
from src.config.apr_read import read_apr_value
from src.intelligence.bars.archive_end import resolve_archive_end
from src.intelligence.bars.selection import (
    SESSION_TZ,
    Candidate,
    CutoverRow,
    PolicyRow,
    SelectionOutcome,
    SessionChoice,
    cutovers_known_at,
    rank_vendors,
    select_slots,
    session_date,
)
from src.intelligence.bars.sources import DERIVATION_OWNED_TIMEFRAMES
from src.intelligence.bars.split_rescale import (
    SplitFactor,
    SplitRow,
    canonicalize_winners,
    needs_canonicalization,
    split_inputs_5m,
    split_row,
    splits_known_at,
)
from src.intelligence.bars.vendor_kind import BAR_VENDORS, VENDOR_MASSIVE

DIRECT_TIMEFRAMES = frozenset({"1m", "5m", "4h"}) - DERIVATION_OWNED_TIMEFRAMES

_INSERT_HEAD = (
    "INSERT INTO market_data_ohlcv "
    "(timestamp, symbol, timeframe, open, high, low, close, volume, vendor, kind) VALUES "
)
_UPSERT_TAIL = (
    " ON CONFLICT (timestamp, symbol, timeframe) DO UPDATE SET "
    "open = EXCLUDED.open, high = EXCLUDED.high, low = EXCLUDED.low, close = EXCLUDED.close, "
    "volume = EXCLUDED.volume, vendor = EXCLUDED.vendor, kind = EXCLUDED.kind"
)
_LOCK_SQL = "SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))"
_ROW = "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
_PARAMS_PER_ROW = _ROW.count("%s")
_MAX_PARAMS = 65535  # psycopg's bind-parameter limit per statement

_READ_RAW_SQL = (
    'SELECT "timestamp", symbol, timeframe, vendor, kind, open, high, low, close, volume, '
    'served_at FROM ohlcv_raw WHERE symbol = %s AND timeframe = %s AND "timestamp" >= %s '
    'AND "timestamp" < %s'
)
_ONE_US = timedelta(microseconds=1)

# Every split a series has ever had; the pure `splits_known_at` applies the horizon, so the rule
# lives in one place (the gate shares both).
_READ_SPLITS_SQL = (
    "SELECT effective_date, factor, recorded_at, inferred_by, detail ? 'rows_file', "
    # through to_jsonb: NULL, not an error, on a database migration 687 has not reached
    "detail->'unadjusted_routes', (to_jsonb(c) ->> 'ex_date')::date "
    "FROM corporate_action_current c "
    "WHERE symbol = %s AND action_type IN ('split', 'reverse_split')"
)


def read_split_rows(cur: Any, symbol: str) -> list[SplitRow]:
    """Every split row of the symbol, each marked market split or incumbent route correction
    (corporate_actions.is_market_split, which raises on an inferred_by it does not know)."""
    cur.execute(_READ_SPLITS_SQL, (symbol,))
    return [split_row(*row) for row in cur.fetchall()]


_CUTOVER_TABLE_SQL = "SELECT to_regclass('bar_kind_cutover') IS NOT NULL"
_READ_CUTOVERS_SQL = (
    "SELECT cutover_id::text, symbol, timeframe, from_session, recorded_at, supersedes::text "
    "FROM bar_kind_cutover WHERE symbol = %s AND timeframe = %s"
)


def read_cutovers(
    cur: Any, symbol: str, timeframe: str, horizon: datetime
) -> dict[tuple[str, str], date]:
    """The series' kind cutover in force at `horizon` (selection.cutovers_known_at). A database
    migration 687 has not reached has no table and so no cutover."""
    cur.execute(_CUTOVER_TABLE_SQL)
    probe = cur.fetchall()
    if not probe or not probe[0][0]:
        return {}
    cur.execute(_READ_CUTOVERS_SQL, (symbol, timeframe))
    return cutovers_known_at([CutoverRow(*row) for row in cur.fetchall()], horizon)


_ROUTE_WINDOW_KEY = "infra.bars.split_event_route_window_sessions"


def read_split_inputs(
    cur: Any, split_rows: Sequence[SplitRow], horizon: datetime, timeframe: str
) -> tuple[dict[tuple[str, str], list[SplitFactor]], list[SplitRow]]:
    """The 5m readers' (routed, ex_dated) split inputs (split_rescale.split_inputs_5m). The APR
    route window is read only when a row carries an ex_date, and its absence is an error."""
    window = None
    if any(row.ex_date is not None for row in split_rows):
        window = read_apr_value(cur, _ROUTE_WINDOW_KEY)
    return split_inputs_5m(split_rows, horizon, timeframe, window)


logger = structlog.get_logger(__name__)


def selection_lock_key(symbol: str, timeframe: str) -> str:
    """The transaction-scoped advisory lock key of one (symbol, timeframe)'s selection."""
    return f"bar_selection|{symbol}|{timeframe}"


def lock_selections(cur: Any, symbols: Sequence[str], timeframe: str) -> None:
    """Take the selection locks of `symbols` in sorted order (select_and_write's order), so a
    policy read after them sees any --reselect that committed holding one."""
    cur.executemany(
        _LOCK_SQL, [(selection_lock_key(symbol, timeframe),) for symbol in sorted(set(symbols))]
    )


def session_window(start: datetime, end: datetime) -> tuple[datetime, datetime]:
    """[start, end) widened to whole NYSE session dates: America/New_York midnight of start's
    session date to the midnight after the session date of the last instant before `end`."""
    first = session_date(start)
    last = session_date(end - _ONE_US)
    return (
        datetime.combine(first, time.min, SESSION_TZ),
        datetime.combine(last + timedelta(days=1), time.min, SESSION_TZ),
    )


_POLICY_SQL = (
    "SELECT timeframe, symbol, valid_from, valid_to, primary_source, fallback_source "
    "FROM bar_source_policy_current WHERE timeframe = %s AND (symbol IS NULL OR symbol = %s)"
)

_DOUBTED_SQL = "SELECT EXISTS (SELECT 1 FROM bar_hold_current WHERE symbol = %s AND reason = %s)"
# A listed split with no row steps every intraday series; the 5m hold stands for them all. The 1d
# split hold is the daily stage's own and does not stop selection here.
_SPLIT_HELD_SQL = (
    "SELECT EXISTS (SELECT 1 FROM bar_hold_current "
    "WHERE symbol = %s AND reason = %s AND timeframe = '5m')"
)

_READ_CANONICAL_SQL = (
    'SELECT "timestamp", open, high, low, close, volume, vendor, kind FROM market_data_ohlcv '
    'WHERE symbol = %s AND timeframe = %s AND "timestamp" >= %s AND "timestamp" < %s'
)


@dataclass(frozen=True)
class SelectionResult:
    new: int
    changed: int
    unchanged: int
    skipped_null_volume: int
    unselected: int = 0
    off_grid: int = 0
    sessions_fallback: int = 0  # sessions taken whole from a vendor other than the primary
    sessions_incomplete: int = 0  # sessions no ranked vendor held whole
    dropped: int = 0  # slots left out by the session rule (canonical rows retracted)
    excluded: int = 0  # slots holding only never-selected kinds (reported, not a failure)
    held: int = 0  # series left untouched for identity doubt
    held_sessions: int = 0  # Massive sessions no recorded load vouches for, left untouched
    # see SelectionOutcome.unselected_vendors
    unselected_vendors: Counter[tuple[frozenset[str], bool]] = field(default_factory=Counter)
    # the split horizon this run applied; callers record it. Metadata, not part of equality.
    horizon: datetime | None = field(default=None, compare=False)


def unvouched_sessions(
    cur: Any,
    symbol: str,
    timeframe: str,
    candidates: Sequence[Candidate],
    massive_winners: Iterable[date],
    policy_rows: Sequence[PolicyRow],
    pending_loads: Mapping[tuple[int, int], feed_load.FeedLoad] | None = None,
) -> set[date]:
    """The sessions from the archive end on that selection must leave as they are (module
    docstring), of those whose policy primary is Massive or whose winner is (`massive_winners`):
    one no recorded load vouches for, or one of the former with no Massive raw row. A load names no
    scope (5m loads the tier only), so absence is never a reason to retract. 5m only: no other
    direct timeframe has recorded loads. `pending_loads` are loads about to be recorded, which
    outrank the stored record of their month."""
    if timeframe != "5m" or not candidates:
        return set()
    archive_end = resolve_archive_end()
    days = {d for c in candidates if (d := session_date(c.timestamp)) >= archive_end}
    primary = {
        d for d in days if rank_vendors(policy_rows, symbol, timeframe, d)[0] == VENDOR_MASSIVE
    }
    used = primary | {d for d in massive_winners if d >= archive_end}
    if not used:
        return set()
    loads = {**feed_load.read_loads_on(cur, timeframe), **(pending_loads or {})}
    answered = {session_date(c.timestamp) for c in candidates if c.vendor == VENDOR_MASSIVE}
    return feed_load.unvouched_days(used, symbol, loads) | (primary - answered)


def read_selection(
    cur: Any,
    symbol: str,
    timeframe: str,
    start: datetime,
    end: datetime,
    policy_rows: Sequence[PolicyRow] | None,
    kind_order: Mapping[str, int],
    horizon: datetime,
    pending_loads: Mapping[tuple[int, int], feed_load.FeedLoad] | None = None,
) -> tuple[SelectionOutcome, set[date]]:
    """One series' raw rows of [start, end) put through policy, cutovers and the session rule,
    and the sessions no recorded load vouches for. Reads only. The caller applies the identity
    hold and drops the held sessions."""
    series_policy = policy_rows
    if series_policy is None:
        cur.execute(_POLICY_SQL, (timeframe, symbol))
        series_policy = [PolicyRow(*row) for row in cur.fetchall()]
    cur.execute(_READ_RAW_SQL, (symbol, timeframe, start, end))
    candidates = [Candidate(*row) for row in cur.fetchall()]
    cutovers = read_cutovers(cur, symbol, timeframe, horizon)
    outcome = select_slots(candidates, series_policy, kind_order, cutovers)
    held_days = unvouched_sessions(
        cur,
        symbol,
        timeframe,
        candidates,
        (session_date(w.timestamp) for w in outcome.winners if w.vendor == VENDOR_MASSIVE),
        series_policy,
        pending_loads,
    )
    return outcome, held_days


def canonical_winners(
    cur: Any, symbol: str, timeframe: str, winners: list[Candidate], horizon: datetime
) -> list[Candidate]:
    """The winners on the split-adjusted basis the splits recorded by `horizon` give."""
    split_rows = read_split_rows(cur, symbol) if winners else []
    routed, ex_dated = read_split_inputs(cur, split_rows, horizon, timeframe)
    if not (needs_canonicalization(winners) or routed or ex_dated):
        return winners
    splits = splits_known_at(split_rows, horizon)
    return canonicalize_winners(winners, {symbol: splits}, {symbol: routed}, {symbol: ex_dated})


def is_identity_doubted(cur: Any, symbol: str) -> bool:
    cur.execute(_DOUBTED_SQL, (symbol, REASON_IDENTITY_DOUBT))
    return bool(cur.fetchone()[0])


def is_split_held(cur: Any, symbol: str) -> bool:
    cur.execute(_SPLIT_HELD_SQL, (symbol, REASON_SPLIT_DOUBT))
    return bool(cur.fetchone()[0])


def _canonical_row(c: Candidate) -> tuple:
    return (
        c.timestamp,
        c.symbol,
        c.timeframe,
        c.open,
        c.high,
        c.low,
        c.close,
        c.volume,
        c.vendor,
        c.kind,
    )


def _write(cur: Any, rows: list[tuple], *, batch_rows: int) -> None:
    size = min(batch_rows, _MAX_PARAMS // _PARAMS_PER_ROW)
    for start in range(0, len(rows), size):
        chunk = rows[start : start + size]
        cur.execute(
            _INSERT_HEAD + ",".join([_ROW] * len(chunk)) + _UPSERT_TAIL,
            [value for row in chunk for value in row],
        )


def select_and_write(
    conn: Any,
    *,
    symbols: Sequence[str],
    timeframe: str,
    start: datetime,
    end: datetime,
    policy_rows: Sequence[PolicyRow] | None,
    kind_order: Mapping[str, int],
    batch_rows: int,
    exclude: frozenset[datetime] | set[datetime] = frozenset(),
    horizon: datetime | None = None,
    ruling: bool = False,
    pending_loads: Mapping[tuple[int, int], feed_load.FeedLoad] | None = None,
) -> SelectionResult:
    """Select the canonical rows of the whole sessions [start, end) touches for `symbols` from
    ohlcv_raw and write them (module docstring). `exclude` names stamps left exactly as they
    are (a repair's slots awaiting a re-serve): neither written nor retracted. `policy_rows`
    None reads each series' policy under its selection lock (the ingress path: a cached policy
    could predate a --reselect that committed while this caller waited for the lock).

    `horizon` pins the splits an unadjusted Massive winner is rescaled by (recorded by then and
    executed by its date; `splits_known_at`). It is resolved once at call start (default now) and
    returned in the result, so a caller records it and `ops_selection_gate --compare --horizon`
    replays the same factors.

    `pending_loads` is the loader's: what its load is about to record (`unvouched_massive_sessions`).

    Raises ValueError for a timeframe other than 1m, 5m or 4h and LookupError when a held slot
    has no policy row (nothing for that symbol is written before the raise).
    """
    if timeframe not in DIRECT_TIMEFRAMES:
        raise ValueError(
            f"bar_selection writes direct timeframes {sorted(DIRECT_TIMEFRAMES)} only; "
            f"{timeframe!r} belongs to the daily rule or the grid"
        )
    if batch_rows < 1:
        raise ValueError(f"batch_rows must be >= 1, got {batch_rows}")
    horizon = horizon if horizon is not None else datetime.now(UTC)  # resolved once per call
    n_new = n_changed = n_unchanged = n_skipped = n_unselected = n_off_grid = n_excluded = 0
    n_fallback = n_incomplete = n_dropped = n_held = n_held_sessions = 0
    unselected_vendors: Counter[tuple[frozenset[str], bool]] = Counter()
    start, end = session_window(start, end)
    vendors = sorted(BAR_VENDORS)
    with conn.cursor() as cur:
        for symbol in sorted(set(symbols)):
            cur.execute(_LOCK_SQL, (selection_lock_key(symbol, timeframe),))
            if not ruling and is_identity_doubted(cur, symbol):
                n_held += 1
                logger.warning("bar_selection.identity_held", symbol=symbol, timeframe=timeframe)
                continue
            # no ruling passes: only a release does (scripts/ops/bars/ops_split_hold.py)
            if is_split_held(cur, symbol):
                n_held += 1
                logger.warning("bar_selection.split_held", symbol=symbol, timeframe=timeframe)
                continue
            outcome, held_days = read_selection(
                cur,
                symbol,
                timeframe,
                start,
                end,
                policy_rows,
                kind_order,
                horizon,
                pending_loads,
            )
            if held_days:
                n_held_sessions += len(held_days)
                logger.warning(
                    "bar_selection.unvouched_held",
                    symbol=symbol,
                    timeframe=timeframe,
                    sessions=len(held_days),
                    first=min(held_days).isoformat(),
                )
            n_unselected += outcome.n_unselected
            n_excluded += outcome.n_excluded
            unselected_vendors.update(outcome.unselected_vendors)
            n_off_grid += outcome.n_off_grid
            choices = [c for c in outcome.choices if c.session not in held_days]
            for choice in choices:
                n_fallback += choice.vendor != choice.ranking[0]
                n_incomplete += not choice.complete
                # one line per non-trivial session; the durable record is bar_session_choice, so
                # this is debug detail, never info in a full-corpus loop (CLAUDE.md logging rule)
                logger.debug(
                    "bar_selection.session_choice",
                    symbol=symbol,
                    timeframe=timeframe,
                    session=choice.session.isoformat(),
                    ranking=list(choice.ranking),
                    vendor=choice.vendor,
                    complete=choice.complete,
                    n_slots=choice.n_slots,
                    n_vendor_slots=choice.n_vendor_slots,
                    n_grid_slots=choice.n_grid_slots,
                    n_vendor_grid_slots=choice.n_vendor_grid_slots,
                )
            sessions = [day for day in outcome.sessions if day not in held_days]
            record_session_choices(cur, symbol, timeframe, sessions, choices)
            # The series' canonical rows, read once under this series' selection lock and in the
            # caller's transaction, so no writer can add a stamp between the read and the delete.
            cur.execute(_READ_CANONICAL_SQL, (symbol, timeframe, start, end))
            stored = {row[0]: tuple(row[1:]) for row in cur.fetchall()}
            # Retract only the dropped or unselected stamps canonical holds under one of
            # `vendors` (the per-stamp DELETE's own fence), in batches: a stamp it does not hold
            # was a no-op DELETE, so the rows removed and n_dropped are the per-stamp path's.
            # 2026-12-04: one DELETE a stamp ran the 5m tier load at about 270 bars/s, since
            # every extended-hours stamp of a name with no canonical 5m row is unselected.
            retract = sorted(
                ts
                for _symbol, _tf, ts in (*outcome.dropped, *outcome.unselected)
                if ts not in exclude
                and ts in stored
                and stored[ts][_STORED_VENDOR] in vendors
                and session_date(ts) not in held_days
            )
            # chunked by the caller's batch_rows: a long ANY() array plans superlinearly
            for first in range(0, len(retract), batch_rows):
                cur.execute(
                    _RETRACT_SQL, (symbol, timeframe, retract[first : first + batch_rows], vendors)
                )
                n_dropped += cur.rowcount
            for ts in retract:
                del stored[ts]
            winners = [
                w
                for w in outcome.winners
                if w.timestamp not in exclude and session_date(w.timestamp) not in held_days
            ]
            winners = canonical_winners(cur, symbol, timeframe, winners, horizon)
            if not winners:
                continue
            new_rows: list[tuple] = []
            changed_rows: list[tuple] = []
            for winner in winners:
                if winner.volume is None:
                    n_skipped += 1
                    continue
                row = _canonical_row(winner)
                old = stored.get(winner.timestamp)
                if old is None:
                    new_rows.append(row)
                elif old == row[3:]:
                    n_unchanged += 1
                else:
                    changed_rows.append(row)
            _write(cur, new_rows, batch_rows=batch_rows)
            _write(cur, changed_rows, batch_rows=batch_rows)
            n_new += len(new_rows)
            n_changed += len(changed_rows)
    return SelectionResult(
        n_new,
        n_changed,
        n_unchanged,
        n_skipped,
        n_unselected,
        n_off_grid,
        n_fallback,
        n_incomplete,
        n_dropped,
        n_excluded,
        n_held,
        n_held_sessions,
        horizon=horizon,
        unselected_vendors=unselected_vendors,
    )


# The durable record of the session choices (migration 480; third review of plan 191-07,
# finding 4): sessions selected that are plain now lose their row, the others are upserted.
_CLEAR_CHOICES_SQL = (
    "DELETE FROM bar_session_choice WHERE symbol = %s AND timeframe = %s "
    "AND session_date = ANY(%s) AND NOT (session_date = ANY(%s))"
)
_UPSERT_CHOICE_SQL = (
    "INSERT INTO bar_session_choice (symbol, timeframe, session_date, vendor, ranking, complete, "
    "n_slots, n_vendor_slots, n_grid_slots, n_vendor_grid_slots, dropped, n_primary_grid_slots) "
    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
    "ON CONFLICT (symbol, timeframe, session_date) DO UPDATE SET vendor = EXCLUDED.vendor, "
    "ranking = EXCLUDED.ranking, complete = EXCLUDED.complete, n_slots = EXCLUDED.n_slots, "
    "n_vendor_slots = EXCLUDED.n_vendor_slots, n_grid_slots = EXCLUDED.n_grid_slots, "
    "n_vendor_grid_slots = EXCLUDED.n_vendor_grid_slots, dropped = EXCLUDED.dropped, "
    "n_primary_grid_slots = EXCLUDED.n_primary_grid_slots, "
    "decided_at = now() WHERE (bar_session_choice.vendor, bar_session_choice.ranking, "
    "bar_session_choice.complete, bar_session_choice.n_slots, bar_session_choice.n_vendor_slots, "
    "bar_session_choice.n_grid_slots, bar_session_choice.n_vendor_grid_slots, "
    "bar_session_choice.dropped, bar_session_choice.n_primary_grid_slots) IS DISTINCT FROM "
    "(EXCLUDED.vendor, EXCLUDED.ranking, EXCLUDED.complete, EXCLUDED.n_slots, "
    "EXCLUDED.n_vendor_slots, EXCLUDED.n_grid_slots, EXCLUDED.n_vendor_grid_slots, "
    "EXCLUDED.dropped, EXCLUDED.n_primary_grid_slots)"
)


def record_session_choices(
    cur: Any,
    symbol: str,
    timeframe: str,
    sessions: Sequence[date],
    choices: Sequence[SessionChoice],
) -> None:
    """Make bar_session_choice hold exactly `choices` for the `sessions` selected (migration
    480): the sole writer of the table, on the selection's own transaction and lock."""
    if not sessions:
        return
    cur.execute(
        _CLEAR_CHOICES_SQL,
        (symbol, timeframe, list(sessions), [c.session for c in choices]),
    )
    for c in choices:
        cur.execute(
            _UPSERT_CHOICE_SQL,
            (
                symbol,
                timeframe,
                c.session,
                c.vendor,
                list(c.ranking),
                c.complete,
                c.n_slots,
                c.n_vendor_slots,
                c.n_grid_slots,
                c.n_vendor_grid_slots,
                list(c.dropped),
                c.n_primary_grid_slots,
            ),
        )


# A retraction only ever removes a row a ranked vendor could have written; the vendor list is
# the fence (every mapped (vendor, kind) has one of BAR_VENDORS' vendors).
_RETRACT_SQL = (
    'DELETE FROM market_data_ohlcv WHERE symbol = %s AND timeframe = %s AND "timestamp" = ANY(%s) '
    "AND vendor = ANY(%s)"
)
# Position of `vendor` in a stored canonical row (_READ_CANONICAL_SQL without its timestamp).
_STORED_VENDOR = 5

"""S0: the only research node that reads Postgres. Read-only, content-hashed.

Every connection runs with default_transaction_read_only = on. Prices come from
market_data_ohlcv_tradeable (never the raw table: synthetic and carry-forward bars are not
bars). `end_exclusive` may not pass alpha.validation.oos_start, checked before any fetch.

Every bar date (America/New_York dates intraday) must be an NYSE trading day
(src/core/market_calendar.py): a bar on a weekend or holiday raises. On 1d the sessions are every
trading day from the first to the last bar date, so a day on which no symbol of a sparse panel
has a bar is a row (NaN, not valid), never skipped: targets are row offsets (2026-11-30, the
1d IC tail chunk). Intraday sessions are every trading day of the data span the same way, and
the slots are the times of day present on at least half of the sessions that have data, which
is the regular session's bar schedule (todo 708). A chunked build passes one IntradayAxis,
derived once from the whole universe, so every chunk shares the sessions and the slots. A bar at any other time is dropped and counted in the manifest; a slot
with no bar is NaN. The grid is built from data, so a tf's schedule is never hand-typed.
"""

from __future__ import annotations

import asyncio
import dataclasses
import hashlib
import json
import shutil
import tempfile
import time
from collections.abc import Awaitable, Callable, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

import asyncpg
import numpy as np
import pandas as pd
import structlog

from src.config.apr_read import read_apr_async, read_apr_value_async
from src.config.classification_service import DEFAULT_SCHEME, SECTOR_LEVEL
from src.core.database_manager import create_pool
from src.core.market_calendar import get_market_calendar
from src.intelligence import universe_membership
from src.intelligence.bars.label_inputs import load_label_inputs
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.window_price import PARAM_KEYS, build_code_key, recorded_params
from src.intelligence.features.contract.registry import default_registry
from src.intelligence.research import (
    align,
    clock,
    data_quality,
    feature_inputs,
    kernel_source,
    membership,
    short_interest_source,
    store,
    window_source,
)
from src.intelligence.research import dividends as dividends_mod
from src.intelligence.research import panel as panel_mod
from src.intelligence.research.panel import Panel
from src.intelligence.research.spec import Eligibility
from src.intelligence.statistics.feature_coverage import SymbolCounts

logger = structlog.get_logger(__name__)

_POOL_SIZE = 6
_EXCHANGE_TZ = "America/New_York"
_EXCHANGE = "NYSE"
_MINUTES_PER_DAY = 1440
# Structural, not tunable: a time of day is part of the regular schedule when it occurs on at
# least this share of sessions (a majority), which excludes stray pre- and post-market bars.
_SLOT_MIN_SESSION_SHARE = 0.5

PRICE_SOURCE = "market_data_ohlcv_tradeable"  # the manifest's "source" on every real snapshot

_OOS_START_KEY = "alpha.validation.oos_start"
# Plan 184-08: symbols per feature-read chunk (migration 564).
_CHUNK_KEY = "infra.research.snapshot_feature_chunk_symbols"
# Todo 442 plan 2 T9b: stored-feature columns per streamed read (migration 666). A whole source reads
# its columns this many at a time, each block in symbol chunks, and spills every finished column
# to disk, so S0's peak holds one block of [n, m] planes, not all K. Changes no value or byte.
_COLUMN_BLOCK_KEY = "infra.research.snapshot_feature_column_block"
_SPILL_PREFIX = "s0_spill_"
# Todo 708: the distinct bar times of one symbol chunk, the universe pass of the intraday axis, each
# with whether some name of the chunk has a finite close then (todo 715: a finer source's `valid`).
_CHUNK_STAMPS_SQL = (
    "SELECT DISTINCT timestamp, "
    "(close IS NOT NULL AND close NOT IN ('NaN', 'Infinity', '-Infinity')) AS finite "
    "FROM market_data_ohlcv_tradeable "
    "WHERE symbol = ANY($1) AND timeframe = $2 AND timestamp >= $3 AND timestamp < $4"
)
_KNOWN_SQL = "SELECT symbol FROM instruments WHERE symbol = ANY($1)"
_BARS_SQL = (
    "SELECT timestamp, open, close, volume{extra} FROM market_data_ohlcv_tradeable "
    "WHERE symbol = $1 AND timeframe = $2 AND timestamp >= $3 AND timestamp < $4 "
    "ORDER BY timestamp"
)

# Plan 184-07 (B1d): the (vendor, kind) pairs serving a 15m or 1h span, a separate pinned query so
# the bar SELECT keeps its exact text.
_VENDOR_SET_SQL = (
    "SELECT DISTINCT vendor, kind FROM market_data_ohlcv_tradeable "
    "WHERE timeframe = $1 AND symbol = ANY($2) AND timestamp >= $3 AND timestamp < $4"
)

# Plan 187-15: each name's SCH sector (the level-SECTOR_LEVEL ancestor of its classification)
# over every assignment the span touches. Assignments never overlap (exclusion constraint), so a
# session is covered by at most one; sector_grid refuses a traded session covered by none.
_SECTOR_SQL = (
    "SELECT ic.symbol, anc.code, anc.name, ic.valid_from, ic.valid_to "
    "FROM instrument_classification ic "
    "JOIN classification_node n ON (n.scheme, n.code) = (ic.scheme, ic.code) "
    "JOIN classification_node anc ON anc.scheme = ic.scheme AND anc.code = n.path[$2] "
    "WHERE ic.scheme = $1 AND ic.symbol = ANY($3) AND ic.valid_from < $5 "
    "AND (ic.valid_to IS NULL OR ic.valid_to > $4)"
)

# Dividends (todo 428, migrations 376, 379 and 608; todo 651): coverage spans minus their gaps
# decide known vs unknown, Yahoo first, then Massive (dividends.COVERAGE_SOURCES). Under
# Yahoo coverage the events are the reconciled view's Yahoo and IBKR facts, resolved by
# dividends.resolve_event; under Massive coverage they are Massive's own rows.
_DIV_COVERAGE_SQL = (
    "SELECT symbol, source, covered_from, covered_to, reference_capture, rule_id "
    "FROM dividend_event_coverage WHERE symbol = ANY($1) AND source = ANY($2)"
)
_DIV_GAPS_SQL = (
    "SELECT symbol, source, gap_from, gap_to FROM dividend_event_coverage_gap "
    "WHERE symbol = ANY($1) AND source = ANY($2)"
)
_MASSIVE_EVENTS_SQL = (
    "SELECT symbol, ex_date, amount / prev_close AS dividend_yield, declared_on "
    f"FROM dividend_events WHERE source = '{dividends_mod.MASSIVE}' "
    "AND symbol = ANY($1) AND ex_date >= $2 AND ex_date < $3"
)
# Distributions in kind (todo 516, migration 718): a known value is a yield of its ex date, an
# unknown one breaks the series there.
_DISTRIBUTIONS_SQL = (
    "SELECT symbol, ex_date, unknown_reason IS NULL AS known, ratio, split_factor, "
    "parent_prev_close, parent_close, child_close FROM distribution_event_current "
    "WHERE symbol = ANY($1) AND ex_date >= $2 AND ex_date < $3"
)


def distribution_digest(rows: Sequence[Mapping]) -> str:
    """sha256 over _DISTRIBUTIONS_SQL rows, in any order: a run compares a snapshot's with the
    table's, so a load, correction or void after the capture is refused, not silently missed."""
    fields = dividends_mod.Parts._fields
    items = sorted(
        json.dumps(
            [r["symbol"], r["ex_date"].isoformat(), bool(r["known"])]
            + ([float(r[f]) for f in fields] if r["known"] else [])
        )
        for r in rows
    )
    return hashlib.sha256("\n".join(items).encode()).hexdigest()


# The writer's dispute parameters (dividends.DisputeRule), read once per snapshot and recorded in
# its manifest, so research applies the writer's definition and a snapshot stays reproducible.
_DISPUTE_RULE_KEYS = (
    "threshold.dividend_event.source_yield_rel_tolerance",
    "threshold.dividend_event.noise_margin",
)
_DIV_EVENTS_SQL = (
    "SELECT symbol, ex_date, yahoo_yield, ibkr_yield, ibkr_prev_close "
    "FROM dividend_events_reconciled WHERE symbol = ANY($1) AND ex_date >= $2 AND ex_date < $3"
)

# Data-quality pinning (todo 501): the content digest ranges the span touches and the latest
# bar_integrity verdict per subject and metric (integrity_monitor keeps every evaluation).
_DIGESTS_SQL = (
    "SELECT symbol, range_start, digest FROM bar_content_digest_current "
    "WHERE symbol = ANY($1) AND timeframe = $2 AND range_start < $3 AND range_end >= $4"
)
_VERDICTS_SQL = (
    "SELECT DISTINCT ON (subject, metric_name) subject, metric_name, passed "
    "FROM integrity_monitor WHERE monitor_type = 'bar_integrity' AND subject = ANY($1) "
    "ORDER BY subject, metric_name, evaluated_at DESC"
)

# instruments' universe eligibility columns (migration 337). universe_symbols accepts only these,
# so a column name never comes from caller text.
UNIVERSE_DIMENSIONS = ("compute_eligible", "compute_eligible_1d", "live_tradeable")
# The stage 2 point-in-time universes (todo 609 I1); read by membership_inputs, not by a flag.
MEMBERSHIP_UNIVERSES = (
    "universe_membership",
    "universe_membership_core",
    "universe_membership_5m",
    "universe_membership_5m_core",
)

# ts[ns UTC], o, c, v, then one array per requested optional bar field (high, low) in order.
Bars = dict[str, tuple[np.ndarray, ...]]


async def read_only_pool(dsn: str) -> asyncpg.Pool:
    return await create_pool(
        dsn,
        pool_name="research_read_only",
        min_size=1,
        max_size=_POOL_SIZE,
        server_settings={"default_transaction_read_only": "on"},
    )


async def _fetch_bars(pool, sql: str, sym: str, tf: str, lo: datetime, hi: datetime):
    """(symbol, bars tuple or None when the symbol has no bars in [lo, hi))."""
    rows = await pool.fetch(sql, sym, tf, lo, hi)
    if not rows:
        return sym, None
    ts, *values = zip(*rows)  # one pass over the records
    stamps = pd.DatetimeIndex(ts).tz_convert(UTC).tz_localize(None)
    return sym, (
        stamps.values.astype("datetime64[ns]"),
        *(np.array(x, dtype=float) for x in values),
    )


@dataclasses.dataclass(frozen=True)
class IntradayAxis:
    """An intraday grid's axis: its sessions (every trading day from the first to the last data
    day) and its slots (times of day on at least half of the days with data). One axis derived
    from a whole universe gives every chunk the same grid (todo 708: a chunk deriving its own
    skipped a session none of its names traded, and stack_grid refused it)."""

    sessions: np.ndarray  # datetime64[D], exchange-local dates
    slots: np.ndarray  # timedelta64[m], exchange-local times of day
    # Keys (date * 1440 + minute) at which some name has a finite close: the rows of a finer source's
    # clock that are valid. Not part of the manifest: a chunk panel takes its own `valid`.
    live: np.ndarray = dataclasses.field(default_factory=lambda: np.array([], np.int64))
    # The fetch window [lo, hi) the keys were read over; build_panel refuses an axis from another one.
    window: tuple[datetime, datetime] | None = None

    @classmethod
    def from_keys(
        cls,
        keys: np.ndarray,
        live: np.ndarray | None = None,
        window: tuple[datetime, datetime] | None = None,
    ) -> IntradayAxis:
        """From distinct (date, minute) keys, date * 1440 + minute in exchange-local time; `live`
        are the keys with a finite close in some name."""
        keys = np.unique(np.asarray(keys, dtype=np.int64))
        live = np.unique(np.asarray([] if live is None else live, dtype=np.int64))
        if not len(keys):  # no bars at all: an empty grid, as before
            return cls(np.array([], "datetime64[D]"), np.array([], "timedelta64[m]"), live, window)
        data_days = np.unique(keys // _MINUTES_PER_DAY).astype("datetime64[D]")
        tod_minutes, n_days_seen = np.unique(keys % _MINUTES_PER_DAY, return_counts=True)
        slots = tod_minutes[n_days_seen >= _SLOT_MIN_SESSION_SHARE * len(data_days)]
        return cls(_calendar_sessions(data_days), slots.astype("timedelta64[m]"), live, window)

    def timestamps(self) -> np.ndarray:
        """The grid's rows as naive-UTC datetime64[m]: every session x every slot."""
        local_rows = pd.DatetimeIndex(
            (self.sessions[:, None] + self.slots[None, :]).ravel()
        ).tz_localize(_EXCHANGE_TZ)
        return local_rows.tz_convert(UTC).tz_localize(None).values.astype("datetime64[m]")

    def valid(self) -> np.ndarray:
        """Which rows of `timestamps()` have a finite close in some name of the universe."""
        row_keys = (
            self.sessions.astype(np.int64)[:, None] * _MINUTES_PER_DAY
            + self.slots.astype(np.int64)[None, :]
        ).ravel()
        return np.isin(row_keys, self.live)

    def manifest(self) -> dict:
        """The axis a chunk panel was built on, for its manifest (lineage): its bytes depend on
        the whole universe's span and slots, not only on its own names' bars."""
        digest = hashlib.sha256(self.sessions.tobytes() + self.slots.tobytes()).hexdigest()
        return {
            "source": "universe",
            "first_session": str(self.sessions[0]) if len(self.sessions) else None,
            "last_session": str(self.sessions[-1]) if len(self.sessions) else None,
            "n_sessions": int(len(self.sessions)),
            "slots_minutes": [int(m) for m in self.slots.astype(np.int64)],
            "sha256": digest,
        }


def _calendar_sessions(data_days: np.ndarray) -> np.ndarray:
    """Every trading day from the first to the last data day (each data day must be one): the
    session axis of both clocks, so a day no symbol traded is a NaN row, never skipped."""
    _reject_non_trading_days(data_days)
    return _trading_days(data_days[0], data_days[-1])


def _local(stamps_utc: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(exchange-local dates as datetime64[D], times of day as timedelta64[m]) of UTC stamps."""
    local = pd.DatetimeIndex(stamps_utc).tz_localize(UTC).tz_convert(_EXCHANGE_TZ)
    dates = local.normalize().tz_localize(None).values.astype("datetime64[D]")
    return dates, (local - local.normalize()).values.astype("timedelta64[m]")


def _keys(dates: np.ndarray, tods: np.ndarray) -> np.ndarray:
    return np.unique(dates.astype(np.int64) * _MINUTES_PER_DAY + tods.astype(np.int64))


def session_keys(stamps_utc: np.ndarray) -> np.ndarray:
    """Distinct exchange-local (date, minute) keys of naive-UTC stamps: IntradayAxis.from_keys'
    input, small enough to accumulate over a whole universe."""
    return _keys(*_local(stamps_utc))


def build_grid(
    bars: Bars, tf: str, fields: tuple[str, ...] = (), axis: IntradayAxis | None = None
) -> Panel:
    """Pure: per-symbol bars -> a dense Panel on the session grid. Symbols keep input order.
    `fields` names the optional bar arrays each tuple carries after volume (high, low). `axis`
    (intraday only) is the universe's grid; without it the bars' own axis is used."""
    symbols = tuple(bars)
    if tf == "1d":
        if axis is not None:
            raise ValueError("an intraday axis was given for a 1d grid")
        stamps = {s: pd.DatetimeIndex(b[0]).tz_localize(UTC) for s, b in bars.items()}
        days = {
            s: ts.normalize().tz_localize(None).values.astype("datetime64[D]")
            for s, ts in stamps.items()
        }
        data_days = np.unique(np.concatenate(list(days.values())))
        if not len(data_days):
            raise ValueError(f"no 1d bar for any of {len(symbols)} symbols, from {symbols[0]!r}")
        sessions = _calendar_sessions(data_days)
        keys = {s: np.searchsorted(sessions, d) for s, d in days.items()}
        timestamps, bars_per_session, dropped = sessions, 1, 0
        slot_of = {s: np.zeros(len(d), dtype=int) for s, d in days.items()}
    else:
        dates, tods = {}, {}
        for s in symbols:
            dates[s], tods[s] = _local(np.asarray(bars[s][0]))
        if axis is None:
            axis = IntradayAxis.from_keys(
                np.concatenate([_keys(dates[s], tods[s]) for s in symbols] or [np.array([], int)])
            )
        elif symbols:  # a chunk with no bars at all is an all-NaN panel on the given axis
            outside = np.setdiff1d(np.concatenate(list(dates.values())), axis.sessions)
            if len(outside):
                raise ValueError(f"a bar on {outside[0]} lies outside the given intraday axis")
        sessions, slots = axis.sessions, axis.slots
        if not len(slots):
            raise ValueError(f"no intraday bars in the span: no {tf} grid to build")
        bars_per_session = len(slots)
        keys, slot_of, dropped = {}, {}, 0
        for s in symbols:
            on_grid = np.isin(tods[s], slots)
            dropped += int((~on_grid).sum())
            keys[s] = np.where(on_grid, np.searchsorted(sessions, dates[s]), -1)
            slot_of[s] = np.where(on_grid, np.searchsorted(slots, tods[s]), -1)
        timestamps = axis.timestamps()

    n, m = len(sessions) * bars_per_session, len(symbols)
    names = ("open", "close", "volume", *fields)
    arrays = {f: np.full((n, m), np.nan) for f in names}
    for j, s in enumerate(symbols):
        if len(bars[s]) != 1 + len(names):
            raise ValueError(f"{s}: {len(bars[s]) - 1} bar arrays for fields {names}")
        keep = keys[s] >= 0
        rows = keys[s][keep] * bars_per_session + slot_of[s][keep]
        if len(np.unique(rows)) != len(rows):
            raise ValueError(f"{s}: two bars map to one grid slot")
        for f, values in zip(names, bars[s][1:], strict=True):
            arrays[f][rows, j] = np.asarray(values, dtype=float)[keep]
    valid = np.isfinite(arrays["close"]).any(axis=1)
    return Panel(
        tf=tf,
        symbols=symbols,
        timestamps=timestamps,
        bars_per_session=bars_per_session,
        valid=valid,
        manifest={"dropped_off_grid_bars": dropped, "n_sessions": int(len(sessions))},
        **arrays,
    )


def sector_grid(
    sessions: np.ndarray, symbols: tuple[str, ...], traded: np.ndarray, rows: list[tuple]
) -> tuple[np.ndarray, list[list[str]]]:
    """Pure (plan 187-15): ([n_sessions, m] int16 index into the code table, the code table as
    [code, name] pairs sorted by code). `rows` are (symbol, sector code, sector name,
    valid_from, valid_to) assignments, half open [valid_from, valid_to). A session in which a
    name traded (`traded` [n_sessions, m]) must be covered by exactly one assignment, or this
    raises: a sector is never assumed for a session the classification history does not cover.
    A session the name did not trade is -1. Codes are point in time (a node's path never
    changes; a reparent mints a new code); the table's names are as read when S0 ran."""
    dates = np.asarray(sessions, dtype="datetime64[D]")
    table = sorted({(code, name) for _, code, name, _, _ in rows})
    index = {code: i for i, (code, _) in enumerate(table)}
    column = {sym: j for j, sym in enumerate(symbols)}
    out = np.full((len(dates), len(symbols)), -1, dtype=np.int16)
    covered = np.zeros(out.shape, dtype=np.int16)
    for sym, code, _name, valid_from, valid_to in rows:
        j = column.get(sym)
        if j is None:
            continue
        inside = dates >= np.datetime64(valid_from, "D")
        if valid_to is not None:
            inside &= dates < np.datetime64(valid_to, "D")
        out[inside, j] = index[code]
        covered[inside, j] += 1
    bad = traded & (covered != 1)
    if bad.any():
        i, j = np.argwhere(bad)[0]
        raise ValueError(
            f"sector_pit: {int(bad.sum())} traded (session, name) cells without exactly one SCH "
            f"classification, first {symbols[j]} on {dates[i]}"
        )
    return np.where(traded, out, -1).astype(np.int16), [list(t) for t in table]


def warmup_fetch_start(start: datetime, tf: str, sessions: int) -> datetime:
    """Plan 184-07 (B1c): where S0 starts fetching so `sessions` whole NYSE sessions precede
    `start`: the open of the `sessions`-th session before it (the session date's midnight UTC on
    1d, where bars are stamped by date). `sessions == 0` returns `start` unchanged."""
    if sessions < 0:
        raise ValueError(f"warmup_sessions must be >= 0, got {sessions}")
    if sessions == 0:
        return start
    day = start.date()
    window = sessions * 7 // 5 + 14  # calendar days; widened until enough sessions exist
    while True:
        before = [d for d in nyse_sessions(day - timedelta(days=window), day) if d < day]
        if len(before) >= sessions:
            break
        window *= 2
    first = before[-sessions]
    if tf == "1d":
        return datetime(first.year, first.month, first.day, tzinfo=UTC)
    return nyse_sessions(first, first)[first][0]


def traded_sessions(grid: Panel) -> np.ndarray:
    """bool [S, m]: the name has a closing price in at least one bar of the session."""
    return (
        np.isfinite(grid.close)
        .reshape(grid.n_sessions, grid.bars_per_session, len(grid.symbols))
        .any(axis=1)
    )


def decision_times(sessions: np.ndarray) -> np.ndarray:
    """datetime64[s] naive UTC [S]: each session's decision time for a point-in-time table read,
    the open of the next NYSE session (the target enters there, so a fact known by then is
    usable). The last session's next open comes from the calendar past the panel's end."""
    first = sessions[0].astype(date)
    last = sessions[-1].astype(date)
    calendar = nyse_sessions(first, last + timedelta(days=14))
    days = np.array(sorted(calendar), dtype="datetime64[D]")
    nxt = days[np.searchsorted(days, sessions, side="right")]
    return np.array(
        [calendar[d.astype(date)][0].replace(tzinfo=None) for d in nxt], dtype="datetime64[s]"
    )


def session_dates(panel: Panel) -> np.ndarray:
    """datetime64[D] [S], each session's exchange-local date (the dates build_grid keyed on)."""
    first = panel.timestamps[:: panel.bars_per_session]
    if panel.bars_per_session == 1:
        return np.asarray(first).astype("datetime64[D]")
    local = pd.DatetimeIndex(first).tz_localize(UTC).tz_convert(_EXCHANGE_TZ)
    return local.normalize().tz_localize(None).values.astype("datetime64[D]")


def utc(dt: datetime) -> datetime:
    """A naive bound is UTC; an explicit offset is kept."""
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


def _trading_days(first: np.datetime64, last: np.datetime64) -> np.ndarray:
    """Every trading day from `first` to `last` inclusive, on the calendar that
    `_reject_non_trading_days` checks against, so every data day is one of them."""
    calendar = get_market_calendar()
    span = np.arange(first, last + np.timedelta64(1, "D"), dtype="datetime64[D]")
    return np.array(
        [d for d in span if calendar.is_trading_day(_EXCHANGE, d.item())], dtype="datetime64[D]"
    )


def _reject_non_trading_days(sessions: np.ndarray) -> None:
    calendar = get_market_calendar()
    bad = [d for d in sessions.tolist() if not calendar.is_trading_day(_EXCHANGE, d)]
    if bad:
        raise ValueError(f"bars on {len(bad)} non-{_EXCHANGE}-trading dates, e.g. {bad[:5]}")


async def universe_symbols(dsn: str, dimension: str) -> list[str]:
    """Symbols whose instruments row has `dimension` true, sorted (a pinned universe query)."""
    if dimension not in UNIVERSE_DIMENSIONS:
        raise ValueError(f"unknown universe dimension {dimension!r}; one of {UNIVERSE_DIMENSIONS}")
    pool = await read_only_pool(dsn)
    try:
        rows = await pool.fetch(
            f"SELECT symbol FROM instruments WHERE {dimension} = true ORDER BY symbol"
        )
    finally:
        await pool.close()
    return [r["symbol"] for r in rows]


# Family 2's members' universe rule (docs/plans/2026-09-25-family2-overnight-intraday-
# prereg.md section 2, B3): current level-1 node EQ, no current
# international exposure tag. Pinned SQL, never built from caller text. The rule reads the
# classification as it stands today, so the universe is a survivor set (todo 809); the manifest
# states it through MEMBERS_UNIVERSE_BASIS, as for daily_unseen (today's eligibility flags).
MEMBERS_UNIVERSE_BASIS = {
    "us_session_equity": "current_classification",
    "daily_unseen": "current_flags",  # compute_eligible_1d and is_active as they stand today
}
_US_SESSION_EQUITY_SQL = """
SELECT ic.symbol
FROM instrument_classification ic
JOIN classification_node n ON n.scheme = ic.scheme AND n.code = ic.code
WHERE ic.scheme = 'indicagent_v1' AND ic.valid_to IS NULL AND n.path[1] = 'EQ'
  AND NOT EXISTS (
    SELECT 1 FROM instrument_tags t
    WHERE t.symbol = ic.symbol AND t.valid_to IS NULL
      AND t.tag IN ('intl_developed', 'intl_em')
  )
ORDER BY ic.symbol
"""


# The daily residual family's members' universe (docs/plans/2026-10-27-daily-residual-momentum-
# reversal-prereg.md section 2, B1): daily-eligible names created on or after the 2026-09-13
# screen, so none of the 231 symbols it measured, and none of the 13-symbol sleeve the
# 2026-09-24 TSMOM look read (scripts/research/determinism/config.py; two of them, EMLC and
# VIXY, were created after the cutoff). Pinned SQL, never built from caller text.
DAILY_UNSEEN_CUTOFF = "2026-09-13"
DAILY_SEEN_SLEEVE = (
    "GLD",
    "DBA",
    "DBB",
    "DBC",
    "URA",
    "TLT",
    "UUP",
    "VIXY",
    "EMLC",
    "HYG",
    "XOM",
    "DHI",
    "PGR",
)
# The screen ran on the 231 then-active instruments, all created before the cutoff. Every
# instrument created before it (253, active or not, 2026-10-27) is excluded; the rule is exact
# only while that set reproduces, so a different set (a rewritten created_at, a deleted row)
# refuses (B1). Deactivating a name never changes it.
DAILY_SEEN_BEFORE_CUTOFF_SHA256 = "60adb95610903c45b7f14700485ae8e6fec16c29b5b398368617b137eff5d3d2"
_DAILY_UNSEEN_SQL = """
SELECT symbol FROM instruments
WHERE compute_eligible_1d AND is_active AND created_at >= $1
  AND symbol <> ALL($2::text[])
ORDER BY symbol
"""
_DAILY_SEEN_SQL = """
SELECT symbol FROM instruments WHERE created_at < $1 ORDER BY symbol
"""


async def daily_unseen_symbols(dsn: str) -> list[str]:
    """The daily residual family's members' universe, sorted (B1). Raises when the screened
    names no longer reproduce exactly."""
    pool = await read_only_pool(dsn)
    try:
        await _seen_names(pool)
        cutoff = datetime.fromisoformat(DAILY_UNSEEN_CUTOFF).replace(tzinfo=UTC)
        rows = await pool.fetch(_DAILY_UNSEEN_SQL, cutoff, list(DAILY_SEEN_SLEEVE))
    finally:
        await pool.close()
    return [r["symbol"] for r in rows]


async def _seen_names(pool: asyncpg.Pool) -> list[str]:
    """Every instrument created before the 2026-09-13 screen, sorted; raises when the set no
    longer reproduces the pinned hash (B1)."""
    # Midnight UTC, whatever the session's TimeZone.
    cutoff = datetime.fromisoformat(DAILY_UNSEEN_CUTOFF).replace(tzinfo=UTC)
    seen = [r["symbol"] for r in await pool.fetch(_DAILY_SEEN_SQL, cutoff)]
    digest = hashlib.sha256("\n".join(seen).encode()).hexdigest()
    if digest != DAILY_SEEN_BEFORE_CUTOFF_SHA256:
        raise ValueError(
            f"the {len(seen)} instruments created before {DAILY_UNSEEN_CUTOFF} are not the pinned "
            "set: the daily_unseen rule no longer excludes the screen exactly (B1)"
        )
    return seen


async def _seen_names_exclusion(pool: asyncpg.Pool) -> list[str]:
    """The seen-name holdout (B-U): the screen's names plus the TSMOM sleeve, sorted."""
    return sorted({*await _seen_names(pool), *DAILY_SEEN_SLEEVE})


# Per timeframe, the reader this module offers for the corpus universe (check_ic_universe_aligned
# reads it): the membership on 1d, its 5m tier on the intraday timeframes (todo 609 blocker I2).
UNIVERSE_SOURCE: dict[str, Callable[..., Awaitable[Any]]] = {}


# Pinned exclusion lists a spec names by id (PanelSpec.universe_exclusion). The id is the only
# thing that comes from the spec; the list is read by pinned SQL and its hash is recorded.
EXCLUSIONS: dict[str, Callable[[asyncpg.Pool], Awaitable[list[str]]]] = {
    "seen_names": _seen_names_exclusion
}


@dataclasses.dataclass(frozen=True)
class MembershipInputs:
    """What a membership panel needs from the database, read once and pinned in the manifest."""

    symbols: list[str]  # the panel's columns, sorted: every name ever a member, less exclusions
    members_by_as_of: dict[date, frozenset[str]]  # per built month-end, exclusions removed
    manifest: dict  # rule id, ledger months and last as_of, exclusion id, size and hash
    # each member's median dollar volume per month-end, read only under an eligibility predicate
    dollar_volume_by_as_of: dict[date, dict[str, float]] | None = None


_MEMBER_ROWS_SQL = "SELECT as_of, symbol FROM universe_membership ORDER BY as_of, symbol"
_MEMBER_FACT_ROWS_SQL = (
    "SELECT as_of, symbol, security_type, median_dollar_volume, close FROM universe_membership "
    "ORDER BY as_of, symbol"
)
# The 5m tier rows (amendment 2026-11-15) share their predicate with the corpus's tier list
# (universe_membership.TIER_5M_PREDICATE), so the corpus and the IC panel read one tier.
_TIER_ROWS_SQL = universe_membership.TIER_MEMBER_ROWS_SQL


async def membership_inputs(
    dsn: str,
    universe: str,
    *,
    start: str | None = None,
    end_exclusive: str | None = None,
    exclusion: str | None = None,
    eligibility: Eligibility | None = None,
) -> MembershipInputs:
    """The point-in-time membership for a `universe_membership*` spec.

    Refuses an empty ledger and a ledger whose rule ids are off the schedule (the corpus universe
    refuses the same). The core universe keeps the
    names that are members at 90 percent or more of the built month-ends inside the span (which
    it then requires: `start` and `end_exclusive`). A pinned
    exclusion is dropped from both the columns and every month's members, and its id, size and
    hash go into the manifest, so the exclusion is inside the snapshot hash. A spec's
    `eligibility` predicate narrows every month's members (before the core share and the
    columns) and goes into the manifest the same way.
    """
    if universe not in MEMBERSHIP_UNIVERSES:
        raise ValueError(f"{universe!r} is not a membership universe: {MEMBERSHIP_UNIVERSES}")
    if exclusion is not None and exclusion not in EXCLUSIONS:
        raise ValueError(f"unknown universe exclusion {exclusion!r}; one of {sorted(EXCLUSIONS)}")
    pool = await read_only_pool(dsn)
    try:
        ledger = [
            (r["as_of"], r["rule_id"])
            for r in await pool.fetch(universe_membership.LEDGER_ROWS_SQL)
        ]
        if not ledger:
            raise ValueError(
                "universe_membership has no built month-end; run "
                "services.universe_membership_writer before a membership panel"
            )
        if problem := universe_membership.ledger_rule_problem(ledger):
            raise ValueError(f"universe_membership_build is off its rule schedule: {problem}")
        months, last = len(ledger), ledger[-1][0]
        rule_id = universe_membership.ledger_rule_label(ledger)
        built = [as_of for as_of, _ in ledger]
        if eligibility is not None:
            rows = await pool.fetch(_MEMBER_FACT_ROWS_SQL)
        else:
            rows = await pool.fetch(_TIER_ROWS_SQL if "_5m" in universe else _MEMBER_ROWS_SQL)
        excluded = [] if exclusion is None else await EXCLUSIONS[exclusion](pool)
    finally:
        await pool.close()
    drop = set(excluded)
    if eligibility is None:
        by_month: dict[date, set[str]] = {as_of: set() for as_of in built}
        for r in rows:
            by_month[r["as_of"]].add(r["symbol"])
        members = {as_of: frozenset(names) - drop for as_of, names in by_month.items()}
    else:
        walked = membership.eligible_members(
            (
                (r["as_of"], r["symbol"], r["security_type"], r["median_dollar_volume"], r["close"])
                for r in rows
            ),
            built,
            **eligibility.model_dump(),
        )
        members = {as_of: names - drop for as_of, names in walked.items()}
    if universe.endswith("_core"):
        if start is None or end_exclusive is None:
            raise ValueError(
                "the core universe is defined over a span: pass start and end_exclusive"
            )
        in_span = {
            as_of: names
            for as_of, names in members.items()
            if date.fromisoformat(start) <= as_of < date.fromisoformat(end_exclusive)
        }
        if not in_span:
            raise ValueError(f"no built month-end inside {start} to {end_exclusive}")
        core = membership.core_symbols(in_span)
        members = {as_of: names & core for as_of, names in members.items()}
    symbols = sorted(set().union(*members.values()))
    # The member rows themselves are pinned, not only their count: a ledger rebuilt under the same
    # rule id and months but with different rows is a different universe (ic_measure's unit
    # identity reads this; a research snapshot also holds the mask in its content hash).
    rows_digest = hashlib.sha256(
        "\n".join(
            f"{a.isoformat()}|{s}" for a in sorted(members) for s in sorted(members[a])
        ).encode()
    ).hexdigest()
    manifest = {
        "membership": {
            "universe": universe,
            "rule_id": rule_id,
            "built_months": int(months),
            "last_as_of": last.isoformat(),
            "members_sha256": rows_digest,
            "exclusion": exclusion,
            "excluded_names": len(excluded),
            "exclusion_sha256": (
                hashlib.sha256("\n".join(excluded).encode()).hexdigest() if exclusion else None
            ),
        }
    }
    if eligibility is not None:
        manifest["membership"]["eligibility"] = eligibility.model_dump(mode="json")
    dollar_volume: dict[date, dict[str, float]] | None = None
    if eligibility is not None:
        dollar_volume = {as_of: {} for as_of in members}
        for r in rows:
            if r["symbol"] in members.get(r["as_of"], ()):
                dollar_volume[r["as_of"]][r["symbol"]] = r["median_dollar_volume"]
    return MembershipInputs(symbols, members, manifest, dollar_volume)


UNIVERSE_SOURCE["1d"] = UNIVERSE_SOURCE["5m"] = membership_inputs


async def us_session_equity_symbols(dsn: str) -> list[str]:
    """The members' universe rule's names, sorted (B3)."""
    pool = await read_only_pool(dsn)
    try:
        rows = await pool.fetch(_US_SESSION_EQUITY_SQL)
    finally:
        await pool.close()
    return [r["symbol"] for r in rows]


# ---------------------------------------------------------------------------
# Plan 184-08: feature and kernel members on source timeframes
# ---------------------------------------------------------------------------

_TF_MINUTES = {**clock.TF_MINUTES, clock.DAILY_TF: _MINUTES_PER_DAY}
PROBE_SYMBOLS = 3


@dataclasses.dataclass(frozen=True)
class MemberSourceRequest:
    """One research member's source input: a stored feature column or a research kernel."""

    member: str
    kind: Literal["feature", "kernel"]
    column: str
    windows: Mapping[str, int] | None
    max_age_rows: int
    max_gap_rows: int | None
    coverage_floor: float | None


@dataclasses.dataclass(frozen=True)
class SourceRequest:
    """All members reading one source timeframe, with that tf's one config-hash pin."""

    tf: str
    pinned_config_projection_hash: str
    members: tuple[MemberSourceRequest, ...]
    need_high_low: bool


def _check_requests(sources: Sequence[SourceRequest], registry) -> None:
    """Refuse every bad column before any SQL is sent."""
    seen = set()
    for req in sources:
        if req.tf not in _TF_MINUTES:
            raise ValueError(f"unknown source tf {req.tf!r}")
        if req.tf in seen:
            raise ValueError(f"two source requests for tf {req.tf}: one pin per tf")
        seen.add(req.tf)
        stored = [m.column for m in req.members if m.kind == "feature"]
        if stored:
            try:
                feature_inputs.check_columns(sorted(set(stored)), registry, req.tf)
            except feature_inputs.FeatureInputRefused as error:
                raise ValueError(str(error)) from error
        for m in req.members:
            if m.kind == "kernel" and m.max_gap_rows is None:
                raise ValueError(f"kernel member {m.member} needs max_gap_rows")


async def _tf_configs(
    pool, sources: Sequence[SourceRequest], symbols: Sequence[str], spans, registry
) -> dict[str, dict]:
    """tf -> {"block": provenance block, "config": FeatureFactoryConfig}; `spans` maps tf to its
    (start, end). Refuses (B1f, B1j) before any bar or feature row is fetched."""
    out = {}
    for req in sorted(sources, key=lambda r: r.tf):
        start, end = spans[req.tf]
        rows = await pool.fetch(
            feature_inputs.PROVENANCE_SQL,
            feature_inputs.FEATURE_TABLE,
            req.tf,
            start,
            end,
        )
        batches = [dict(r) for r in rows]
        try:
            block = feature_inputs.provenance_pin(
                batches,
                symbols=sorted(symbols),
                span_start=start,
                span_end=end,
                pinned_config_projection_hash=req.pinned_config_projection_hash,
            )
            feature_inputs.refuse_regime_columns(
                [m.column for m in req.members if m.kind == "feature"], registry, batches
            )
            out[req.tf] = {"block": block, "config": feature_inputs.feature_config(block)}
        except feature_inputs.FeatureInputRefused as error:
            raise ValueError(str(error)) from error
    return out


async def source_configs(
    dsn: str,
    sources: Sequence[SourceRequest],
    start: str,
    end: str,
    *,
    symbols: Sequence[str],
) -> dict[str, dict]:
    """The verified provenance block and FeatureFactoryConfig per source tf over [start, end),
    before any bar is fetched, so the runner can compute member memory and the warmup prefix
    from them (184-09). `symbols` are the names the provenance must cover."""
    registry = default_registry()
    _check_requests(sources, registry)
    lo, hi = utc(datetime.fromisoformat(start)), utc(datetime.fromisoformat(end))
    pool = await read_only_pool(dsn)
    try:
        return await _tf_configs(
            pool, sources, symbols, {r.tf: (lo, hi) for r in sources}, registry
        )
    finally:
        await pool.close()


@dataclasses.dataclass
class _Ctx:
    pool: Any
    registry: Any
    book: Panel
    book_closes: np.ndarray
    scored_lo: datetime
    hi: datetime
    warmup_sessions: int
    chunk: int
    column_block: int
    spill: Path


def _spill(ctx: _Ctx, name: str, array: np.ndarray) -> np.ndarray:
    """One finished array, written to the spill directory and returned memory-mapped (T9b), so
    S0 frees it before the next block. np.save of the memmap writes the same header and body
    as np.save of the array, so the snapshot bytes do not move. An empty array cannot be mapped
    and stays in memory."""
    if array.size == 0:
        return array
    path = ctx.spill / f"{name}.npy"
    if path.exists():
        raise ValueError(f"S0 spill already holds {name}")
    np.save(path, array, allow_pickle=False)
    return np.load(path, mmap_mode="r", allow_pickle=False)


def _scored_rows(grid_ts: np.ndarray, scored_lo: datetime) -> np.ndarray:
    cut = np.datetime64(scored_lo.astimezone(UTC).replace(tzinfo=None), "ns")
    return np.asarray(grid_ts).astype("datetime64[ns]") >= cut


def _floors(members: Sequence[MemberSourceRequest], key) -> dict[str, float | None]:
    """The strictest declared coverage floor per key (None when no member declares one)."""
    out: dict[str, float | None] = {}
    for m in members:
        floor = m.coverage_floor
        current = out.get(key(m))
        out[key(m)] = (
            floor if current is None else (current if floor is None else max(current, floor))
        )
    return out


def _check_rows_inside_provenance(rows, tried: dict) -> None:
    """B1f on the fetched feature rows: none precedes its symbol's provenance floor (R19)."""
    try:
        feature_inputs.check_rows_inside_provenance(rows, tried["block"]["symbol_floors"])
    except feature_inputs.FeatureInputRefused as error:
        raise ValueError(str(error)) from error


def _block_info(tf: str, kind: str, tried: dict) -> dict:
    return {
        "tf": tf,
        "relation": kind,
        "config_hash": tried["block"]["projection_hash"],
        "projection": tried["block"]["projection"],
        "provenance": tried["block"],
    }


def _feature_rows_to_grid(
    rows, grid: Panel, symbols, columns, registry, config, scored, scored_lo: datetime
):
    """Scatter, mask warmup and return {column: float32 [n, k]}, present, counts, per-column
    manifest pieces. Pure over fetched rows. A stored row inside the scored span that lands on
    no grid slot refuses (todo 588 m2): its value was dropped from a counted test."""
    arrays, unmatched = feature_inputs.scatter_rows(rows, grid.timestamps, symbols, columns)
    if unmatched:
        cut = np.datetime64(scored_lo.astimezone(UTC).replace(tzinfo=None), "ns")
        lost = feature_inputs.unmatched_since(rows, grid.timestamps, symbols, cut)
        if lost:
            raise ValueError(
                f"{lost} stored feature rows inside the scored span match no grid slot (B1e)"
            )
    present = feature_inputs.present_mask(rows, grid.timestamps, symbols)
    masked, warm = {}, {}
    for column in columns:
        memory = feature_inputs.column_memory_bars(column, config, registry, grid.tf)
        masked[column], warm[column] = feature_inputs.warmup_mask(
            arrays[column], memory, present=present
        )
    return masked, present & scored[:, None], unmatched, warm


async def _whole_source(
    ctx: _Ctx, req: SourceRequest, tried: dict
) -> tuple[dict, dict, Panel | None]:
    """A source at the book's clock or coarser: its arrays on its own grid (the book's when equal)
    and its manifest block; the child panel is returned for the caller to save."""
    tf, config = req.tf, tried["config"]
    symbols = ctx.book.symbols
    if tf == ctx.book.tf:
        grid, child = ctx.book, None
    else:
        grid = await _read_source_grid(ctx, tf, req.need_high_low, symbols)
        child = grid
    lo = warmup_fetch_start(ctx.scored_lo, tf, ctx.warmup_sessions)
    scored = _scored_rows(grid.timestamps, ctx.scored_lo)
    arrays: dict[str, np.ndarray] = {}
    info = _block_info(tf, "equal" if child is None else "coarser", tried)
    info["columns"], info["unmatched_rows"] = {}, 0
    if any(m.kind == "feature" for m in req.members):
        arrays.update(await _stream_stored(ctx, req, tried, grid, lo, scored, info))
    for m in (k for k in req.members if k.kind == "kernel"):
        result = _run_kernel(grid, m, config, req.need_high_low)
        values = result.values[m.column]
        cov = None
        if m.coverage_floor is not None:
            present = np.isfinite(np.asarray(grid.close)) & scored[:, None]
            cov = _coverage(
                feature_inputs.symbol_counts(values, symbols, present=present),
                m.column,
                tf,
                m.coverage_floor,
            )
        arrays[f"kernel__{tf}__{m.member}"] = _spill(ctx, f"kernel__{tf}__{m.member}", values)
        info["columns"][m.member] = {
            "memory_bars": result.memory_bars[m.column],
            "gap_masked": result.gap_masked[m.column],
            "warmup_masked": result.warmup_masked[m.column],
            "coverage": cov,
        }
    return arrays, info, child


async def _stream_stored(
    ctx: _Ctx, req: SourceRequest, tried: dict, grid: Panel, lo: datetime, scored, info: dict
) -> dict[str, np.ndarray]:
    """A whole source's stored-feature arrays, streamed (todo 442 plan 2 T9b): the columns in
    blocks of ctx.column_block, each block in symbol chunks of ctx.chunk, every finished column
    spilled and returned memory-mapped. One REPEATABLE READ READ ONLY transaction on one
    connection serves every fetch, so all K columns come from one MVCC snapshot as the single
    statement did; R19's row check runs on every fetch. Every cell depends only on its own
    (symbol, bar_ts) row and that symbol's row presence, and feature_select_sql has no NULL
    filter, so the arrays and the manifest pieces equal the one-pass values: warmup counts and
    coverage counts sum or concatenate over chunks, and unmatched_rows (the same rows in every
    block) is block 0's sum, checked on every later block."""
    tf, registry, config = req.tf, ctx.registry, tried["config"]
    symbols = list(ctx.book.symbols)
    stored = [m for m in req.members if m.kind == "feature"]
    columns = sorted({m.column for m in stored})
    floors = _floors(stored, lambda m: m.column)
    # an empty symbol list still issues one read, as the single statement did
    chunks = [slice(i, i + ctx.chunk) for i in range(0, max(len(symbols), 1), ctx.chunk)]
    shape = (len(grid.timestamps), len(symbols))
    arrays: dict[str, np.ndarray] = {}
    unmatched_first: int | None = None
    async with ctx.pool.acquire() as conn:
        async with conn.transaction(isolation="repeatable_read", readonly=True):
            for b in range(0, len(columns), ctx.column_block):
                block = columns[b : b + ctx.column_block]
                sql = feature_inputs.feature_select_sql(block, registry, tf=tf)
                acc = {c: np.full(shape, np.nan, dtype=np.float32) for c in block}
                counts: dict[str, list[SymbolCounts]] = {c: [] for c in block}
                warm = {c: {"memory_bars": 0, "masked_rows": 0, "masked_finite": 0} for c in block}
                unmatched = 0
                for sl in chunks:
                    names = symbols[sl]
                    rows = await conn.fetch(sql, tf, names, lo, ctx.hi)
                    _check_rows_inside_provenance(rows, tried)
                    masked, present, miss, w = _feature_rows_to_grid(
                        rows, grid, names, block, registry, config, scored, ctx.scored_lo
                    )
                    del rows
                    unmatched += miss
                    for c in block:
                        acc[c][:, sl] = masked[c]
                        if floors[c] is not None:
                            counts[c] += feature_inputs.symbol_counts(
                                masked[c], names, present=present
                            )
                        for key, v in w[c].items():
                            warm[c][key] = v if key == "memory_bars" else warm[c][key] + v
                    del masked, present
                if unmatched_first is None:
                    unmatched_first = info["unmatched_rows"] = unmatched
                elif unmatched != unmatched_first:
                    raise ValueError(
                        f"{tf} column block {block[0]}.. matched {unmatched} unmatched rows, "
                        f"block 0 {unmatched_first}: the blocks read different rows"
                    )
                for c in block:
                    floor = floors[c]
                    cov = None if floor is None else _coverage(counts[c], c, tf, floor)
                    info["columns"][c] = {"warmup": warm[c], "coverage": cov}
                    name = feature_inputs.feature_array_name(tf, c)
                    arrays[name] = _spill(ctx, name, acc.pop(c))
    return arrays


def _coverage(counts, column: str, tf: str, floor: float) -> dict:
    try:
        return feature_inputs.coverage_from_counts(counts, feature=column, tf=tf, floor=floor)
    except feature_inputs.FeatureInputRefused as error:
        raise ValueError(str(error)) from error


def _run_kernel(grid: Panel, m: MemberSourceRequest, config, need_high_low: bool):
    try:
        return kernel_source.kernel_source(
            grid,
            [m.column],
            dict(m.windows or {}),
            config,
            max_gap_rows=int(m.max_gap_rows),  # type: ignore[arg-type]
            high=grid.high if need_high_low else None,
            low=grid.low if need_high_low else None,
        )
    except kernel_source.KernelSourceRefused as error:
        raise ValueError(str(error)) from error


def _source_fields(need_high_low: bool) -> tuple[str, ...]:
    return panel_mod.OPTIONAL_BAR_FIELDS if need_high_low else ()


def _bars_sql(fields: tuple[str, ...]) -> str:
    return _BARS_SQL.format(extra="".join(f", {f}" for f in fields))


def _empty_bars(n_fields: int):
    return (np.array([], dtype="datetime64[ns]"), *(np.array([]) for _ in range(3 + n_fields)))


async def _read_source_grid(ctx: _Ctx, tf: str, need_high_low: bool, symbols) -> Panel:
    """The source grid for exactly the book's symbols (a name without source bars is a NaN
    column), with closes_at."""
    fields = _source_fields(need_high_low)
    lo = warmup_fetch_start(ctx.scored_lo, tf, ctx.warmup_sessions)
    sql = _bars_sql(fields)
    got = dict(
        await asyncio.gather(*(_fetch_bars(ctx.pool, sql, s, tf, lo, ctx.hi) for s in symbols))
    )
    bars = {s: got[s] if got[s] is not None else _empty_bars(len(fields)) for s in symbols}
    grid = build_grid(bars, tf, fields)
    closes = clock.closes_at(grid.timestamps, grid.valid, tf, grid.bars_per_session)
    return dataclasses.replace(grid, closes_at=closes)


async def _finer_source(ctx: _Ctx, req: SourceRequest, tried: dict) -> tuple[dict, dict]:
    """A source finer than the book: per symbol chunk, its values on the source clock, reduced to
    the int32 source-row index align_index produced plus the referenced source rows and values.
    No aligned value array is persisted (S2b replays the index)."""
    tf, registry, config = req.tf, ctx.registry, tried["config"]
    symbols, m_book = ctx.book.symbols, len(ctx.book.symbols)
    fields = _source_fields(req.need_high_low)
    lo = warmup_fetch_start(ctx.scored_lo, tf, ctx.warmup_sessions)
    sql = _bars_sql(fields)
    chunks = [symbols[i : i + ctx.chunk] for i in range(0, m_book, ctx.chunk)]

    # pass 1: the one grid axis (todo 715: the same IntradayAxis the target chunks share)
    axis = await _universe_axis(ctx.pool, symbols, tf, lo, ctx.hi, ctx.chunk)
    if not len(axis.slots):
        raise ValueError(f"no intraday bars in the span for the {tf} source: no grid to build")
    src_ts, src_valid = axis.timestamps(), axis.valid()
    src_closes = clock.closes_at(src_ts, src_valid, tf, len(axis.slots))
    scored = _scored_rows(src_ts, ctx.scored_lo)
    n_src, n_book = len(src_ts), len(ctx.book_closes)

    stored = [m for m in req.members if m.kind == "feature"]
    columns = sorted({m.column for m in stored})
    feature_sql = feature_inputs.feature_select_sql(columns, registry, tf=tf) if columns else None
    floors_col = _floors(stored, lambda m: m.column)
    floors_kernel = {m.member: m.coverage_floor for m in req.members if m.kind == "kernel"}
    counts: dict[str, list[SymbolCounts]] = {k: [] for k in (*columns, *floors_kernel)}
    warm = {k: {"memory_bars": 0, "masked_rows": 0, "masked_finite": 0} for k in columns}
    kernel_info = {m: {"gap_masked": 0, "warmup_masked": 0} for m in floors_kernel}
    unmatched = 0
    idx = {m.member: np.full((n_book, m_book), -1, dtype=np.int32) for m in req.members}
    pieces: dict[str, list] = {m.member: [] for m in req.members}
    probe = (
        np.full((n_src, min(PROBE_SYMBOLS, m_book), 5), np.nan)
        if any(m.kind == "kernel" for m in req.members)
        else None
    )
    col0 = 0
    for chunk in chunks:
        got = dict(
            await asyncio.gather(*(_fetch_bars(ctx.pool, sql, s, tf, lo, ctx.hi) for s in chunk))
        )
        bars = {s: got[s] if got[s] is not None else _empty_bars(len(fields)) for s in chunk}
        grid = dataclasses.replace(build_grid(bars, tf, fields, axis), valid=src_valid)
        sl = slice(col0, col0 + len(chunk))
        values: dict[str, np.ndarray] = {}
        if feature_sql:
            rows = await ctx.pool.fetch(feature_sql, tf, list(chunk), lo, ctx.hi)
            _check_rows_inside_provenance(rows, tried)
            masked, present, miss, w = _feature_rows_to_grid(
                rows, grid, chunk, columns, registry, config, scored, ctx.scored_lo
            )
            unmatched += miss
            for c in columns:
                values[c] = masked[c]
                counts[c] += feature_inputs.symbol_counts(masked[c], chunk, present=present)
                for key, v in w[c].items():
                    warm[c][key] = v if key == "memory_bars" else warm[c][key] + v
        for m in req.members:
            if m.kind == "kernel":
                result = _run_kernel(grid, m, config, req.need_high_low)
                arr = result.values[m.column]
                kernel_info[m.member]["gap_masked"] += result.gap_masked[m.column]
                kernel_info[m.member]["warmup_masked"] += result.warmup_masked[m.column]
                kernel_info[m.member]["memory_bars"] = result.memory_bars[m.column]
                present = np.isfinite(np.asarray(grid.close)) & scored[:, None]
                counts[m.member] += feature_inputs.symbol_counts(arr, chunk, present=present)
            else:
                arr = values[m.column]
            ix = align.align_index(np.isfinite(arr), src_closes, ctx.book_closes, m.max_age_rows)
            idx[m.member][:, sl] = ix
            rows_c = np.unique(ix[ix >= 0])
            pieces[m.member].append((sl, rows_c, arr[rows_c]))
        if probe is not None:
            for j in range(col0, min(col0 + len(chunk), probe.shape[1])):
                k = j - col0
                hl = (grid.high[:, k], grid.low[:, k]) if req.need_high_low else (None, None)
                for f, col in enumerate(
                    (grid.open[:, k], hl[0], hl[1], grid.close[:, k], grid.volume[:, k])
                ):
                    if col is not None:
                        probe[:, j, f] = col
        col0 += len(chunk)

    info = _block_info(tf, "finer", tried)
    info["columns"], info["unmatched_rows"] = {}, unmatched
    for c in columns:
        info["columns"][c] = {
            "warmup": warm[c],
            "coverage": (
                _coverage(counts[c], c, tf, floors_col[c]) if floors_col[c] is not None else None
            ),
        }
    for name, floor in floors_kernel.items():
        info["columns"][name] = {
            **kernel_info[name],
            "coverage": _coverage(counts[name], name, tf, floor) if floor is not None else None,
        }
    info["members"] = {m.member: {"max_age_rows": m.max_age_rows} for m in req.members}
    arrays: dict[str, np.ndarray] = {f"src_ts__{tf}": src_ts, f"src_valid__{tf}": src_valid}
    for m in req.members:
        used = [p[1] for p in pieces[m.member]]
        union_rows = np.unique(np.concatenate(used)) if used else np.zeros(0, dtype=np.int64)
        ref = np.full((len(union_rows), m_book), np.nan, dtype=np.float32)
        for sl, rows_c, vals in pieces[m.member]:
            ref[np.searchsorted(union_rows, rows_c), sl] = vals
        arrays[f"idx__{m.member}"] = idx[m.member]
        arrays[f"ref_rows__{m.member}"] = union_rows.astype(np.int32)
        arrays[f"ref_values__{m.member}"] = ref
    if probe is not None:
        arrays[f"probe_bars__{tf}"] = probe
        info["probe_symbols"] = list(symbols[: probe.shape[1]])
    return arrays, info


def verify_sources(book_path: Path) -> dict[str, Path]:
    """Re-verify every child source dir against the digest the book manifest recorded; returns
    tf -> dir. A changed byte in a child raises."""
    book_path = Path(book_path)
    sources = store.read_meta(book_path)["manifest"].get("sources", {})
    out = {}
    for tf, info in sorted(sources.items()):
        if "dir" not in info:
            continue
        path = book_path.parent / info["dir"]
        if store.verify(path) != info["sha256"]:
            raise ValueError(f"source {tf} digest differs from the book manifest")
        out[tf] = path
    return out


async def _universe_axis(
    pool, symbols: Sequence[str], tf: str, lo: datetime, hi: datetime, chunk: int
) -> IntradayAxis:
    """The intraday axis of `symbols` over [lo, hi): each chunk's distinct bar times, read
    server-side `chunk` names at a time and kept only as (date, minute) keys (todos 708 and 715)."""
    keys = np.array([], np.int64)  # deduplicated as it grows: one session's keys, not all bars
    live = np.array([], np.int64)
    ordered = sorted(symbols)
    for i in range(0, len(ordered), chunk):
        rows = await pool.fetch(_CHUNK_STAMPS_SQL, ordered[i : i + chunk], tf, lo, hi)
        if not rows:
            continue
        stamps = pd.DatetimeIndex([r["timestamp"] for r in rows]).tz_convert(UTC).tz_localize(None)
        finite = np.array([r["finite"] for r in rows], dtype=bool)
        keys = np.union1d(keys, session_keys(stamps.values))
        live = np.union1d(live, session_keys(stamps.values[finite]))
    return IntradayAxis.from_keys(keys, live, (lo, hi))


async def intraday_axis(
    dsn: str,
    *,
    symbols: Sequence[str],
    tf: str,
    start: str,
    end_exclusive: str,
    chunk: int,
    warmup_sessions: int = 0,
) -> IntradayAxis:
    """The one intraday axis of a universe that is built in symbol chunks (todo 708), over the same
    window build_panel fetches (the axis records it, and build_panel refuses another). Every chunk
    panel built on it shares the sessions and the slots, so stack_grid never meets a chunk that
    skipped a session or chose other slots."""
    if tf == "1d":
        raise ValueError("intraday_axis is for intraday timeframes; 1d is calendar-complete")
    scored_lo, hi = (utc(datetime.fromisoformat(x)) for x in (start, end_exclusive))
    lo = warmup_fetch_start(scored_lo, tf, warmup_sessions)
    began = time.monotonic()
    pool = await read_only_pool(dsn)
    try:
        axis = await _universe_axis(pool, symbols, tf, lo, hi, chunk)
    finally:
        await pool.close()
    logger.info(
        "snapshot.intraday_axis_built",
        tf=tf,
        names=len(symbols),
        chunks=-(-len(symbols) // chunk),
        sessions=len(axis.sessions),
        slots=len(axis.slots),
        seconds=round(time.monotonic() - began, 1),
    )
    return axis


async def build_panel(
    dsn: str,
    out_dir: Path,
    *,
    symbols: list[str],
    tf: str,
    start: str,
    end_exclusive: str,
    manifest_extra: dict | None = None,
    dividends: bool = False,
    fields: tuple[str, ...] = (),
    warmup_sessions: int = 0,
    sources: Sequence[SourceRequest] | None = None,
    membership_inputs: MembershipInputs | None = None,
    axis: IntradayAxis | None = None,
    window_min_bar_share: float | None = None,
    suspect_yield: float | None = None,
) -> Path:
    """Fetch, grid, and write a content-hashed panel directory; returns its path.
    `manifest_extra` (for example the universe dimension) is merged into the manifest.
    `dividends` also captures the per-session dividend grid a total-return spec needs, so the
    snapshot hash covers the dividend facts the run used. `fields` (PanelSpec.fields) adds the
    high and low arrays and each name's point-in-time sector; without it the bytes are those of
    every earlier snapshot. `fields` may also name closes_at (each row's availability time,
    plan 184-07 B1b). `warmup_sessions` fetches that many NYSE sessions before `start` so
    declared member memory is filled at the first scored row (B1c); the manifest records
    fetch_start and scored_start, and 0 writes the bytes of every earlier snapshot. `sources`
    (plan 184-08) adds each source tf's gated feature and kernel inputs under the one verified
    config per tf: arrays of a source at or coarser than the book's clock (a child dir per coarser
    tf), and for a finer source compact evidence plus an align_index source-row index. Without
    `sources` the bytes are those of every earlier snapshot. `membership_inputs` (todo 609 I1)
    adds the per-session member mask and the rule, ledger and exclusion to the manifest; without
    it the bytes are those of every earlier snapshot. `axis` (intraday, todo 708) is the grid a
    chunked build shares, from `intraday_axis` over the whole universe. With `sources`, a whole
    source's finished stored-feature and kernel arrays stream through a spill directory under
    `out_dir` (T9b), removed on success and on any refusal; it is never part of a snapshot.
    `window_min_bar_share` (a 1d spec's target_window, todo 442) adds the window_price array from
    session_window_price (window_source). `suspect_yield` is the spec's, needed with `dividends`
    once a symbol has a distribution in kind (dividends.is_the_distribution)."""
    spill = None
    if sources:
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        spill = Path(tempfile.mkdtemp(dir=out_dir, prefix=_SPILL_PREFIX))
    try:
        return await _build_panel(
            dsn,
            out_dir,
            spill,
            symbols=symbols,
            tf=tf,
            start=start,
            end_exclusive=end_exclusive,
            manifest_extra=manifest_extra,
            dividends=dividends,
            fields=fields,
            warmup_sessions=warmup_sessions,
            sources=sources,
            membership_inputs=membership_inputs,
            axis=axis,
            window_min_bar_share=window_min_bar_share,
            suspect_yield=suspect_yield,
        )
    finally:
        if spill is not None:
            shutil.rmtree(spill, ignore_errors=True)


async def _build_panel(
    dsn: str,
    out_dir: Path,
    spill: Path | None,
    *,
    symbols: list[str],
    tf: str,
    start: str,
    end_exclusive: str,
    manifest_extra: dict | None = None,
    dividends: bool = False,
    fields: tuple[str, ...] = (),
    warmup_sessions: int = 0,
    sources: Sequence[SourceRequest] | None = None,
    membership_inputs: MembershipInputs | None = None,
    axis: IntradayAxis | None = None,
    window_min_bar_share: float | None = None,
    suspect_yield: float | None = None,
) -> Path:
    if window_min_bar_share is not None and tf != "1d":
        raise ValueError(f"the window price is daily, not {tf}")
    if axis is not None and tf == "1d":
        raise ValueError("an intraday axis was given for a 1d panel")
    registry = default_registry()
    sources = tuple(sources or ())
    _check_requests(sources, registry)
    unknown = set(fields) - {
        *panel_mod.OPTIONAL_BAR_FIELDS,
        panel_mod.SECTOR_PIT,
        panel_mod.CLOSES_AT,
        panel_mod.SHORT_INTEREST_LEVEL,
        panel_mod.SHORT_INTEREST_CHANGE,
    }
    if unknown:
        raise ValueError(f"unknown panel fields: {sorted(unknown)}")
    want_high_low = any(r.need_high_low and r.tf == tf for r in sources)
    bar_fields = tuple(f for f in panel_mod.OPTIONAL_BAR_FIELDS if f in fields or want_high_low)
    bars_sql = _BARS_SQL.format(extra="".join(f", {f}" for f in bar_fields))
    scored_lo, hi = (utc(datetime.fromisoformat(x)) for x in (start, end_exclusive))
    lo = warmup_fetch_start(scored_lo, tf, warmup_sessions)
    if axis is not None and axis.window not in (None, (lo, hi)):
        raise ValueError(
            f"the intraday axis was read over {axis.window}, this panel over {(lo, hi)}"
        )
    pool = await read_only_pool(dsn)
    try:
        oos_text = await read_apr_value_async(pool, _OOS_START_KEY, None)
        if oos_text is None:
            raise ValueError("alpha.validation.oos_start is not set")
        # A str key holding an ISO timestamp; normalized to UTC as the old ::timestamptz read
        # returned it, so the manifest records the same string whatever offset is stored.
        oos = utc(datetime.fromisoformat(oos_text)).astimezone(UTC)
        if hi > oos:
            raise ValueError(f"end_exclusive {end_exclusive} is past oos_start {oos.isoformat()}")

        vendor_kinds = None
        if fields or tf in feature_inputs.INTRADAY_DERIVED_TFS:
            vendor_rows = await pool.fetch(_VENDOR_SET_SQL, tf, sorted(symbols), lo, hi)
            try:
                vendor_kinds = feature_inputs.check_intraday_vendors(
                    tf, [(r["vendor"], r["kind"]) for r in vendor_rows]
                )
            except feature_inputs.FeatureInputRefused as error:
                raise ValueError(f"{tf} snapshot refused (B1d): {error}") from error

        requested = sorted(symbols)
        chunk = column_block = 0
        if sources:
            chunk = await read_apr_value_async(pool, _CHUNK_KEY, None)
            if not chunk or chunk < 1:
                raise ValueError("infra.research.snapshot_feature_chunk_symbols is not set")
            column_block = await read_apr_value_async(pool, _COLUMN_BLOCK_KEY, None)
            if not column_block or column_block < 1:
                raise ValueError(f"{_COLUMN_BLOCK_KEY} is not set")
            spans = {
                r.tf: (warmup_fetch_start(scored_lo, r.tf, warmup_sessions), hi) for r in sources
            }
            configs = await _tf_configs(pool, sources, requested, spans, registry)
        fetched = await asyncio.gather(
            *(_fetch_bars(pool, bars_sql, sym, tf, lo, hi) for sym in requested)
        )
        known = {r["symbol"] for r in await pool.fetch(_KNOWN_SQL, requested)}
        async with pool.acquire() as conn:
            label_inputs = await load_label_inputs(conn, symbols=requested, tf=tf, start=lo, end=hi)
        pinned = data_quality.snapshot_manifest(
            label_inputs,
            symbols=requested,
            tf=tf,
            digest_rows=[tuple(r) for r in await pool.fetch(_DIGESTS_SQL, requested, tf, hi, lo)],
            verdict_rows=[
                tuple(r) for r in await pool.fetch(_VERDICTS_SQL, [f"{s}|{tf}" for s in requested])
            ],
        )
        window_record = window_params = None
        if window_min_bar_share is not None:
            values = await read_apr_async(pool, list(PARAM_KEYS.values()))
            window_params = recorded_params(
                {name: values.get(key) for name, key in PARAM_KEYS.items()},
                {r["code"]: r["sort_order"] for r in await pool.fetch(window_source.KIND_SQL)},
            )
        if dividends:
            div_sources = list(dividends_mod.COVERAGE_SOURCES)
            coverage_rows = await pool.fetch(_DIV_COVERAGE_SQL, requested, div_sources)
            div_spans: dict[str, dict] = {source: {} for source in div_sources}
            for r in coverage_rows:
                div_spans[r["source"]][r["symbol"]] = (r["covered_from"], r["covered_to"])
            div_gaps: dict[tuple[str, str], list] = {}
            for r in await pool.fetch(_DIV_GAPS_SQL, requested, div_sources):
                div_gaps.setdefault((r["symbol"], r["source"]), []).append(
                    (r["gap_from"], r["gap_to"])
                )
            massive_rows = [r for r in coverage_rows if r["source"] == dividends_mod.MASSIVE]
            massive_lineage = {
                "symbols_covered": len(massive_rows),
                "gaps": sum(len(v) for (_, s), v in div_gaps.items() if s == dividends_mod.MASSIVE),
                "coverage_rules": sorted({r["rule_id"] for r in massive_rows}),
                "captures": sorted({r["reference_capture"] for r in massive_rows}),
            }
            massive_events = [
                dividends_mod.MassiveYieldEvent(
                    r["symbol"], r["ex_date"], float(r["dividend_yield"]), r["declared_on"]
                )
                for r in await pool.fetch(_MASSIVE_EVENTS_SQL, requested, lo.date(), hi.date())
            ]
            rule_values = await read_apr_async(pool, _DISPUTE_RULE_KEYS)
            if len(rule_values) != 2:
                raise ValueError(
                    f"dividend dispute parameters missing from config_state: {rule_values}"
                )
            rule = dividends_mod.DisputeRule(
                rel_tolerance=float(
                    rule_values["threshold.dividend_event.source_yield_rel_tolerance"]
                ),
                noise_margin=float(rule_values["threshold.dividend_event.noise_margin"]),
            )
            events = [
                (r["symbol"], r["ex_date"], r["yahoo_yield"], r["ibkr_yield"], r["ibkr_prev_close"])
                for r in await pool.fetch(_DIV_EVENTS_SQL, requested, lo.date(), hi.date())
            ]
            distribution_rows = await pool.fetch(
                _DISTRIBUTIONS_SQL, requested, lo.date(), hi.date()
            )
        if panel_mod.SECTOR_PIT in fields:
            sector_rows = [
                tuple(r)
                for r in await pool.fetch(
                    _SECTOR_SQL, DEFAULT_SCHEME, SECTOR_LEVEL, requested, lo.date(), hi.date()
                )
            ]
        si_versions: dict | None = None
        if panel_mod.SHORT_INTEREST_LEVEL in fields or panel_mod.SHORT_INTEREST_CHANGE in fields:
            si_versions = dict(
                zip(requested, await short_interest_source.read_versions(pool, requested, hi))
            )
        empty = [s for s, b in fetched if b is None]
        grid = build_grid({s: b for s, b in fetched if b is not None}, tf, bar_fields, axis)
        window_price = None
        if window_min_bar_share is not None and window_params is not None:
            size = await read_apr_value_async(pool, _CHUNK_KEY, None)
            if not size or size < 1:
                raise ValueError(f"{_CHUNK_KEY} is not set")
            filled = window_source.WindowGrid(
                session_dates(grid), grid.symbols, grid.close, min_bar_share=window_min_bar_share
            )
            for i in range(0, len(requested), size):
                rows = await pool.fetch(
                    window_source.SQL, requested[i : i + size], lo.date(), hi.date()
                )
                if rows and window_record is None:
                    first = rows[0]
                    found = await pool.fetchrow(
                        window_source.RECORD_SQL,
                        first["split_horizon"],
                        first["build_start"],
                        first["build_end"],
                    )
                    if found is not None:
                        window_record = dict(found)
                        if isinstance(window_record["params"], str):  # a pool with no json codec
                            window_record["params"] = json.loads(window_record["params"])
                filled.add(rows)
            window_price, under_floor, window_info = filled.finish(
                start=lo.date(),
                end_exclusive=hi.date(),
                record=window_record,
                code_key=build_code_key(),
                params=window_params,
            )
        source_arrays: dict[str, np.ndarray] = {}
        source_info: dict[str, dict] = {}
        children: dict[str, Panel] = {}
        if sources:
            book_closes = clock.closes_at(grid.timestamps, grid.valid, tf, grid.bars_per_session)
            if spill is None:
                raise ValueError("S0 sources need a spill directory (build_panel makes it)")
            ctx = _Ctx(
                pool,
                registry,
                grid,
                book_closes,
                scored_lo,
                hi,
                warmup_sessions,
                int(chunk),
                int(column_block),
                spill,
            )
            for req in sorted(sources, key=lambda r: r.tf):
                if _TF_MINUTES[req.tf] < _TF_MINUTES[tf]:
                    arrays, info = await _finer_source(ctx, req, configs[req.tf])
                    source_arrays.update(arrays)
                else:
                    arrays, info, child = await _whole_source(ctx, req, configs[req.tf])
                    if child is None:
                        source_arrays.update(arrays)
                    else:
                        children[req.tf] = child
                        info["_child_arrays"] = arrays
                source_info[req.tf] = info
    finally:
        await pool.close()
    manifest = {
        **grid.manifest,
        **({"intraday_axis": axis.manifest()} if axis is not None else {}),
        "source": PRICE_SOURCE,
        "start": start,
        "end_exclusive": end_exclusive,
        "oos_start": oos.isoformat(),
        "symbols_without_bars": empty,
        **pinned,
        **(manifest_extra or {}),
    }
    if window_price is not None:
        manifest["window_price"] = window_info
    missing = [s for s in grid.symbols if s not in known]
    if missing:
        raise ValueError(f"symbols not in instruments: {missing[:5]}")
    extra = None
    if dividends:
        # names without bars are off the grid, and the run compares the snapshot's names only
        distribution_rows = [r for r in distribution_rows if r["symbol"] in grid.symbols]
        distributions = [dividends_mod.distribution_from_row(r) for r in distribution_rows]
        extra = dividends_mod.dividend_grid(
            session_dates(grid),
            grid.symbols,
            div_spans[dividends_mod.YAHOO],
            events,
            rule,
            gaps=div_gaps,
            massive_coverage=div_spans[dividends_mod.MASSIVE],
            massive_events=massive_events,
            distributions=distributions,
            suspect_yield=suspect_yield,
            intraday=tf != "1d",
        ).arrays()
        manifest["dividends"] = {
            "source": "dividend_events_reconciled",
            "events": len(events),
            "dispute_rule": dataclasses.asdict(rule),
            # todo 651: the coverage sources in precedence order and the Massive claim's lineage.
            "coverage_sources": div_sources,
            "massive": {
                "source": "dividend_events",
                "events": len(massive_events),
                **massive_lineage,
            },
        }
        if distributions:  # absent otherwise, so earlier snapshots keep their bytes
            manifest["dividends"]["distributions"] = {
                "events": len(distributions),
                "suspect_yield": suspect_yield,
                "digest": distribution_digest(distribution_rows),
            }
    sector_pit = None
    traded = traded_sessions(grid)
    if panel_mod.SECTOR_PIT in fields:
        sector_pit, codes = sector_grid(session_dates(grid), grid.symbols, traded, sector_rows)
        manifest["sector_codes"] = codes
        manifest["sector_source"] = {"scheme": DEFAULT_SCHEME, "level": SECTOR_LEVEL}
    si_level = si_change = None
    if si_versions is not None:
        decisions = decision_times(session_dates(grid))
        si_level, si_change = short_interest_source.panel_arrays(
            decisions, grid.symbols, si_versions
        )
        manifest["short_interest"] = {
            "up_to": hi.isoformat(),
            "max_age_days": short_interest_source.MAX_AGE_DAYS,
            "decision": "open of the next session",
            "symbols_with_versions": sum(1 for v in si_versions.values() if len(v[2])),
            "versions": sum(len(v[2]) for v in si_versions.values()),
        }
        # A name with no bar in a session has no figure there (no_fill, like the price members).
        si_level = (
            np.where(traded, si_level, np.nan) if panel_mod.SHORT_INTEREST_LEVEL in fields else None
        )
        si_change = (
            np.where(traded, si_change, np.nan)
            if panel_mod.SHORT_INTEREST_CHANGE in fields
            else None
        )
    closes_at = None
    if panel_mod.CLOSES_AT in fields:
        closes_at = clock.closes_at(grid.timestamps, grid.valid, tf, grid.bars_per_session)
    if fields:
        manifest["bar_vendor_kinds"] = vendor_kinds
    if warmup_sessions > 0:
        manifest["warmup_prefix"] = {
            "sessions": warmup_sessions,
            "fetch_start": lo.isoformat(),
            "scored_start": scored_lo.isoformat(),
        }
    if sources:
        for req_tf, info in source_info.items():
            child_arrays = info.pop("_child_arrays", None)
            if child_arrays is not None:
                child = dataclasses.replace(
                    children[req_tf],
                    manifest={**children[req_tf].manifest, "source": PRICE_SOURCE, "tf": req_tf},
                )
                path = panel_mod.save(child, Path(out_dir) / "sources" / req_tf, child_arrays)
                info["dir"] = str(path.relative_to(Path(out_dir)))
                info["sha256"] = store.verify(path)
        manifest["sources"] = source_info
        extra = {**(extra or {}), **source_arrays}
    member = dollar_volume = None
    if membership_inputs is not None:
        member = membership.member_mask(
            session_dates(grid), grid.symbols, membership_inputs.members_by_as_of
        )
        if membership_inputs.dollar_volume_by_as_of is not None:
            dollar_volume = membership.member_values(
                session_dates(grid), grid.symbols, membership_inputs.dollar_volume_by_as_of
            )
        manifest.update(membership_inputs.manifest)
    if window_price is not None:
        manifest["window_price"]["under_floor_member_days_by_year"] = (
            window_source.under_floor_by_year(
                under_floor,
                np.ones(window_price.shape, dtype=bool) if member is None else member,
                session_dates(grid),
            )
        )
    grid = dataclasses.replace(
        grid,
        manifest=manifest,
        sector_pit=sector_pit,
        window_price=window_price,
        closes_at=closes_at,
        member=member,
        dollar_volume=dollar_volume,
        short_interest_level=si_level,
        short_interest_change=si_change,
    )
    return panel_mod.save(grid, Path(out_dir), extra)

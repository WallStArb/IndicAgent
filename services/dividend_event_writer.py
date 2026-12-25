"""DividendEventWriter: Yahoo -> dividend_events on the nightly timer; Massive -> by hand.

Oneshot batch (todo 428). Stored equity bars are split-adjusted, not dividend-adjusted, so any
return spanning an ex-date carries the dividend as a loss. Readers correct returns with
dividend_events; this job keeps them filled.

Source "yahoo" (the 06:30Z timer, `--sources yahoo`): declared cash dividends by ex-date with
the split-adjusted close, full history. A dividend needs the prior close for its yield; readers
use amount / prev_close (the yield on the ex-date): a later split re-scales both, so only the
ratio is stable.

Every source writes first-derivation-wins: a re-derived yield outside the source's tolerance is
logged, never overwritten.

Source "massive" (MassiveDividendWriter, run alone and by hand): the latest Massive dividend
capture in reference_raw (endpoint dividends), mapped to symbols through ticker_event_current,
USD cash only, amounts over the raw Massive prior close, with a coverage claim built from each
name's own cadence plus its holes (dividend_event_coverage_gap). The rule is pure in
src/intelligence/bars/massive_dividends.py; the measurement behind it is
docs/plans/2026-11-21-massive-dividend-coverage-rule.md. `--massive-rule v2` maps by company and
claims coverage by src/intelligence/bars/massive_dividends_v2.py instead
(docs/plans/2026-12-24-dividend-data-fix.md; writing it needs migration 696 and the wrong rows
deleted first: a stored event v2 does not reproduce fails its symbol). The source is not reconciled against
yahoo here: rows carry their source label and the research reader decides. Every
reader of dividend_events names the sources it reads (todo 651; CI-enforced by
tests/unit/test_dividend_events_source_readers.py), so a massive row reaches only the readers
written for it.

The former second source "ibkr_adjusted_last_ratio" is retired (owner 2026-11-13: IBKR is never
a source; its raw rows are deleted from the seam, ledger E22), together with the two-source
reconciliation and the dividend_date_dispute writes it fed. Historical rows of all three tables
stand and the research reader still marks disputed windows unknown. Pairwise reconciliation
returns with the source registry when a second reconciled source exists (todo 504).

Usage:
    python services/dividend_event_writer.py --sources yahoo                  # the timer's run
    python services/dividend_event_writer.py                                  # the default: yahoo
    python services/dividend_event_writer.py --sources massive --dry-run      # counts, no writes
    python services/dividend_event_writer.py --sources massive --massive-rule v2 --dry-run
"""

from __future__ import annotations

import argparse
import asyncio
import bisect
import collections
import dataclasses
import json
import math
import uuid
from collections.abc import Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import asyncpg

from services.batch_support.config import cfg as _cfg
from services.batch_support.db import load_apr_dict_async
from src.config.settings import Settings, get_active_contracts
from src.core.agent.base_batch import BaseBatch
from src.core.models import AssetClass
from src.intelligence.bars import massive_dividends, massive_dividends_v2
from src.intelligence.bars.massive_symbol_map import TickerSpan
from src.intelligence.security_type import TYPE_RULE_ID
from src.observability.metrics import counter
from src.observability.otel import OTelInitError, init_otel_providers
from src.providers import yahoo

_JOB = "dividend-event-writer"
# Per-run outcomes, labeled {sources, outcome} only: never per symbol (cardinality), and the
# per-symbol detail stays in the log.
_OUTCOME_TOTAL = counter(
    "dividend_event_outcome_total",
    "dividend_event_writer per-run outcome counts: events derived, re-derived yields that moved, "
    "capture drops, failed symbols. Never labeled by symbol.",
)
SOURCE_YAHOO = "yahoo"
SOURCE_MASSIVE = massive_dividends.SOURCE
_CLI_SOURCES = {"yahoo": SOURCE_YAHOO, "massive": SOURCE_MASSIVE}
# The default run (no --sources) is the nightly source; massive runs alone, by hand.
_DEFAULT_CLI_SOURCES = ["yahoo"]
# Yahoo re-rounds on a split: closes to the cent, amounts to about six decimals.
_HALF_TICK = 0.005


@dataclasses.dataclass(frozen=True)
class DividendEvent:
    ex_date: date
    amount: float
    prev_close: float
    yield_tolerance: float  # how far a re-derivation of this event may move its yield

    @property
    def dividend_yield(self) -> float:
        """amount / prev_close: unit-free, so a later split re-scaling the bars cannot break it."""
        return self.amount / self.prev_close


@dataclasses.dataclass(frozen=True)
class Derivation:
    events: list[DividendEvent]
    covered_from: date  # first and last ex-date examined
    covered_to: date


def _positive(x: float) -> bool:
    return math.isfinite(x) and x > 0


def _yahoo_tolerance(dividend: float, prev_close: float) -> float:
    """A split makes Yahoo re-scale and re-round its history: closes to the cent, amounts to
    about six decimals. Bound the re-derived yield's move by both roundings."""
    return (dividend / prev_close) * (2 * _HALF_TICK / prev_close + 1e-6 / dividend)


def vanished_ex_dates(stored: set[date], derivation: Derivation) -> list[date]:
    """Stored ex-dates inside the new derivation's examined span that it no longer reports: the
    source moved or withdrew the event. Kept, the old row next to a moved one would count one
    dividend twice."""
    current = {e.ex_date for e in derivation.events}
    return sorted(
        d
        for d in stored
        if derivation.covered_from <= d <= derivation.covered_to and d not in current
    )


def derive_yahoo_events(rows: Sequence[tuple[date, float, float]]) -> Derivation:
    """Dividend events from Yahoo (day, split-adjusted close, dividend) rows sorted by day.

    Pure. A dividend needs the prior close for its yield, so row 0 is not examined. Raises
    ValueError on fewer than 2 rows or invalid values.
    """
    if not all(math.isfinite(d) and d >= 0 for _, _, d in rows):
        raise ValueError("non-finite or negative dividend in Yahoo history")
    # yfinance emits an empty (NaN) row for some untraded days, e.g. HUBB 1977-08-08. Harmless
    # unless it is the ex-date or the close a yield is taken from: then it must fail, never
    # become a NaN or wrong-day yield.
    for i, (day, close, dividend) in enumerate(rows):
        next_pays = i + 1 < len(rows) and rows[i + 1][2] > 0
        if not _positive(close) and (dividend > 0 or next_pays or math.isfinite(close)):
            raise ValueError(f"unusable close on {day} next to a dividend (or non-positive)")
    rows = [r for r in rows if _positive(r[1])]
    if len(rows) < 2:
        raise ValueError("too few daily rows")
    events = [
        DividendEvent(day, dividend, prev, _yahoo_tolerance(dividend, prev))
        for i, (day, _, dividend) in enumerate(rows)
        if i > 0 and dividend > 0
        for prev in (rows[i - 1][1],)
    ]
    return Derivation(events, rows[1][0], rows[-1][0])


def disagreeing_yields(existing: dict[date, float], derivation: Derivation) -> list[date]:
    """Ex-dates already stored (ex_date -> stored yield) whose re-derived yield moved by more
    than the event's own tolerance."""
    return [
        e.ex_date
        for e in derivation.events
        if e.ex_date in existing and abs(existing[e.ex_date] - e.dividend_yield) > e.yield_tolerance
    ]


class _SymbolFailure(Exception):
    """One symbol's fetch, derivation or write failed; the run continues and fails at the end."""


@dataclasses.dataclass(frozen=True)
class FailedSymbol:
    """One symbol's recorded failure (D-191-O per-name isolation): the successes of a pass are
    written, the failures are collected here, and the fraction of failed symbols gates the run's
    end state against threshold.dividend.max_failure_fraction (partial vs nonzero exit)."""

    symbol: str
    source: str  # "" for a write-phase failure (the whole symbol's transaction)
    reason: str


class DividendEventWriter(BaseBatch):
    """Batch service: Yahoo -> dividend_events + dividend_event_coverage."""

    job_name = _JOB
    compute_version = "1.2.0"  # 1.2.0: the IBKR source retired with its reconciliation (504);
    # 1.1.0: IBKR source reads D1 (185-21); 1.0.0 fetched live

    def __init__(
        self,
        db_dsn: str,
        settings: Settings,
        sources: list[str],
        symbols: list[str],
    ) -> None:
        super().__init__(db_dsn)
        self._settings = settings
        self._sources = sources
        self._symbols = symbols

    def _record_failure(
        self, failed: list[FailedSymbol], symbol: str, source: str, error: _SymbolFailure
    ) -> None:
        """Collect one symbol's failure and log it (D-191-O): the reason is the exception's
        message, stringified once for both the record and the structured warning."""
        reason = str(error)
        failed.append(FailedSymbol(symbol, source, reason))
        self.logger.warning(
            "dividend_event_writer.symbol_failed", symbol=symbol, source=source, reason=reason
        )

    async def execute(self, pool: asyncpg.Pool) -> None:
        async with pool.acquire() as conn:
            apr = await load_apr_dict_async(conn, ["threshold.dividend.%"])
        max_failure_fraction = float(_cfg(apr, "threshold.dividend.max_failure_fraction", 0.05))

        instruments = [
            i
            for i in get_active_contracts(self._settings, dimension="backfill")
            if i.asset_class == AssetClass.EQUITY
            and (not self._symbols or i.symbol in self._symbols)
        ]

        failed: list[FailedSymbol] = []
        totals = dict.fromkeys(("events", "rederived_moved"), 0)
        for instrument in instruments:
            symbol = instrument.symbol
            derivations: dict[str, Derivation] = {}
            for source in self._sources:
                try:
                    derivations[source] = await self._derive(instrument)
                except _SymbolFailure as error:
                    self._record_failure(failed, symbol, source, error)
            if not derivations:
                continue
            # One transaction per symbol: a source's events and its coverage claim land
            # together, first derivation wins.
            try:
                async with pool.acquire() as conn, conn.transaction():
                    moved = 0
                    for source, derivation in derivations.items():
                        moved += await self._write(conn, symbol, source, derivation)
            except _SymbolFailure as error:
                self._record_failure(failed, symbol, "", error)
                continue
            for derivation in derivations.values():
                totals["events"] += len(derivation.events)
            totals["rederived_moved"] += moved

        self.logger.info(
            "dividend_event_writer.done",
            symbols=len(instruments),
            sources=self._sources,
            failed=len(failed),
            **totals,
        )
        sources = ",".join(self._sources)
        for outcome, n in {**totals, "failed": len(failed)}.items():
            _OUTCOME_TOTAL.add(n, {"sources": sources, "outcome": outcome})
        # Per-name isolation (D-191-O): a minority of dead or thin names must not poison the
        # unit while the data work of the other ~1,525 completed. The run still ends loud: the
        # per-name failures are logged as they happen, and a nonzero failure fraction turns the
        # pass into a nonzero exit instead of a partial completion.
        failed_symbols = {f.symbol for f in failed}
        failure_fraction = len(failed_symbols) / len(instruments) if instruments else 0.0
        if failed_symbols:
            if failure_fraction > max_failure_fraction:
                raise RuntimeError(
                    f"dividend_event_writer: {len(failed_symbols)}/{len(instruments)} symbols "
                    f"failed (fraction {failure_fraction:.4f} exceeds "
                    f"threshold.dividend.max_failure_fraction {max_failure_fraction}): {failed}"
                )
            self.completion_status = "partial"
            self.logger.warning(
                "dividend_event_writer.partial_run",
                failed_symbols=len(failed_symbols),
                symbols=len(instruments),
                failure_fraction=round(failure_fraction, 6),
                max_failure_fraction=max_failure_fraction,
            )

    async def _derive(self, instrument) -> Derivation:
        """Read this writer's source for one symbol and derive its events; raises
        _SymbolFailure. The registry return (todo 504) restores the per-source dispatch."""
        symbol = instrument.symbol
        rows, error = await yahoo.fetch_daily_close_and_dividends(symbol)
        if error is not None:
            raise _SymbolFailure(error)
        try:
            return derive_yahoo_events(rows)
        except ValueError as invalid:
            raise _SymbolFailure(str(invalid)) from invalid

    async def _write(
        self, conn: asyncpg.Connection, symbol: str, source: str, derivation: Derivation
    ) -> int:
        """Insert new events and extend coverage in the caller's transaction; returns how many
        re-derived events moved their yield. Raises _SymbolFailure when the window starts after
        the stored coverage ends: extending over the gap would claim days nobody examined."""
        stored = await conn.fetchrow(
            "SELECT covered_from, covered_to FROM dividend_event_coverage "
            "WHERE symbol = $1 AND source = $2",
            symbol,
            source,
        )
        if stored is not None and derivation.covered_from > stored["covered_to"]:
            raise _SymbolFailure(
                f"{source} window starts {derivation.covered_from}, after stored coverage ends "
                f"{stored['covered_to']}; resolve the gap by hand (extending over it would claim "
                "days nobody examined)"
            )
        existing = {
            r["ex_date"]: r["dividend_yield"]
            for r in await conn.fetch(
                "SELECT ex_date, amount / prev_close AS dividend_yield "
                "FROM dividend_events WHERE symbol = $1 AND source = $2",
                symbol,
                source,
            )
        }
        vanished = vanished_ex_dates(set(existing), derivation)
        if vanished:
            raise _SymbolFailure(
                f"{source} no longer reports stored ex-dates {[str(d) for d in vanished]}; "
                "resolve by hand (a moved date would double count)"
            )
        moved = disagreeing_yields(existing, derivation)
        if moved:
            self.logger.warning(
                "dividend_event_writer.rederived_yield_moved",
                symbol=symbol,
                source=source,
                ex_dates=[str(d) for d in moved],
            )
        await conn.executemany(
            "INSERT INTO dividend_events "
            "(symbol, ex_date, source, amount, prev_close, compute_version) "
            "VALUES ($1, $2, $3, $4, $5, $6)",
            [
                (symbol, e.ex_date, source, e.amount, e.prev_close, self.compute_version)
                for e in derivation.events
                if e.ex_date not in existing
            ],
        )
        await conn.execute(
            "INSERT INTO dividend_event_coverage "
            "(symbol, source, covered_from, covered_to, checked_at) "
            "VALUES ($1, $2, $3, $4, $5) ON CONFLICT (symbol, source) DO UPDATE SET "
            "covered_from = LEAST(dividend_event_coverage.covered_from, EXCLUDED.covered_from), "
            "covered_to = GREATEST(dividend_event_coverage.covered_to, EXCLUDED.covered_to), "
            "checked_at = EXCLUDED.checked_at",
            symbol,
            source,
            derivation.covered_from,
            derivation.covered_to,
            datetime.now(UTC),
        )
        return len(moved)


# The latest capture of the full Massive dividend list (every page of one manifest).
_MASSIVE_PAGES_SQL = """
SELECT reference_raw_id, page, manifest_path, served_at, http_status FROM reference_raw_current
WHERE vendor = 'massive' AND endpoint = 'dividends' AND request_key = 'all'
ORDER BY page
"""
_MASSIVE_BODY_SQL = "SELECT body::text FROM reference_raw WHERE reference_raw_id = $1"
_MASSIVE_SPANS_SQL = (
    "SELECT ticker_event_id::text, symbol, ticker, valid_from, valid_to FROM ticker_event_current "
    "WHERE vendor = 'massive'"
)
# Raw Massive 1d closes (session date = the UTC date of the bar's midnight-ET stamp) for a
# chunk of symbols. Raw, not canonical: Massive's cash amount is in the units of its ex-date,
# and so is the raw close before it (canonical is split-adjusted to today), so the yield is
# unit-free. Read whole per symbol chunk: a per-event lateral lookup decompresses a chunk per
# row (measured 2026-11-21: about 40 s per 5,000 events, an hour for the capture).
_MASSIVE_RAW_CLOSES_SQL = """
SELECT symbol, ("timestamp" AT TIME ZONE 'UTC')::date AS bar_date, close FROM ohlcv_raw
WHERE symbol = ANY($1::text[]) AND timeframe = '1d' AND vendor = 'massive' AND kind = 'sip_flat'
ORDER BY symbol, "timestamp"
"""
_MASSIVE_SYMBOL_CHUNK = 200  # symbols per raw read (ANY arrays go superlinear when large)
_MEMBER_MONTHS_SQL = "SELECT symbol, as_of FROM universe_membership"
_MASSIVE_STORED_CLAIMS_SQL = (
    f"SELECT symbol, rule_id FROM dividend_event_coverage WHERE source = '{SOURCE_MASSIVE}'"
)

# Rule v2 identity evidence: a span's own CIK, else the overview captured for its ticker while
# that span held it (`@active` for an open span, `@<date>` inside or at the end of a closed one):
# a closed span must never take the CIK of whoever holds the ticker now.
_V2_IDENTITY_SQL = """
WITH overview AS (
    SELECT split_part(c.request_key, '@', 1) AS ticker, split_part(c.request_key, '@', 2) AS asof,
           r.body->'results'->>'cik' AS cik, r.body->'results'->>'list_date' AS list_date
    FROM reference_raw_current c JOIN reference_raw r USING (reference_raw_id)
    WHERE c.vendor = 'massive' AND c.endpoint = 'overview' AND c.http_status = 200
)
SELECT s.symbol, nullif(s.evidence->>'cik', '') AS span_cik, o.cik AS overview_cik, o.list_date
FROM ticker_event_current s
LEFT JOIN overview o ON o.ticker = s.ticker AND CASE
    WHEN o.asof = 'active' THEN s.valid_to IS NULL
    ELSE o.asof::date > s.valid_from AND o.asof::date <= s.valid_to END
WHERE s.vendor = 'massive'
"""
_V2_SECURITY_TYPES_SQL = (
    "SELECT symbol, security_type FROM security_type WHERE rule_id = $1 AND NOT class_conflict"
)
# Annual cash flow statements showing dividends beyond the preferred ones (the cash flow line
# includes preferred; the income statement of the same period, filed by then, names them).
_V2_STATEMENTS_SQL = """
WITH page AS (
    SELECT c.endpoint, x FROM reference_raw_current c JOIN reference_raw r USING (reference_raw_id)
    CROSS JOIN LATERAL jsonb_array_elements(r.body->'results') x
    WHERE c.vendor = 'massive' AND c.endpoint IN ('cash_flow_statements', 'income_statements')
      AND c.http_status = 200 AND x->>'timeframe' = 'annual'
      AND split_part(c.request_key, '@', 1) = ANY($1::text[])
), preferred AS (
    SELECT x->>'cik' AS cik, x->>'period_end' AS period_end,
           (x->>'filing_date')::date AS filed_on,
           max(abs((x->>'preferred_stock_dividends_declared')::float8)) AS amount
    FROM page WHERE endpoint = 'income_statements' GROUP BY 1, 2, 3
), paid AS (
    SELECT x->>'cik' AS cik, x->>'period_end' AS period_end,
           (x->>'filing_date')::date AS filed_on, max(-(x->>'dividends')::float8) AS amount
    FROM page WHERE endpoint = 'cash_flow_statements' GROUP BY 1, 2, 3
)
SELECT c.cik, c.period_end::date AS period_end, min(c.filed_on) AS filed_on
FROM paid c
WHERE c.filed_on IS NOT NULL AND c.amount > coalesce((
    SELECT max(p.amount) FROM preferred p
    WHERE p.cik = c.cik AND p.period_end = c.period_end AND p.filed_on <= c.filed_on), 0)
GROUP BY 1, 2
"""
MASSIVE_RULES = ("v1", "v2")
# claims edited by the one-time narrow load (todo 846, ledger 2026-12-25c): a v1 run would undo them
NARROW_RULE_ID = "massive-dividend-coverage-v1+v2-days"
# The claims' gap rows go with them (ON DELETE CASCADE, migration 608).
_MASSIVE_REMOVE_CLAIMS_SQL = (
    f"DELETE FROM dividend_event_coverage WHERE source = '{SOURCE_MASSIVE}' "
    "AND symbol = ANY($1::text[])"
)


@dataclasses.dataclass(frozen=True)
class MassiveCapture:
    """The capture a Massive load reads: its manifest, the date it was served (no ex-date
    after it is knowable from it) and the reference_raw row of each page."""

    manifest_path: str
    capture_date: date
    page_ids: dict[int, uuid.UUID]


def massive_capture(rows: Sequence[Any]) -> MassiveCapture:
    """Validate the page rows of the latest capture: one manifest, pages 1..N without a gap,
    every answer HTTP 200. Raises RuntimeError otherwise (a partial capture would read as
    missing dividends)."""
    if not rows:
        raise RuntimeError("no Massive dividend capture in reference_raw_current")
    manifests = {r["manifest_path"] for r in rows}
    pages = [r["page"] for r in rows]
    if len(manifests) != 1:
        raise RuntimeError(f"Massive dividend capture spans manifests {sorted(manifests)}")
    if pages != list(range(1, len(rows) + 1)):
        raise RuntimeError(f"Massive dividend capture pages are not 1..{len(rows)}")
    bad = [r["page"] for r in rows if r["http_status"] != 200]
    if bad:
        raise RuntimeError(f"Massive dividend capture pages without HTTP 200: {bad}")
    return MassiveCapture(
        manifest_path=manifests.pop(),
        capture_date=max(r["served_at"] for r in rows).astimezone(UTC).date(),
        page_ids={r["page"]: r["reference_raw_id"] for r in rows},
    )


def prior_closes(
    bars: Sequence[tuple[date, float]], ex_dates: Sequence[date], max_age_days: int
) -> dict[date, float]:
    """{ex_date: close of the last bar strictly before it} from (session date, close) bars
    sorted by date, for the ex-dates whose prior bar is at most `max_age_days` calendar days
    older. Pure."""
    days = [d for d, _ in bars]
    out = {}
    for ex in ex_dates:
        i = bisect.bisect_left(days, ex) - 1
        if i >= 0 and (ex - days[i]).days <= max_age_days:
            out[ex] = bars[i][1]
    return out


@dataclasses.dataclass(frozen=True)
class MassiveSymbolLoad:
    """One symbol's Massive rows: events with their raw prior close, and the coverage claim."""

    symbol: str
    events: list[tuple[massive_dividends.MassiveEvent, float]]
    claim: massive_dividends.Coverage


def plan_massive_loads(
    collapsed: massive_dividends.Collapsed,
    spans: massive_dividends.SpanIndex,
    prev_close: dict[str, dict[date, float]],
    instruments: set[str],
    capture_date: date,
) -> tuple[list[MassiveSymbolLoad], collections.Counter]:
    """Per-symbol loads from collapsed events. Pure. An event without a prior close is dropped
    and its ex-date becomes a hole; a symbol missing from instruments is dropped whole (its
    rows could not reference it). Returns the loads (sorted by symbol) and the event-level
    drop counts."""
    drops: collections.Counter = collections.Counter()
    loads = []
    for symbol in sorted(collapsed.reported_dates):
        events = collapsed.events.get(symbol, [])
        if symbol not in instruments:
            drops["no_instrument"] += len(events)
            continue
        kept = []
        dropped = set(collapsed.dropped_dates.get(symbol, ()))
        for event in events:
            close = prev_close.get(symbol, {}).get(event.ex_date)
            if close is None or not _positive(close):
                drops[massive_dividends.DROP_NO_PREV_CLOSE] += 1
                dropped.add(event.ex_date)
            else:
                kept.append((event, close))
        claim = massive_dividends.coverage(
            collapsed.reported_dates[symbol], dropped, spans.by_symbol[symbol], capture_date
        )
        if claim is None:  # unreachable: the symbol reported at least one ex-date
            raise RuntimeError(f"{symbol}: reported ex-dates but no coverage claim")
        loads.append(MassiveSymbolLoad(symbol, kept, claim))
    return loads, drops


def company_identities(
    rows: Sequence[Any], security_types: dict[str, str]
) -> list[massive_dividends_v2.SymbolIdentity]:
    """One identity per symbol from _V2_IDENTITY_SQL rows (several per symbol). The overview's
    CIK counts only where no span of the symbol names one; the earliest listing date stands. Pure.
    """
    span_ciks: dict[str, set[str]] = collections.defaultdict(set)
    overview_ciks: dict[str, set[str]] = collections.defaultdict(set)
    listed: dict[str, date] = {}
    for r in rows:
        symbol = r["symbol"]
        if r["span_cik"]:
            span_ciks[symbol].add(r["span_cik"])
        if r["overview_cik"]:
            overview_ciks[symbol].add(r["overview_cik"])
        if r["list_date"]:
            day = date.fromisoformat(r["list_date"])
            listed[symbol] = min(day, listed.get(symbol, day))
    return [
        massive_dividends_v2.SymbolIdentity(
            symbol=symbol,
            ciks=frozenset(span_ciks.get(symbol) or overview_ciks.get(symbol) or ()),
            security_type=security_types.get(symbol),
            listed_on=listed.get(symbol),
        )
        for symbol in sorted({r["symbol"] for r in rows})
    ]


def plan_massive_v2_loads(
    collapsed: massive_dividends_v2.Collapsed,
    index: massive_dividends_v2.CompanyIndex,
    prev_close: dict[str, dict[date, float]],
    symbols: set[str],
    statements: dict[str, list[massive_dividends_v2.StatementYear]],
    capture_date: date,
    claimed: frozenset[massive_dividends_v2.Group],
) -> tuple[list[MassiveSymbolLoad], collections.Counter]:
    """Rule v2 loads for every symbol of `symbols` with a ticker span: a name Massive lists
    nothing for can be a known zero, so it is planned too. `statements` is by CIK. A symbol with
    no known day gets no load; events outside `symbols` count as not_selected. Pure."""
    drops: collections.Counter = collections.Counter()
    loads = []
    for symbol in sorted(index.by_symbol):
        if symbol not in symbols:
            drops["not_selected"] += len(collapsed.events.get(symbol, ()))
            continue
        kept, unpriced = [], []
        for event in collapsed.events.get(symbol, []):
            close = prev_close.get(symbol, {}).get(event.ex_date)
            if close is None or not _positive(close):
                drops[massive_dividends.DROP_NO_PREV_CLOSE] += 1
                unpriced.append(event.ex_date)
            else:
                kept.append((event, close))
        facts = massive_dividends_v2.name_facts(
            collapsed,
            symbol,
            [s for cik in sorted(index.company_ciks(symbol)) for s in statements.get(cik, ())],
            unpriced,
        )
        claim = massive_dividends_v2.coverage(
            facts, index.by_symbol[symbol], index.security_type(symbol), capture_date, claimed
        )
        if claim is None:
            drops["no_known_day"] += len(kept)
            continue
        loads.append(MassiveSymbolLoad(symbol, kept, claim))
    return loads, drops


def read_claimed_groups(path: Path) -> frozenset[massive_dividends_v2.Group]:
    """The groups that passed V1 and V2, a JSON list of "type|era|state" (an empty list claims no
    zero anywhere). Raises ValueError on anything else."""
    groups = json.loads(path.read_text())
    if not isinstance(groups, list) or not all(isinstance(g, str) for g in groups):
        raise ValueError(f"{path}: not a JSON list of type|era|state strings")
    return frozenset(massive_dividends_v2.Group.parse(g) for g in groups)


def covered_member_months(
    loads: Sequence[MassiveSymbolLoad], member_months: Sequence[Any]
) -> list[tuple[str, date]]:
    """The (symbol, month-end) universe members whose month-end date the claims cover. Pure."""
    claims = {load.symbol: load.claim for load in loads}
    return [
        (r["symbol"], r["as_of"])
        for r in member_months
        if r["symbol"] in claims and claims[r["symbol"]].covers(r["as_of"])
    ]


class MassiveDividendWriter(BaseBatch):
    """Batch service: the Massive dividend capture -> dividend_events, dividend_event_coverage
    and dividend_event_coverage_gap (source massive). Idempotent: a rerun on the same capture
    inserts nothing and rewrites each claim to the same values. --dry-run reads everything,
    reports the counts and writes nothing."""

    job_name = _JOB
    compute_version = f"massive-1.0.0+{massive_dividends.RULE_ID}"

    def __init__(
        self,
        db_dsn: str,
        symbols: list[str],
        dry_run: bool,
        rule: str = "v1",
        claimed: frozenset[massive_dividends_v2.Group] = frozenset(),
        remove_old_claims: bool = False,
    ) -> None:
        super().__init__(db_dsn)
        if rule not in MASSIVE_RULES:
            raise ValueError(f"unknown Massive rule {rule!r}")
        self._symbols = set(symbols)
        self._dry_run = dry_run
        self._v2 = rule == "v2"
        self._claimed = claimed
        self._remove_old_claims = remove_old_claims
        self._rule_id = massive_dividends_v2.RULE_ID if self._v2 else massive_dividends.RULE_ID
        if self._v2:
            self.compute_version = f"massive-2.0.0+{self._rule_id}"

    async def execute(self, pool: asyncpg.Pool) -> None:
        async with pool.acquire() as conn:
            apr = await load_apr_dict_async(
                conn, ["threshold.dividend_event.%", "threshold.dividend.%"]
            )
            max_age = int(_cfg(apr, "threshold.dividend_event.prev_close_max_age_days", 7))
            max_failure_fraction = float(_cfg(apr, "threshold.dividend.max_failure_fraction", 0.05))
            capture = massive_capture(await conn.fetch(_MASSIVE_PAGES_SQL))
            span_rows = [
                TickerSpan(
                    r["ticker_event_id"], r["symbol"], r["ticker"], r["valid_from"], r["valid_to"]
                )
                for r in await conn.fetch(_MASSIVE_SPANS_SQL)
            ]
            instruments = {r["symbol"] for r in await conn.fetch("SELECT symbol FROM instruments")}
            records: list[massive_dividends.DividendRecord] = []
            for page, raw_id in sorted(capture.page_ids.items()):
                body = json.loads(await conn.fetchval(_MASSIVE_BODY_SQL, raw_id))
                records += massive_dividends.parse_page(body, page)
            mapping: dict[str, Any] = {}
            if self._v2:
                collapsed, loads, event_drops, mapping = await self._plan_v2(
                    conn, records, span_rows, instruments, capture.capture_date, max_age
                )
            else:
                spans = massive_dividends.SpanIndex(span_rows)
                collapsed = massive_dividends.collapse_events(records, spans, capture.capture_date)
                if self._symbols:
                    collapsed = _only_symbols(collapsed, self._symbols)
                prev_close = await self._prev_closes(conn, collapsed, instruments, max_age)
                loads, event_drops = plan_massive_loads(
                    collapsed, spans, prev_close, instruments, capture.capture_date
                )
            member_months = await conn.fetch(_MEMBER_MONTHS_SQL)
            stored_rules = {
                r["symbol"]: r["rule_id"] for r in await conn.fetch(_MASSIVE_STORED_CLAIMS_SQL)
            }

        v2_claims = sorted(
            s
            for s, rule in stored_rules.items()
            if rule in (massive_dividends_v2.RULE_ID, NARROW_RULE_ID)
        )
        if v2_claims and not self._v2 and not self._dry_run:
            # v1 would overwrite v2 claims and insert its wrong-owner rows beside them.
            raise RuntimeError(
                f"{len(v2_claims)} stored massive claims are under {massive_dividends_v2.RULE_ID} "
                f"(e.g. {v2_claims[:5]}); a v1 run would replace them: pass --massive-rule v2"
            )
        to_remove = (
            sorted(
                s
                for s in stored_rules.keys() - {load.symbol for load in loads}
                if not self._symbols or s in self._symbols
            )
            if self._v2
            else []
        )
        covered = covered_member_months(loads, member_months)
        summary = {
            "manifest": capture.manifest_path,
            "capture_date": str(capture.capture_date),
            "records": len(records),
            "record_drops": dict(sorted(collapsed.drops.items())),
            "event_drops": dict(sorted(event_drops.items())),
            "events": sum(len(load.events) for load in loads),
            "names": len(loads),
            "holes": sum(len(load.claim.holes) for load in loads),
            "member_months_covered": len(covered),
            "member_years_covered": len({(s, d.year) for s, d in covered}),
            "dry_run": self._dry_run,
            "rule_id": self._rule_id,
            **mapping,
            **(
                {"claims_to_remove": len(to_remove), "claims_to_remove_symbols": to_remove}
                if self._v2
                else {}
            ),
        }
        self.logger.info("dividend_event_writer.massive_plan", **summary)
        print(json.dumps(summary, indent=2, default=str))  # noqa: T201 - operator-facing counts
        for reason, n in {**collapsed.drops, **event_drops}.items():
            _OUTCOME_TOTAL.add(n, {"sources": SOURCE_MASSIVE, "outcome": f"dropped_{reason}"})
        if self._dry_run:
            self.completion_status = "dry_run"
            return

        if to_remove and not self._remove_old_claims:
            raise RuntimeError(
                f"{len(to_remove)} stored massive claims have no known day under {self._rule_id} "
                f"(e.g. {to_remove[:5]}); nothing written: pass --remove-old-claims to delete them"
            )
        if to_remove:
            async with pool.acquire() as conn, conn.transaction():
                await conn.execute(_MASSIVE_REMOVE_CLAIMS_SQL, to_remove)
            self.logger.warning("dividend_event_writer.massive_claims_removed", symbols=to_remove)

        failed: list[FailedSymbol] = []
        inserted = moved = 0
        for load in loads:
            try:
                async with pool.acquire() as conn, conn.transaction():
                    n_new, n_moved = await self._write_symbol(
                        conn, load, capture.manifest_path, capture.page_ids
                    )
            except _SymbolFailure as error:
                self._record_failure(failed, load.symbol, str(error))
                continue
            inserted += n_new
            moved += n_moved
        # A stored claim whose symbol left the capture (spans retired or remapped) cannot be
        # refreshed from it; it fails loud rather than standing on an old capture.
        async with pool.acquire() as conn:
            stored = {r["symbol"] for r in await conn.fetch(_MASSIVE_STORED_CLAIMS_SQL)}
        stored -= set(to_remove)
        loaded = {load.symbol for load in loads}
        for symbol in sorted(stored - loaded):
            if self._symbols and symbol not in self._symbols:
                continue
            self._record_failure(
                failed,
                symbol,
                "stored massive claim, symbol no longer in the capture; resolve by hand",
            )
        self.logger.info(
            "dividend_event_writer.massive_done",
            names=len(loads),
            inserted=inserted,
            rederived_moved=moved,
            failed=len(failed),
        )
        for outcome, n in {
            "events": inserted,
            "rederived_moved": moved,
            "failed": len(failed),
        }.items():
            _OUTCOME_TOTAL.add(n, {"sources": SOURCE_MASSIVE, "outcome": outcome})
        if failed:
            attempted = len(loaded | {f.symbol for f in failed})
            fraction = len(failed) / attempted
            # A v2 failure leaves that symbol's old claim standing: never a partial success.
            if self._v2 or fraction > max_failure_fraction:
                raise RuntimeError(
                    f"dividend_event_writer massive: {len(failed)}/{attempted} symbols failed "
                    f"(fraction {fraction:.4f} exceeds threshold.dividend.max_failure_fraction "
                    f"{max_failure_fraction}): {failed[:20]}"
                )
            self.logger.warning(
                "dividend_event_writer.partial_run",
                failed_symbols=len(failed),
                symbols=attempted,
                failure_fraction=round(fraction, 6),
                max_failure_fraction=max_failure_fraction,
            )
            self.completion_status = "partial"

    async def _plan_v2(
        self,
        conn: asyncpg.Connection,
        records: list[massive_dividends.DividendRecord],
        spans: list[TickerSpan],
        instruments: set[str],
        capture_date: date,
        max_age: int,
    ) -> tuple[
        massive_dividends_v2.Collapsed,
        list[MassiveSymbolLoad],
        collections.Counter,
        dict[str, Any],
    ]:
        """Rule v2: read the identity evidence and the statements, map, and plan the loads. The
        whole capture is mapped even under --symbols (a contested record names other symbols).
        Refused and ambiguous records are logged once, grouped."""
        types = {
            r["symbol"]: r["security_type"]
            for r in await conn.fetch(_V2_SECURITY_TYPES_SQL, TYPE_RULE_ID)
        }
        identities = company_identities(await conn.fetch(_V2_IDENTITY_SQL), types)
        index = massive_dividends_v2.CompanyIndex(spans, identities, capture_date)
        collapsed = massive_dividends_v2.collapse_events(records, index, capture_date)
        symbols = instruments & self._symbols if self._symbols else instruments
        tickers = {
            span.ticker
            for symbol in symbols & index.by_symbol.keys()
            if index.company_ciks(symbol)
            for span in index.by_symbol[symbol]
        }
        statements: dict[str, list[massive_dividends_v2.StatementYear]] = {}
        for r in await conn.fetch(_V2_STATEMENTS_SQL, sorted(tickers)):
            statements.setdefault(r["cik"], []).append(
                massive_dividends_v2.StatementYear(r["period_end"], r["filed_on"])
            )
        prev_close = await self._prev_closes(conn, collapsed, symbols, max_age)
        loads, drops = plan_massive_v2_loads(
            collapsed, index, prev_close, symbols, statements, capture_date, self._claimed
        )
        copies = {f"{a} -> {b}": n for (a, b), n in sorted(collapsed.copies.items())}
        ambiguous = dict(sorted(collapsed.ambiguous_tickers.items()))
        self.logger.warning(
            "dividend_event_writer.massive_owner_undecided",
            copies_of_later_holder=copies,
            ambiguous_by_ticker=ambiguous,
        )
        return (
            collapsed,
            loads,
            drops,
            {
                "claimed_groups": len(self._claimed),
                "holders_contested": len(collapsed.contested_dates),
                "contested_days": sum(len(d) for d in collapsed.contested_dates.values()),
                "records_recovered": sum(collapsed.recovered.values()),
                "names_recovered": len(collapsed.recovered),
                "tickers_ambiguous": len(ambiguous),
            },
        )

    def _record_failure(self, failed: list[FailedSymbol], symbol: str, reason: str) -> None:
        """Collect one symbol's failure and log it, as the Yahoo path does."""
        failed.append(FailedSymbol(symbol, SOURCE_MASSIVE, reason))
        self.logger.warning(
            "dividend_event_writer.symbol_failed",
            symbol=symbol,
            source=SOURCE_MASSIVE,
            reason=reason,
        )

    @staticmethod
    async def _prev_closes(
        conn: asyncpg.Connection,
        collapsed: massive_dividends.Collapsed,
        instruments: set[str],
        max_age: int,
    ) -> dict[str, dict[date, float]]:
        """{symbol: {ex_date: raw prior close}} for every storable collapsed event, one symbol
        chunk at a time (only the chunk's bars are held)."""
        symbols = sorted(s for s, events in collapsed.events.items() if events and s in instruments)
        out: dict[str, dict[date, float]] = {}
        for i in range(0, len(symbols), _MASSIVE_SYMBOL_CHUNK):
            chunk = symbols[i : i + _MASSIVE_SYMBOL_CHUNK]
            bars: dict[str, list[tuple[date, float]]] = {}
            for r in await conn.fetch(_MASSIVE_RAW_CLOSES_SQL, chunk):
                bars.setdefault(r["symbol"], []).append((r["bar_date"], r["close"]))
            for symbol in chunk:
                days = [e.ex_date for e in collapsed.events[symbol]]
                out[symbol] = prior_closes(bars.get(symbol, []), days, max_age)
        return out

    async def _write_symbol(
        self,
        conn: asyncpg.Connection,
        load: MassiveSymbolLoad,
        manifest_path: str,
        page_ids: dict[int, uuid.UUID],
    ) -> tuple[int, int]:
        """Insert new events, replace the claim and its holes, in the caller's transaction.
        First derivation wins for events (a moved yield is logged, never overwritten); the
        claim is a function of the capture, so it is replaced. Raises _SymbolFailure when a
        stored event is no longer in the capture (a moved date would double count)."""
        symbol = load.symbol
        existing = {
            r["ex_date"]: r["dividend_yield"]
            for r in await conn.fetch(
                "SELECT ex_date, amount / prev_close AS dividend_yield FROM dividend_events "
                "WHERE symbol = $1 AND source = $2",
                symbol,
                SOURCE_MASSIVE,
            )
        }
        current = {event.ex_date: event.amount / close for event, close in load.events}
        vanished = sorted(set(existing) - set(current))
        if vanished:
            raise _SymbolFailure(
                f"massive no longer reports stored ex-dates {[str(d) for d in vanished]}; "
                "resolve by hand (a moved date would double count)"
            )
        moved = [d for d, y in existing.items() if not math.isclose(y, current[d], rel_tol=1e-9)]
        if moved and self._v2:
            # Keeping the first derivation would leave a halved or wrong-owner amount under a v2
            # claim; the plan deletes such rows before the load.
            raise _SymbolFailure(
                f"stored massive yields differ under {self._rule_id} on "
                f"{[str(d) for d in sorted(moved)]}; delete the old rows first"
            )
        if moved:
            self.logger.warning(
                "dividend_event_writer.rederived_yield_moved",
                symbol=symbol,
                source=SOURCE_MASSIVE,
                ex_dates=[str(d) for d in sorted(moved)],
            )
        new = [(event, close) for event, close in load.events if event.ex_date not in existing]
        await conn.executemany(
            "INSERT INTO dividend_events (symbol, ex_date, source, amount, prev_close, "
            "compute_version, declared_on, vendor_record_ids, reference_raw_ids) "
            "VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
            [
                (
                    symbol,
                    event.ex_date,
                    SOURCE_MASSIVE,
                    event.amount,
                    close,
                    self.compute_version,
                    event.declared_on,
                    list(event.record_ids),
                    [page_ids[p] for p in event.pages],
                )
                for event, close in new
            ],
        )
        claim = load.claim
        await conn.execute(
            "INSERT INTO dividend_event_coverage (symbol, source, covered_from, covered_to, "
            "checked_at, reference_capture, rule_id) VALUES ($1, $2, $3, $4, $5, $6, $7) "
            "ON CONFLICT (symbol, source) DO UPDATE SET covered_from = EXCLUDED.covered_from, "
            "covered_to = EXCLUDED.covered_to, checked_at = EXCLUDED.checked_at, "
            "reference_capture = EXCLUDED.reference_capture, rule_id = EXCLUDED.rule_id",
            symbol,
            SOURCE_MASSIVE,
            claim.covered_from,
            claim.covered_to,
            datetime.now(UTC),
            manifest_path,
            self._rule_id,
        )
        await conn.execute(
            "DELETE FROM dividend_event_coverage_gap WHERE symbol = $1 AND source = $2",
            symbol,
            SOURCE_MASSIVE,
        )
        await conn.executemany(
            "INSERT INTO dividend_event_coverage_gap (symbol, source, gap_from, gap_to, reasons) "
            "VALUES ($1, $2, $3, $4, $5)",
            [(symbol, SOURCE_MASSIVE, h.gap_from, h.gap_to, list(h.reasons)) for h in claim.holes],
        )
        return len(new), len(moved)


def _only_symbols(
    collapsed: massive_dividends.Collapsed, symbols: set[str]
) -> massive_dividends.Collapsed:
    """The collapsed capture restricted to `symbols` (a --symbols run); drop counts stay whole."""
    return massive_dividends.Collapsed(
        events={s: v for s, v in collapsed.events.items() if s in symbols},
        reported_dates={s: v for s, v in collapsed.reported_dates.items() if s in symbols},
        dropped_dates={s: v for s, v in collapsed.dropped_dates.items() if s in symbols},
        drops=collapsed.drops,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Derive dividend events")
    parser.add_argument(
        "--sources", nargs="+", choices=sorted(_CLI_SOURCES), default=_DEFAULT_CLI_SOURCES
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="massive only: read the capture and report the counts, write nothing",
    )
    parser.add_argument(
        "--massive-rule",
        choices=MASSIVE_RULES,
        default="v1",
        help="massive only: the mapping and coverage rule (v2: by company, no lookahead)",
    )
    parser.add_argument(
        "--claimed-groups",
        type=Path,
        help="v2 only: JSON list of the type|era|state groups that passed V1 and V2; required "
        "to write, a dry run without it claims no zero",
    )
    parser.add_argument(
        "--remove-old-claims",
        action="store_true",
        help="v2 only: delete the stored massive claims of names with no known day under v2 "
        "(the dry run lists them); without it a write that needs the delete refuses",
    )
    parser.add_argument("--symbols", nargs="*", default=[], help="limit to these symbols")
    args = parser.parse_args()
    if args.massive_rule == "v2" and args.sources != ["massive"]:
        parser.error("--massive-rule v2 applies to --sources massive only")
    if args.massive_rule != "v2" and (args.claimed_groups is not None or args.remove_old_claims):
        parser.error("--claimed-groups and --remove-old-claims apply to --massive-rule v2 only")
    if args.massive_rule == "v2" and not args.dry_run and args.claimed_groups is None:
        parser.error("--massive-rule v2 needs --claimed-groups to write")
    claimed = (
        read_claimed_groups(args.claimed_groups) if args.claimed_groups is not None else frozenset()
    )
    try:
        init_otel_providers(f"indicagent-{_JOB}")
    except OTelInitError:
        pass
    settings = Settings()
    db_dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    sources = [_CLI_SOURCES[s] for s in args.sources]
    if SOURCE_MASSIVE in sources:
        if len(sources) > 1:
            parser.error("--sources massive runs alone")
        writer: BaseBatch = MassiveDividendWriter(
            db_dsn, args.symbols, args.dry_run, args.massive_rule, claimed, args.remove_old_claims
        )
    else:
        if args.dry_run:
            parser.error("--dry-run applies to --sources massive only")
        writer = DividendEventWriter(db_dsn, settings, sources, args.symbols)
    asyncio.run(writer.run())


if __name__ == "__main__":
    main()

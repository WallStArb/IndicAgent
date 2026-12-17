#!/usr/bin/env python3
"""Regime Coverage Auditor — oneshot canary for todo 169.

Checks that every active corpus symbol has AT LEAST ONE non-null feature_vectors.regime row
(per-symbol walk-forward HMM label, written by the rebuild's regime kernels). A symbol with
100% NULL regime is a silent gap: the kernel can degenerate-skip a symbol for every (tf) cell
without anything else in the pipeline noticing (found by accident, todo 168, 7 symbols
affected for years). This canary exists so the NEXT such gap is caught immediately
instead of by accident during an unrelated investigation.

A gap whose history is too short to hold a label is true by construction and is derived, never
listed: on every timeframe the symbol has rows at, the bars the writer could have read (from its
proven start through its last stored row) stop at or before the trend family's first labelable
row (`RegimeFamilySpec.first_labelled_row`). It ends by itself at the first rebuild that stores a
longer series.

Any other gap is alert-worthy unless it is a registered exception. APR key
`alpha.regime.coverage_auditor.known_exceptions` is a JSON list of `{symbol, kind, reason,
clears_on, expires, todo}`: a symbol whose stored regime is all NULL for a diagnosed reason
(a degenerate fit; 186-18, todo 341, todo 754). `kind` is
`rebuild_pending` (needs `expires` and `clears_on`, the trigger that ends it, for example "186-26
rebuild"), `known_defect` (a tracked data or input defect that is not fixed yet; needs `expires` and
the `todo` that owns the fix) or `permanent_degenerate` (needs a reason, no expiry; capped by APR
`alpha.regime.coverage_auditor.max_permanent_exceptions` and listed in the log on every run).
The job fails only on an unregistered gap or an exception past its `expires` date, so the nightly
unit carries information again. Gauges `regime_coverage_auditor_exceptions_live` and
`regime_coverage_auditor_days_to_earliest_expiry` carry the unexpired count and the days left. An
exception is added by an operator after a diagnosis (`scripts/infrastructure/
features_regime_kernel_coverage_sweep.py` classifies the cell; it reads the whole series and
ignores the proven start, so cut the series there before trusting it), always with an expiry: it
is a review date, renewed with a fresh diagnosis or removed. A listed symbol that is no longer a gap, or whose gap is now derived,
logs a `stale_exception` warning and does not fail. A malformed list (missing symbol, reason or
expires, or an unparseable date) fails the job at startup rather than hiding gaps.

An empty `feature_vectors` is unaudited and fails the job (status `empty_table`), except while a
rebuild fills it: the newest `corpus_run` is `started` and younger than APR
`alpha.regime.coverage_auditor.rebuild_grace_days` (status `empty_rebuild_in_progress`, exit 0). The
age bound keeps a run that died without closing from excusing the empty table forever.

Usage:
    python services/regime_coverage_auditor.py
"""

from __future__ import annotations

import json
import sys
import time
from collections.abc import Collection
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import psycopg
import structlog
from opentelemetry import metrics as _otel_metrics
from psycopg.rows import dict_row

project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from services.batch_support.db import load_config_service_sync
from src.config.settings import Settings
from src.core.service_utils import setup_service_logging
from src.intelligence.bars.integrity_checks import INFO_PROVEN_START
from src.intelligence.bars.verdict_gate import MONITOR_TYPE
from src.intelligence.features.kernels._hmm import FAMILY_SPECS, FAMILY_TREND, HmmConfig
from src.observability.metrics import JOB_COMPLETED_TOTAL, flush_and_shutdown_metrics
from src.observability.otel import OTelInitError, init_otel_providers

setup_service_logging("logs/regime_coverage_auditor.log")

_logger = structlog.get_logger(__name__)

_JOB = "regime-coverage-auditor"
_EXCEPTIONS_KEY = "alpha.regime.coverage_auditor.known_exceptions"
_MAX_PERMANENT_KEY = "alpha.regime.coverage_auditor.max_permanent_exceptions"
_REBUILD_GRACE_KEY = "alpha.regime.coverage_auditor.rebuild_grace_days"

KIND_REBUILD = "rebuild_pending"
KIND_DEFECT = "known_defect"
KIND_PERMANENT = "permanent_degenerate"
# What each expiring kind must carry besides symbol, kind and reason.
_EXPIRING_KINDS = {KIND_REBUILD: ("expires", "clears_on"), KIND_DEFECT: ("expires", "todo")}
_KINDS = (*_EXPIRING_KINDS, KIND_PERMANENT)

# Per-service instruments, the repo's pattern for service-owned metrics (src/observability/metrics.py
# is Ring 0 and takes no domain-named instruments, todo 465).
_meter = _otel_metrics.get_meter("indicagent")
_EXCEPTIONS_LIVE = _meter.create_gauge(
    "regime_coverage_auditor_exceptions_live",
    description="Registered coverage exceptions that have not expired",
)
_DAYS_TO_EARLIEST_EXPIRY = _meter.create_gauge(
    "regime_coverage_auditor_days_to_earliest_expiry",
    description="Days until the earliest expiry among live exceptions (unset when none expires)",
)

_HAS_ROWS_SQL = "SELECT EXISTS (SELECT 1 FROM feature_vectors) AS has_rows"

_REBUILD_IN_PROGRESS_SQL = """
    SELECT coalesce(
        (SELECT status = 'started' AND created_at > now() - make_interval(days => %s)
         FROM corpus_run ORDER BY created_at DESC LIMIT 1),
        false) AS in_progress
"""

_COVERAGE_GAP_SQL = """
    SELECT fv.symbol, count(*) AS total_rows, count(fv.regime) AS non_null_regime_rows
    FROM feature_vectors fv
    JOIN instruments i ON i.symbol = fv.symbol AND i.is_active
    GROUP BY fv.symbol
    HAVING count(fv.regime) = 0
    ORDER BY fv.symbol
"""

# The writer's own proven-start read (backfill_feature_factory._PROVEN_STARTS_SQL). Copied, not
# imported: that module configures logging at import and its closure is the writer's code key. A
# unit test holds the two strings equal.
_PROVEN_STARTS_SQL = """
SELECT DISTINCT ON (subject) split_part(subject, '|', 1), metric_value, passed
FROM integrity_monitor
WHERE monitor_type = %s AND metric_name = %s AND subject = ANY(%s)
ORDER BY subject, evaluated_at DESC
"""

_STORED_END_SQL = """
    SELECT tf, max(bar_ts) AS last_bar FROM feature_vectors WHERE symbol = %s GROUP BY tf
"""

# The newest row stored at a tf by any name. ORDER BY/LIMIT reads the time index; a grouped max()
# scans every chunk.
_NEWEST_STORED_SQL = """
    SELECT bar_ts AS last_bar FROM feature_vectors WHERE tf = %s ORDER BY bar_ts DESC LIMIT 1
"""

_TOTAL_BARS_SQL = """
    SELECT count(*) AS n_bars FROM market_data_ohlcv_tradeable
    WHERE symbol = %s AND timeframe = %s
"""

# Capped one past the threshold: only "at most `needed` bars" matters.
_BARS_THROUGH_SQL = """
    SELECT count(*) AS n_bars FROM (
        SELECT 1 FROM market_data_ohlcv_tradeable
        WHERE symbol = %s AND timeframe = %s AND "timestamp" >= %s AND "timestamp" <= %s
        LIMIT %s
    ) capped
"""


@dataclass(frozen=True)
class KnownException:
    """One registered coverage gap: why it is expected, what ends it (`clears_on`), the todo that
    tracks it, and the last day it is honored (`expires`, None for a permanent entry)."""

    symbol: str
    kind: str
    reason: str
    expires: date | None
    clears_on: str | None
    todo: str | None


@dataclass(frozen=True)
class AuditResult:
    """`unregistered` and `expired` fail the job; `short_history`, `excepted` and
    `stale_exceptions` do not."""

    unregistered: list[str]
    expired: list[str]
    excepted: list[KnownException]
    stale_exceptions: list[KnownException]
    short_history: list[str]

    @property
    def failed(self) -> bool:
        return bool(self.unregistered or self.expired)


def _text(entry: dict[str, Any], key: str) -> str:
    return str(entry.get(key) or "").strip()


def parse_known_exceptions(raw: Any, max_permanent: int = 5) -> list[KnownException]:
    """The APR value (a JSON string, or the list a json-typed key already parsed to) as
    `KnownException`s. Raises ValueError on anything malformed: a missing or empty symbol, kind or
    reason, an unknown kind, a `rebuild_pending` entry without an ISO `expires` and a `clears_on`,
    a `known_defect` entry without an ISO `expires` and a `todo`,
    a `permanent_degenerate` entry with an expiry, a duplicate symbol, or more than
    `max_permanent` permanent entries."""
    entries = json.loads(raw) if isinstance(raw, str) else raw
    if not isinstance(entries, list):
        raise ValueError(f"{_EXCEPTIONS_KEY} must be a JSON list, got {type(entries).__name__}")
    parsed: list[KnownException] = []
    for index, entry in enumerate(entries):
        where = f"{_EXCEPTIONS_KEY}[{index}]"
        if not isinstance(entry, dict):
            raise ValueError(f"{where} must be an object")

        missing = [k for k in ("symbol", "kind", "reason") if not _text(entry, k)]
        if missing:
            raise ValueError(f"{where} is missing {missing}")
        kind = _text(entry, "kind")
        if kind not in _KINDS:
            raise ValueError(f"{where} kind {kind!r} is not one of {_KINDS}")
        expires: date | None = None
        if kind in _EXPIRING_KINDS:
            missing = [k for k in _EXPIRING_KINDS[kind] if not _text(entry, k)]
            if missing:
                raise ValueError(f"{where} ({kind}) is missing {missing}")
            try:
                expires = date.fromisoformat(_text(entry, "expires"))
            except ValueError as error:
                raise ValueError(
                    f"{where} expires {entry['expires']!r} is not an ISO date"
                ) from error
        elif _text(entry, "expires"):
            raise ValueError(f"{where} ({kind}) must not carry an expiry")
        parsed.append(
            KnownException(
                symbol=_text(entry, "symbol"),
                kind=kind,
                reason=_text(entry, "reason"),
                expires=expires,
                clears_on=_text(entry, "clears_on") or None,
                todo=_text(entry, "todo") or None,
            )
        )
    symbols = [e.symbol for e in parsed]
    if len(set(symbols)) != len(symbols):
        raise ValueError(f"{_EXCEPTIONS_KEY} lists a symbol more than once")
    n_permanent = sum(e.kind == KIND_PERMANENT for e in parsed)
    if n_permanent > max_permanent:
        raise ValueError(
            f"{_EXCEPTIONS_KEY} has {n_permanent} permanent entries, above the cap {max_permanent}"
        )
    return parsed


def evaluate_gaps(
    gap_symbols: list[str],
    exceptions: list[KnownException],
    today: date,
    short_history: Collection[str] = (),
) -> AuditResult:
    """Split the gap symbols into short_history (derived, needs no entry), unregistered, expired
    (an exception whose `expires` is before `today`) and excepted; exceptions for symbols that
    are no longer gaps, or are derived, are stale."""
    by_symbol = {e.symbol: e for e in exceptions}
    unregistered: list[str] = []
    expired: list[str] = []
    excepted: list[KnownException] = []
    unexplained = [s for s in gap_symbols if s not in short_history]
    for symbol in unexplained:
        entry = by_symbol.get(symbol)
        if entry is None:
            unregistered.append(symbol)
        elif entry.expires is not None and entry.expires < today:
            expired.append(symbol)
        else:
            excepted.append(entry)
    gaps = set(unexplained)
    stale = [e for e in exceptions if e.symbol not in gaps]
    short = [s for s in gap_symbols if s in short_history]
    return AuditResult(unregistered, expired, excepted, stale, short)


def _connect_db(settings: Settings) -> psycopg.Connection:
    conn = psycopg.connect(
        settings.database_url, options="-c idle_in_transaction_session_timeout=0"
    )
    conn.autocommit = True
    return conn


def _table_has_rows(cur: psycopg.Cursor) -> bool:
    """Whether feature_vectors holds any row: an empty table has no gaps to find, which must not
    read as a clean audit."""
    cur.execute(_HAS_ROWS_SQL)
    return bool(cur.fetchone()["has_rows"])


def _rebuild_in_progress(cur: psycopg.Cursor, grace_days: int) -> bool:
    """Whether the newest corpus_run is still `started` and no older than `grace_days`."""
    cur.execute(_REBUILD_IN_PROGRESS_SQL, (grace_days,))
    return bool(cur.fetchone()["in_progress"])


def _fetch_coverage_gaps(cur: psycopg.Cursor) -> list[str]:
    """Pure-ish helper — exported for unit tests. Takes an open cursor, returns the
    list of active symbols with zero non-null feature_vectors.regime rows. An inactive name (a
    dead name kept for history, todo 664) is out of scope for this canary."""
    cur.execute(_COVERAGE_GAP_SQL)
    return [row["symbol"] for row in cur.fetchall()]


def _fetch_proven_starts(cur: psycopg.Cursor, symbols: list[str]) -> dict[str, datetime]:
    """The latest passing `proven_start_1d` fact per name; a name without one is absent."""
    cur.execute(
        _PROVEN_STARTS_SQL,
        (MONITOR_TYPE, INFO_PROVEN_START, [f"{symbol}|1d" for symbol in symbols]),
    )
    return {
        row["split_part"]: datetime.combine(
            date.fromordinal(int(row["metric_value"])), datetime.min.time(), tzinfo=UTC
        )
        for row in cur.fetchall()
        if row["passed"]
    }


def _fetch_short_history(
    cur: psycopg.Cursor, symbols: list[str], params: HmmConfig
) -> dict[str, dict[str, str]]:
    """The gap symbols that cannot hold a trend label yet, as
    {symbol: {tf: "bars/needed (N total)"}}. N is every tradeable bar, so a name that is short only
    because of its proven start shows in the log.

    A timeframe counts only when the name's last stored row is the newest at that tf: a name the
    rebuild stopped writing would otherwise stay short forever. Every timeframe with stored rows must have at least one and at most `needed` tradeable bars
    from the proven start (the series start when there is none, as the writer reads) through the
    last stored row. No bars is not short: rows without bars are not explained by history."""
    spec = FAMILY_SPECS[FAMILY_TREND]
    floors = _fetch_proven_starts(cur, symbols)
    short: dict[str, dict[str, str]] = {}
    newest: dict[str, datetime] = {}
    for symbol in symbols:
        floor = floors.get(symbol, datetime(1970, 1, 1, tzinfo=UTC))
        cur.execute(_STORED_END_SQL, (symbol,))
        cells: dict[str, str] = {}
        for row in cur.fetchall():
            tf = row["tf"]
            if tf not in newest:
                cur.execute(_NEWEST_STORED_SQL, (tf,))
                newest[tf] = cur.fetchone()["last_bar"]
            if row["last_bar"] != newest[tf]:
                break
            needed = spec.first_labelled_row(params, tf)
            cur.execute(_BARS_THROUGH_SQL, (symbol, tf, floor, row["last_bar"], needed + 1))
            n_bars = cur.fetchone()["n_bars"]
            if not 0 < n_bars <= needed:
                break
            cur.execute(_TOTAL_BARS_SQL, (symbol, tf))
            cells[tf] = f"{n_bars}/{needed} ({cur.fetchone()['n_bars']} total)"
        else:
            if cells:
                short[symbol] = cells
    return short


def main() -> None:
    try:
        init_otel_providers(service_name=_JOB)
    except OTelInitError as error:
        _logger.warning("regime_coverage_auditor.otel_init_failed", error=str(error))

    t0 = time.monotonic()
    status = "success"
    exit_code = 0
    conn = None

    try:
        settings = Settings()
        conn = _connect_db(settings)
        cfg = load_config_service_sync(conn)
        exceptions = parse_known_exceptions(
            cfg.get_sync(_EXCEPTIONS_KEY, "[]"), int(cfg.get_sync(_MAX_PERMANENT_KEY, 5))
        )
        with conn.cursor(row_factory=dict_row) as cur:
            empty = not _table_has_rows(cur)
            rebuilding = empty and _rebuild_in_progress(
                cur, int(cfg.get_sync(_REBUILD_GRACE_KEY, 7))
            )
            gap_symbols = [] if empty else _fetch_coverage_gaps(cur)
            short_history = (
                _fetch_short_history(cur, gap_symbols, HmmConfig.from_values(cfg.get_sync))
                if gap_symbols
                else {}
            )

        today = datetime.now(UTC).date()
        live = [e for e in exceptions if e.expires is None or e.expires >= today]
        _EXCEPTIONS_LIVE.set(len(live))
        expiring = [(e.expires - today).days for e in live if e.expires is not None]
        if expiring:
            _DAYS_TO_EARLIEST_EXPIRY.set(min(expiring))

        if empty:
            status = "empty_rebuild_in_progress" if rebuilding else "empty_table"
            exit_code = 0 if rebuilding else 1
            _logger.warning(
                "regime_coverage_auditor.empty_table",
                rebuild_in_progress=rebuilding,
                note="feature_vectors has no rows; regime coverage is unaudited",
            )
        else:
            result = evaluate_gaps(gap_symbols, exceptions, today, short_history)
            if short_history:
                _logger.info(
                    "regime_coverage_auditor.gap_history_short",
                    n_symbols=len(short_history),
                    bars_of_needed=short_history,
                )
            permanent = [e for e in exceptions if e.kind == KIND_PERMANENT]
            if permanent:
                _logger.info(
                    "regime_coverage_auditor.permanent_exceptions",
                    symbols=[e.symbol for e in permanent],
                    reasons={e.symbol: e.reason for e in permanent},
                )
            if result.excepted:
                _logger.info(
                    "regime_coverage_auditor.gap_excepted",
                    n_symbols=len(result.excepted),
                    excepted={
                        e.symbol: f"{e.kind}: {e.reason} (todo {e.todo}, until {e.expires}, clears on {e.clears_on})"
                        for e in result.excepted
                    },
                )
            for entry in result.stale_exceptions:
                _logger.warning(
                    "regime_coverage_auditor.stale_exception",
                    symbol=entry.symbol,
                    reason=entry.reason,
                    note="the entry covers nothing (the symbol has labels now, or its history is "
                    "too short, which is derived); remove the entry from APR",
                )
            if result.failed:
                _logger.warning(
                    "regime_coverage_auditor.gap_found",
                    n_symbols=len(result.unregistered) + len(result.expired),
                    unregistered=result.unregistered,
                    expired=result.expired,
                    note="feature_vectors.regime is 100% NULL for these symbols and no live "
                    "exception covers them. Diagnose with "
                    "scripts/infrastructure/features_regime_kernel_coverage_sweep.py, then register "
                    "an exception (with an expiry) or fix the cause. See todo 168 for the "
                    "fix-direction precedent (near-miss vs true degenerate-collapse split).",
                )
                status = "gap_found"
                exit_code = 1
            elif result.excepted or result.short_history:
                _logger.info("regime_coverage_auditor.no_unregistered_gap_found")
            else:
                _logger.info("regime_coverage_auditor.no_gap_found")

        elapsed = time.monotonic() - t0
        _logger.info(
            "regime_coverage_auditor.complete",
            elapsed_s=round(elapsed, 2),
            status=status,
        )

    except Exception as error:
        _logger.error("regime_coverage_auditor.run_failed", error=str(error))
        status = "failure"
        exit_code = 1
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception:
                pass
        JOB_COMPLETED_TOTAL.add(1, {"job": _JOB, "status": status})
        flush_and_shutdown_metrics()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()

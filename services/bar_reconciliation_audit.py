"""D7 nightly reconciliation audit (phase 185 plan 23, D-26, todo 462).

One oneshot, on its own daily timer (indicagent-bar-reconciliation-audit.timer, 06:00 UTC,
since the 189-06 cutover; it was chained from the nightly backfill before), that audits each
independent view of a bar against the others and surfaces drift, including the failure
modes phase 185 itself introduces (skipped nightlies, stray writers, switches out of sync
with the venue study):

- route_disagreement: a venue-routed D1 close vs the SMART close for the same day.
- adjusted_vs_trades: a step in the ADJUSTED_LAST / TRADES ratio on a day with no recorded
  dividend or corporate action.
- unexplained_seams: a close-to-close jump beyond the robust-scale threshold with no
  corporate action and no quarantine flag.
- late_heads: a moved name whose canonical history starts after its first known trade.
- listing_venue_coverage: a moved 1d-eligible name with no listing_venue rows or no closed
  former-venue span (D6, plan 185-24).
- unconfirmed_empty: an ohlcv_empty_history row no set of every-route answers confirms.
- dividend_freshness: Yahoo dividend coverage trailing the last session.
- nightly_skipped: the newest Alpaca nightly fetch run (its ohlcv_request rows) holds a failed
  request or ended long ago; a run still answering is unjudged, never a finding (todo 513).
- stray_sources: 1d/15m/1h rows with a (vendor, kind) the derivation does not write.
- switches: venue switches differing from the venue study verdict.
- spread_leg_pairs: a current spread_leg tag whose evidence pair is missing, malformed, itself,
  not an instrument, or not reciprocal (todo 678; src/intelligence/spread_leg_pairs.py).
- isolated_wick: bars the tradeable view serves on 1d, 1h, 15m or 5m whose wick the scrub rule
  isolated_wick flags (todo 594), counted per name and timeframe; a bar the scrub has not judged
  yet (a new intraday bar) or a dropped quarantine entry shows here.
- grid_recompute (todo 657, in the intraday report): the stored canonical 15m and 1h rows of the
  scoped months against the derivation of the current 5m bars, field by field.
- completeness and masked_slots (todo 462): per (symbol, timeframe, year) the share of
  expected session slots that hold a real bar or lie inside an answered request window,
  and the 15m/1h slots that hide real 5m volume behind a placeholder or a hole.

- the 1d verdict report (plan 185-33, data layer integrity design section 6): one integrity_monitor
  row per (symbol, 1d, check) with monitor_type bar_integrity, written every run, for every
  active name (the backfill dimension; todo 502 — a promotion candidate is judged, never
  absent): session_coverage, policy_conformance, lineage_missing, canonical_recompute
  (d2-v2 recomputed equals stored, bit-exact), digest_fresh, unexplained_seam,
  split_continuity and report_age, plus refused_head_1d as an informational row. The pure judgement is
  src/intelligence/bars/integrity_checks.judge_name_1d; the gates (185-41) read the rows.

Observability only, the classification-coverage contract: a finding is reported loudly
(an integrity_monitor fact, an OTel metric labeled by check, and by timeframe or year
where the plan says so, never by symbol; the per-symbol detail goes to the log at error
level), never through the exit code. Only a runtime error fails the run (BaseBatch D-06).

The checks are pure functions (no connection, no clock) so each is tested on fixtures;
the class below only loads their inputs and reports their results.
"""

from __future__ import annotations

import asyncio
import json
import multiprocessing
import sys
from collections import defaultdict
from collections.abc import AsyncIterator, Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
from time import monotonic, perf_counter
from typing import Any, NamedTuple

import asyncpg
import psycopg
import structlog

from services.bar_derivation import (
    _RAW_DAILY_KINDS,
    _RAW_DAILY_VENDORS,
    _RAW_DAILY_ZONES,
    _SELECT_1D_FLAG_RULES_SQL,
    _SELECT_CURRENT_1D_DIGESTS_SQL,
    _SELECT_DAILY_RAW_SQL,
    _SELECT_DAILY_SPLITS_SQL,
    _SELECT_POLICY_1D_SQL,
    _SELECT_STORED_1D_SQL,
    CANONICAL_1D_DIMENSION,
    read_daily_cutover,
    split_record,
)
from services.bar_hold import Hold
from services.bar_hold import held as read_held
from services.bar_integrity_intraday import (
    INTRADAY_DIGEST_TFS,
    IntradayVerdict,
    SessionCalendar,
    SlotCoveragePolicy,
    answered_windows_5m,
    day_start,
    judge_name_intraday,
    load_intraday_inputs,
    load_slot_coverage_inputs,
    session_slots,
    slot_coverage_verdicts,
)
from services.bar_reconciliation_checks import (
    ALLOWED_PAIRS,
    KIND_ADJUSTED,
    KIND_TRADES,
    SWITCH_VERDICT_TF,
    AdjustedRun,
    CheckResult,
    CompletenessCell,
    SeriesSelection,
    SplitRow,
    adjusted_pairs,
    bucket_fine_volume,
    check_adjusted_vs_trades,
    check_completeness,
    check_dividend_freshness,
    check_held_names,
    check_isolated_wick,
    check_late_heads,
    check_listing_venue_coverage,
    check_masked_slots,
    check_nightly_skipped,
    check_partial_daily,
    check_route_disagreement,
    check_split_effective_date_basis,
    check_split_recorded_after_selection,
    check_stray_sources,
    check_switches,
    check_unconfirmed_empty,
    check_unexplained_seams,
    completeness_cells,
    confirmed_spans_from_requests,
    nightly_run_status,
    wick_window,
)
from services.batch_support.config import cfg as _cfg
from services.batch_support.db import load_apr_dict_async
from services.batch_support.pool import make_worker_pool
from services.ohlcv_coverage_writer import rebuild_from_stored_state, take_ledger_lock
from src.config.settings import Settings, dimension_where_clause
from src.core.agent.base_batch import BaseBatch
from src.core.bar_accumulator import _TF_MINUTES
from src.core.database_manager import _setup_codecs
from src.core.integrity_monitor import emit_integrity_fact_async, emit_integrity_facts_async
from src.core.market_calendar import get_market_calendar
from src.core.models import AssetClass
from src.intelligence.bars.daily_rule import PolicyRow, observation_from_raw
from src.intelligence.bars.derivation import Observation, SplitRecord
from src.intelligence.bars.gap_plan import (
    COVERAGE_ROUTE,
)
from src.intelligence.bars.integrity_checks import (
    CHECK_FRESHNESS_1D,
    CHECK_GRID_RECOMPUTE,
    CHECKS_1D,
    CHECKS_INTRADAY,
    INFO_DIGEST_FULL_SWEEP,
    INFO_HELD,
    INFO_PROVEN_START,
    INFO_REFUSED_HEAD,
    INFO_UNSERVED_PRIMARY,
    SWEEP_SUBJECT,
    NameInputs1d,
    NameReport1d,
    StoredBar,
    digest_scope,
    judge_name_1d,
)
from src.intelligence.bars.restatement import BASIS_SIGNATURES
from src.intelligence.bars.scrub_rules import ScrubParams, isolated_wick
from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.bars.sources import (
    CANONICAL_1D_KINDS,
    CANONICAL_1D_VENDORS,
    GRID_SOURCE_TF,
    GRID_TIMEFRAMES,
)
from src.intelligence.bars.vendor_kind import (
    DERIVED_PAIR,
    VENDOR_IBKR,
)
from src.intelligence.spread_leg_pairs import spread_leg_problems
from src.observability.metrics import counter, point_gauge
from src.observability.otel import OTelInitError, init_otel_providers
from src.providers.base import VENUE_ROUTE_ALIASES

logger = structlog.get_logger(__name__)

_JOB = "bar-reconciliation-audit"

# Labeled {check} only: never by symbol (cardinality, T-185-23-04); the per-symbol detail
# stays in the log and integrity_monitor.
FINDINGS_TOTAL = counter(
    "bar_reconciliation_findings_total",
    "D7 reconciliation audit findings per run, labeled by check only (never by symbol).",
)


# ---------------------------------------------------------------------------
# BaseBatch oneshot. A finding never raises; a runtime error propagates.
# ---------------------------------------------------------------------------

_MONITOR_TYPE = "bar_reconciliation"
_REPO_ROOT = Path(__file__).resolve().parents[1]
# The Alpaca nightly's runs, read from its request ledger rows (service identity, APR-exempt):
# one fetch_run_id per run, a failed or timed-out request is an error outcome. The IBKR fetcher's status file
# this check used to read is gone (todo 513).
NIGHTLY_SOURCE = "alpaca"
NIGHTLY_CALLER = "alpaca-nightly%"
_NIGHTLY_RUN_SQL = """
SELECT max(answered_at) AS finished_at,
       count(*) AS n_requests,
       count(*) FILTER (WHERE outcome IN ('failed', 'timeout')) AS n_failed
FROM ohlcv_request
WHERE source = $1 AND caller LIKE $2 AND answered_at >= $3
GROUP BY fetch_run_id
ORDER BY max(answered_at) DESC
LIMIT 1
"""
_VERDICT_FILE = _REPO_ROOT / "config" / "bars" / "venue_study_verdict.json"
# bar_derivation's flag rule for a derived bar with an unanswered constituent slot.
_PARTIAL_RULE = "partial_constituents"
_GRID_MINUTES: dict[str, int] = {GRID_SOURCE_TF: 5, **GRID_TIMEFRAMES}

COMPLETENESS_SHARE = point_gauge(
    "bar_reconciliation_completeness_share",
    "D7 pooled share of expected session slots holding a real bar or inside an answered "
    "request window, labeled by check and timeframe only (todo 462).",
)

# Alert inputs (plan 185-41, design section 8). Labels are check or source only: the collector
# drops a metric that carries a `job` label (todo 498). A oneshot's gauges leave the Prometheus
# exporter minutes after the run, so the Grafana rules read them through last_over_time.
BAR_INTEGRITY_FAILING_NAMES = point_gauge(
    "bar_integrity_failing_names",
    "Names failing each bar_integrity check in the latest D7 report, labeled by check only.",
)
BAR_INTEGRITY_REPORT_AGE_SECONDS = point_gauge(
    "bar_integrity_report_age_seconds",
    "Seconds between the previous bar_integrity report and this D7 run's start (no labels).",
)
BAR_INTEGRITY_REPORT_MAX_AGE_SECONDS = point_gauge(
    "bar_integrity_report_max_age_seconds",
    "threshold.bar_integrity.report_max_age_hours in seconds, the limit the age is judged "
    "against (no labels).",
)
OHLCV_LOAD_REFUSED_24H = point_gauge(
    "ohlcv_load_refused_24h",
    "ohlcv_load rows with outcome refused or gated in the 24 h before this D7 run, labeled by "
    "source only.",
)
OHLCV_RESTATEMENT_UNREVIEWED_BASIS = point_gauge(
    "ohlcv_restatement_unreviewed_basis_flags",
    "ohlcv_restatement_flag rows with a basis-change signature (price_ratio, volume_ratio, "
    "time_shift) and no review at this D7 run (no labels; fourth review of 191-07, finding 2). "
    "Cleared by scripts/ops/bars/ops_restatement_review.py --mark.",
)
_UNREVIEWED_BASIS_SQL = """
SELECT count(*) FROM ohlcv_restatement_flag
WHERE reviewed_at IS NULL AND signatures && $1::text[]
"""
# The ohlcv_load.source values a live writer loads under; each gets a gauge point every run. The
# CHECK constraint still admits a retired source for the deleted loader's history.
LOAD_SOURCES = ("ibkr", "derived")
_REFUSED_LOADS_24H_SQL = """
SELECT source, count(*) AS n FROM ohlcv_load
WHERE outcome IN ('refused', 'gated') AND loaded_at >= $1 GROUP BY source
"""
# Newest verdict row before this run writes any (the report age's start).
_NEWEST_VERDICT_SQL = """
SELECT max(evaluated_at) FROM integrity_monitor WHERE monitor_type = $1
"""


_APR_PATTERNS = [
    "threshold.bar_reconciliation.%",
    "infra.bar_derivation.%",
    "infra.ibkr.venue_fallback.%",
    "threshold.bar_integrity.%",
    "threshold.split_continuity.rel_tol",
    "infra.bar_integrity.%",
    "infra.selection_gate.request_load_match_s",
]

# The stores are ohlcv_raw and ohlcv_revision (plan 191-09): one current row per (bar, vendor,
# kind), last-wins (D-191-N); a former route is a vendor and kind (SMART TRADES = ibkr
# smart_trades, SMART ADJUSTED_LAST = ibkr smart_adjusted, a listing venue = ibkr venue_<route>).
# The stored corpus's LEGACY_IMPORT rows were loaded into
# smart_trades by their source; reads that judged route SMART alone keep them out through the
# serving request's route. served_at is the serve of the current value (fetched_at before).
_SMART_OBS_SQL = """
SELECT r.symbol, (r."timestamp" AT TIME ZONE 'UTC')::date AS bar_date, r.open, r.close,
       r.volume, COALESCE(r.served_at, q.answered_at) AS fetched_at
FROM ohlcv_raw r JOIN ohlcv_request q ON q.request_id = r.request_id
WHERE r.symbol = ANY($1::text[]) AND r.timeframe = '1d' AND r.vendor = 'ibkr' AND r.kind = $3
  AND r."timestamp" >= $2::date::timestamp AT TIME ZONE 'UTC' AND q.route = 'SMART'
ORDER BY r.symbol, r."timestamp"
"""
_VENUE_OBS_SQL = """
SELECT r.symbol, (r."timestamp" AT TIME ZONE 'UTC')::date AS bar_date,
       upper(substr(r.kind, 7)) AS route, r.close
FROM ohlcv_raw r
WHERE r.timeframe = '1d' AND r.vendor = 'ibkr'
  AND r.kind = ANY(SELECT 'venue_' || lower(v) FROM unnest($2::text[]) AS v)
  AND r."timestamp" >= $1::date::timestamp AT TIME ZONE 'UTC'
ORDER BY r.symbol, r."timestamp", r.kind
"""
# The latest fetch run per symbol that answered both SMART series, when it ended (its last
# answer), and the span and answer time of its ADJUSTED_LAST request(s): one run is one
# ADJUSTED_LAST basis (IBKR re-bases the series with every dividend).
_ADJUSTED_RUNS_SQL = """
SELECT DISTINCT ON (symbol) symbol, run_end, adjusted_from, adjusted_to, adjusted_answered
FROM (
    SELECT symbol, fetch_run_id, max(answered_at) AS run_end,
           min(window_start) FILTER (WHERE what_to_show = 'ADJUSTED_LAST') AS adjusted_from,
           max(window_end) FILTER (WHERE what_to_show = 'ADJUSTED_LAST') AS adjusted_to,
           min(answered_at) FILTER (WHERE what_to_show = 'ADJUSTED_LAST') AS adjusted_answered
    FROM ohlcv_request
    WHERE timeframe = '1d' AND source = 'ibkr' AND route = 'SMART' AND outcome = 'bars'
      AND what_to_show IN ('TRADES', 'ADJUSTED_LAST') AND caller NOT LIKE 'test-%'
      AND fetch_run_id IS NOT NULL
    GROUP BY symbol, fetch_run_id
    HAVING count(DISTINCT what_to_show) = 2
) runs
ORDER BY symbol, run_end DESC
"""
# Both SMART series from $1 on, as raw holds them now and as each change displaced them: an
# ohlcv_revision row holds the value a load replaced, and that load's time bounds it. Offers
# older than raw when offered (origin superseded) were never stored.
_PAIR_CURRENT_SQL = """
SELECT symbol, kind, ("timestamp" AT TIME ZONE 'UTC')::date AS bar_date, close, served_at
FROM ohlcv_raw
WHERE timeframe = '1d' AND vendor = $2 AND kind = ANY($3::text[])
  AND "timestamp" >= $1::date::timestamp AT TIME ZONE 'UTC'
"""
_PAIR_DISPLACED_SQL = """
SELECT v.symbol, v.kind, (v."timestamp" AT TIME ZONE 'UTC')::date AS bar_date, v.old_close,
       l.loaded_at
FROM ohlcv_revision v JOIN ohlcv_load l ON l.load_id = v.load_id
WHERE v.timeframe = '1d' AND v.vendor = $2 AND v.kind = ANY($3::text[])
  AND v."timestamp" >= $1::date::timestamp AT TIME ZONE 'UTC' AND v.origin <> 'superseded'
"""
_LISTING_SQL = """
SELECT DISTINCT ON (symbol) symbol, primary_exchange FROM ohlcv_request
WHERE symbol = ANY($1::text[]) AND timeframe = '1d' AND source = 'ibkr' AND route = 'SMART'
  AND what_to_show = 'TRADES' AND primary_exchange IS NOT NULL AND caller NOT LIKE 'test-%'
ORDER BY symbol, answered_at DESC
"""
# Ex-dates of the two sources this check was calibrated on; massive rows (todo 651) stay out so
# a newly loaded source never widens what counts as explained.
_EXPLAINED_DATES_SQL = """
SELECT symbol, ex_date AS day FROM dividend_events WHERE symbol = ANY($1::text[]) AND ex_date >= $2
  AND source IN ('yahoo', 'ibkr_adjusted_last_ratio')
UNION
SELECT symbol, effective_date FROM corporate_action_current
WHERE symbol = ANY($1::text[]) AND effective_date >= $2
"""
_UNIVERSE_SQL = "SELECT i.symbol FROM instruments i WHERE {clause} ORDER BY i.symbol"
# Current rows only: a tag is in force from valid_from until valid_to (open when NULL).
# One row per symbol is structural: the primary key is (symbol, tag).
_SPREAD_LEG_SQL = """
SELECT symbol, evidence FROM instrument_tags
WHERE tag = 'spread_leg' AND valid_from <= now() AND (valid_to IS NULL OR valid_to > now())
"""
_INSTRUMENT_SYMBOLS_SQL = "SELECT symbol FROM instruments"
_DAILY_CLOSES_SQL = """
SELECT symbol, timestamp, close FROM market_data_ohlcv_tradeable
WHERE timeframe = '1d' AND symbol = ANY($1::text[]) AND timestamp >= $2
ORDER BY symbol, timestamp
"""
_ISOLATED_WICK_TFS = ("1d", "1h", "15m", "5m")
# Served bars at or past the wick ratio floor, with the adjacent traded bars (quarantined
# included, as the scrub sees them).
_WICK_CANDIDATES_SQL = """
SELECT c.symbol,
       c.open AS c_open, c.high AS c_high, c.low AS c_low, c.close AS c_close,
       p.open AS p_open, p.high AS p_high, p.low AS p_low, p.close AS p_close,
       n.open AS n_open, n.high AS n_high, n.low AS n_low, n.close AS n_close
FROM market_data_ohlcv_tradeable c
LEFT JOIN LATERAL (
    SELECT open, high, low, close FROM market_data_ohlcv_scrub_input x
    WHERE x.symbol = c.symbol AND x.timeframe = c.timeframe AND x."timestamp" < c."timestamp"
    ORDER BY x."timestamp" DESC LIMIT 1
) p ON true
LEFT JOIN LATERAL (
    SELECT open, high, low, close FROM market_data_ohlcv_scrub_input x
    WHERE x.symbol = c.symbol AND x.timeframe = c.timeframe AND x."timestamp" > c."timestamp"
    ORDER BY x."timestamp" LIMIT 1
) n ON true
WHERE c.timeframe = $1 AND c.low > 0
  AND (c.high >= $2 * greatest(c.open, c.close) OR least(c.open, c.close) >= $2 * c.low)
"""
_QUARANTINE_1D_SQL = """
SELECT symbol, timestamp FROM bar_quality_flag
WHERE timeframe = '1d' AND quarantine AND timestamp >= $1
"""
# Per moved-name candidate: the first venue-routed bar and the SMART head, both from the
# moved-name inventory (ohlcv_venue_head, over ohlcv_raw since migration 492).
_VENUE_FIRST_SQL = """
SELECT symbol, min(first_bar_date) AS first_bar, min(smart_head_date) AS smart_head
FROM ohlcv_venue_head
WHERE route = ANY($1::text[])
GROUP BY symbol
"""
# Raw table (allow-listed): the earliest canonical row (the retired synthetic_fill class is
# structurally gone since the pair columns are NOT NULL; plan 191-13).
_CANONICAL_HEAD_SQL = """
SELECT min(timestamp) FROM market_data_ohlcv
WHERE symbol = $1 AND timeframe = '1d'
"""
# The moved-name inventory restricted to the 1d-eligible names D6 writes, and what
# listing_venue holds for each.
_LISTING_COVERAGE_SQL = """
WITH moved AS (
    SELECT DISTINCT h.symbol FROM ohlcv_venue_head h
    JOIN instruments i ON i.symbol = h.symbol
    WHERE {clause} AND h.route = ANY($1::text[]) AND h.pre_move
      AND h.smart_head_date IS NOT NULL
)
SELECT m.symbol, count(lv.symbol) AS n_rows, count(lv.valid_to) AS n_closed
FROM moved m LEFT JOIN listing_venue lv ON lv.symbol = m.symbol
GROUP BY m.symbol
"""
_EMPTY_HISTORY_SQL = """
SELECT symbol, timeframe, verified_from, empty_through FROM ohlcv_empty_history
WHERE provider = 'ibkr'
"""
_EMPTY_ANSWERS_SQL = """
SELECT fetch_run_id, route, primary_exchange, window_start, window_end
FROM ohlcv_request
WHERE symbol = $1 AND timeframe = $2 AND what_to_show = 'TRADES' AND window_start IS NOT NULL
  AND (outcome = 'no_data' OR (route = 'SMART' AND outcome = 'bars'))
"""
_HAS_REAL_BAR_SQL = """
SELECT EXISTS (
    SELECT 1 FROM market_data_ohlcv_tradeable
    WHERE symbol = $1 AND timeframe = $2 AND timestamp >= $3 AND timestamp <= $4
)
"""
_DIVIDEND_COVERAGE_SQL = """
SELECT i.symbol, c.covered_to
FROM instruments i
LEFT JOIN dividend_event_coverage c ON c.symbol = i.symbol AND c.source = 'yahoo'
WHERE {clause} AND i.contract_details->>'asset_class' = $1
"""
# Raw table (allow-listed): counts every (vendor, kind), including the ones the view hides.
_SOURCE_COUNTS_SQL = """
SELECT timeframe, vendor, kind, symbol, count(*) AS n FROM market_data_ohlcv
WHERE timeframe = ANY($1::text[]) AND timestamp >= $2
GROUP BY 1, 2, 3, 4
"""
# Raw table (allow-listed): zero-volume provider bars are what the completeness and
# masked-slot checks classify (the placeholder class is gone with the pair columns).
_GRID_ROWS_SQL = """
SELECT timestamp, volume, vendor, kind FROM market_data_ohlcv
WHERE symbol = $1 AND timeframe = $2 AND timestamp >= $3 AND timestamp < $4
"""
_HAS_REAL_BEFORE_SQL = """
SELECT EXISTS (
    SELECT 1 FROM market_data_ohlcv
    WHERE symbol = $1 AND timeframe = $2 AND timestamp < $3
)
"""
_PARTIAL_FLAGS_SQL = """
SELECT timeframe, timestamp FROM bar_quality_flag
WHERE symbol = $1 AND timeframe = ANY($2::text[]) AND rule = $3
  AND timestamp >= $4 AND timestamp < $5
"""
_ALREADY_RECORDED_SQL = """
SELECT 1 FROM integrity_monitor WHERE monitor_type = $1 AND training_window_end = $2 LIMIT 1
"""


# ---------------------------------------------------------------------------
# The 1d verdict report (plan 185-33, data layer integrity design section 6): per-name loaders.
# The per-name reads are bar_derivation's own SQL (imported above), so the audit judges the same
# inputs the daily stage derives from.
# ---------------------------------------------------------------------------

_MONITOR_TYPE_VERDICT = "bar_integrity"
# Informational facts: reported, never failing (the name's history simply starts later).
_SPLIT_BASIS_CHECKS = ("split_recorded_after_selection", "split_effective_date_basis")
# Disclosed verdicts that never fail a fact or log an error: a finding is counted and shown, and
# nothing derives the job outcome from the checks mapping (todo 770 split basis checks).
_INFORMATIONAL_CHECKS = frozenset({"untraced_quarantined_1d", *_SPLIT_BASIS_CHECKS})
_VERDICT_GROUP_NAMES = 50

# Visible bars of the canonical lineage view with no request ids, and whether the tradeable view
# shows them (a hidden one is quarantined, counted in untraced_quarantined_1d instead). One
# set-based read: 185-38 measured the full view at 42 s, under the plan's 10 minute line.
_LINEAGE_MISSING_SQL = """
SELECT l.symbol, (l."timestamp" AT TIME ZONE 'UTC')::date AS bar_date,
       (t."timestamp" IS NOT NULL) AS visible
FROM canonical_bar_lineage l
LEFT JOIN market_data_ohlcv_tradeable t
  ON t.symbol = l.symbol AND t.timeframe = '1d' AND t."timestamp" = l."timestamp"
WHERE l.request_ids IS NULL
"""
# Sessions an answer says are empty: IBKR's confirmed empty history. A lone IBKR SMART no_data
# is not evidence (IBKR history starts at the last venue move), so ohlcv_request rows of IBKR
# do not count here. (The retired vendor's no_data windows were a second branch; the store holds
# none, checked 2026-10-29.)
# A name's recorded last session (migration 518, todo 519): freshness_1d judges it up to there.
_LISTING_END_SQL = "SELECT symbol, last_session FROM listing_end_current"
# The months a name's 5m tier covers: the month after a tier_5m as_of (the ledger is effective for
# the sessions after its month-end, research/membership.py); slot_coverage judges only these.
_TIER_5M_MONTHS_SQL = """
SELECT DISTINCT symbol,
       extract(year FROM date_trunc('month', as_of) + interval '1 month')::int AS year,
       extract(month FROM date_trunc('month', as_of) + interval '1 month')::int AS month
FROM universe_membership WHERE tier_5m
"""
# The current members of the universe (the latest membership month; todo 673).
_CURRENT_MEMBERS_SQL = (
    "SELECT DISTINCT symbol FROM universe_membership "
    "WHERE as_of = (SELECT max(as_of) FROM universe_membership)"
)
STALE_UNLISTED_CHECK = "freshness_1d_unlisted"
_SPLIT_BASIS_TIMEFRAMES = ("5m", "15m", "1h", "1d")
_EX_DATE_COLUMN_SQL = """
SELECT 1 FROM information_schema.columns
WHERE table_schema = current_schema() AND table_name = 'corporate_action'
  AND column_name = 'ex_date' LIMIT 1
"""
# Market splits are every split row but an operator route correction (corporate_actions.
# is_market_split; the same predicate as the canonical_bar_lineage view).
_MARKET_SPLITS_SQL = """
SELECT symbol, effective_date, recorded_at, NULL::date AS ex_date FROM corporate_action_current
WHERE action_type IN ('split', 'reverse_split')
  AND NOT (inferred_by = 'calendar_audit' AND detail ? 'rows_file')
"""
_MARKET_SPLITS_EX_SQL = _MARKET_SPLITS_SQL.replace("NULL::date AS ex_date", "ex_date")
# bar_content_digest is large (8.5M rows, 1.9 GB): every read is a (symbol, timeframe) primary-key
# prefix of a split name. selected_at is the newest computed_at of the months ending on or before
# the split's effective date; NULL when none does.
_SERIES_SELECTION_SQL = """
SELECT t.symbol, f.timeframe, t.effective_date,
       max(d.computed_at) FILTER (
           WHERE d.range_end <= (t.effective_date::timestamp AT TIME ZONE 'UTC')) AS selected_at,
       max(d.range_end) AS last_range_end
FROM unnest($1::text[], $2::date[]) AS t(symbol, effective_date)
CROSS JOIN unnest($3::text[]) AS f(timeframe)
JOIN bar_content_digest d ON d.symbol = t.symbol AND d.timeframe = f.timeframe
GROUP BY t.symbol, f.timeframe, t.effective_date
"""
_STALE_UNLISTED_SAMPLE_CAP = 50

_EMPTY_SESSIONS_SQL = """
SELECT symbol, (verified_from AT TIME ZONE 'UTC')::date AS span_start,
       (empty_through AT TIME ZONE 'UTC')::date AS span_end
FROM ohlcv_empty_history WHERE timeframe = '1d' AND provider = 'ibkr'
"""
_LATEST_1D_LOAD_SQL = """
SELECT symbol, max(loaded_at) AS loaded_at FROM ohlcv_load WHERE timeframe = '1d' GROUP BY symbol
"""
# The latest canonical 1d session of the universe up to the last completed session (todo 675, ledger
# 2026-11-25e): the session the capture has delivered. $1 is the day after the last completed session's date.
_DELIVERED_1D_SESSION_SQL = """
SELECT ("timestamp" AT TIME ZONE 'UTC')::date FROM market_data_ohlcv_tradeable
WHERE timeframe = '1d' AND "timestamp" < $1 ORDER BY "timestamp" DESC LIMIT 1
"""
_FIRST_1D_BAR_SQL = """
SELECT min("timestamp") AS first_bar FROM market_data_ohlcv
WHERE timeframe = '1d' AND vendor = ANY($1::text[]) AND kind = ANY($2::text[])
"""


class StaleUnlisted(NamedTuple):
    """A current member failing freshness_1d with no recorded listing end (todo 673)."""

    symbol: str
    sessions_behind: int
    last_bar: date | None


def stale_unlisted_members(
    failing: Mapping[str, tuple[int, date | None]],
    members: Collection[str],
    recorded: Collection[str],
) -> tuple[StaleUnlisted, ...]:
    """The names of `failing` (symbol to sessions behind and latest bar date, the failing
    freshness_1d verdicts) that are current members and have no `listing_end` row: a ticker that
    ended and nobody recorded. The action is a listing_end migration with the exchange notice, or
    confirming that the feed is late. Most stale first. Pure; never infers or writes a listing end.
    """
    member_set, recorded_set = set(members), set(recorded)
    rows = [
        StaleUnlisted(symbol, behind, last_bar)
        for symbol, (behind, last_bar) in failing.items()
        if symbol in member_set and symbol not in recorded_set
    ]
    return tuple(sorted(rows, key=lambda r: (-r.sessions_behind, r.symbol)))


def stale_unlisted_result(stale: Sequence[StaleUnlisted]) -> CheckResult:
    """The report line of the stale unlisted members: the count and up to 50 'SYMBOL|n sessions
    behind|last bar' samples (the rest as a count)."""
    samples = [
        f"{r.symbol}|{r.sessions_behind} sessions behind|last bar {r.last_bar}" for r in stale
    ]
    if len(samples) > _STALE_UNLISTED_SAMPLE_CAP:
        rest = len(samples) - _STALE_UNLISTED_SAMPLE_CAP
        samples = samples[:_STALE_UNLISTED_SAMPLE_CAP] + [f"... and {rest} more"]
    return CheckResult(len(stale), tuple(samples))


def merge_failing_by_check(*reports: Mapping[str, int]) -> dict[str, int]:
    """Failing name counts per check across the 1d and intraday reports (a check that runs in
    both, such as digest_fresh, sums)."""
    merged: dict[str, int] = {}
    for report in reports:
        for check, n in report.items():
            merged[check] = merged.get(check, 0) + n
    return merged


def zero_for_judged(passing_by_check: Mapping[str, int]) -> dict[str, int]:
    """A zero failing count for every check a report judged, so a check whose failures clear
    records 0 and its alert resolves instead of holding the last nonzero point."""
    return {check: 0 for check in passing_by_check}


def record_alert_gauges(
    *,
    failing_by_check: Mapping[str, int],
    previous_verdict_at: datetime | None,
    run_start: datetime,
    max_age_hours: float,
    refused_by_source: Mapping[str, int],
    unreviewed_basis_flags: int = 0,
) -> None:
    """Record the five alert gauges. The age is how long the previous report had stood when this
    run began (none on the first run); every load source records a point so a clear reads 0, and
    the unreviewed basis-change flag count records every run so a review clears the alert."""
    for check, n in failing_by_check.items():
        BAR_INTEGRITY_FAILING_NAMES.set(n, {"check": check})
    if previous_verdict_at is not None:
        BAR_INTEGRITY_REPORT_AGE_SECONDS.set((run_start - previous_verdict_at).total_seconds())
    BAR_INTEGRITY_REPORT_MAX_AGE_SECONDS.set(max_age_hours * 3600.0)
    for source in LOAD_SOURCES:
        OHLCV_LOAD_REFUSED_24H.set(refused_by_source.get(source, 0), {"source": source})
    OHLCV_RESTATEMENT_UNREVIEWED_BASIS.set(unreviewed_basis_flags)


class _Judged(NamedTuple):
    """A check's result and how many items it judged (zero means it saw nothing)."""

    result: CheckResult
    n_judged: int


def findings_by_symbol(samples: Iterable[str]) -> dict[str, int]:
    """Per-symbol finding counts from 'SYMBOL|detail' samples (the seam rule's output)."""
    counts: dict[str, int] = defaultdict(int)
    for sample in samples:
        counts[sample.split("|", 1)[0]] += 1
    return dict(counts)


def _policy_rows(rows: Iterable[Mapping[str, Any]]) -> list[PolicyRow]:
    return [
        PolicyRow(
            timeframe=r["timeframe"],
            symbol=r["symbol"],
            valid_from=r["valid_from"],
            valid_to=r["valid_to"],
            ingress_mode=r["ingress_mode"],
            primary_source=r["primary_source"],
            fallback_source=r["fallback_source"],
        )
        for r in rows
    ]


def _observations(rows: Iterable[Mapping[str, Any]]) -> list[Observation]:
    """The daily stage's raw 1d inputs as observations (phase 191 plan 08: D7 reads exactly
    what bar_derivation derives from, daily_rule.observation_from_raw)."""
    return [
        observation_from_raw(
            request_id=r["request_id"],
            vendor=r["vendor"],
            kind=r["kind"],
            bar_date=r["bar_date"],
            open=r["open"],
            high=r["high"],
            low=r["low"],
            close=r["close"],
            volume=r["volume"],
            served_at=r["served_at"],
            legacy=r["legacy"],
        )
        for r in rows
    ]


def _splits(rows: Iterable[Mapping[str, Any]]) -> list[SplitRecord]:
    return [split_record(r) for r in rows]


_PROGRESS_REPORTS = 20  # a long 1d report logs about this many progress lines (a log cadence)


def verdict_progress_every(total: int) -> int:
    """Names between two progress lines of the 1d report (todo 649a: the member refresh ran an hour
    and a half with no sign of life)."""
    return max(total // _PROGRESS_REPORTS, 1)


def verdict_progress(done: int, total: int, elapsed_s: float) -> dict[str, int]:
    """Names judged so far, the elapsed seconds, and the seconds left at the pace so far."""
    return {
        "done": done,
        "total": total,
        "elapsed_s": round(elapsed_s),
        "eta_s": round(elapsed_s * (total - done) / done) if done else 0,
    }


# One integrity_monitor row: (monitor_type, subject, check, metric, threshold, passed,
# training_window_end), the positional arguments of emit_integrity_facts_async.
_Fact = tuple[str, str | None, str, float | None, float | None, bool, Any]


class _FactCollector:
    """The verdict rows of one report, in the order judged, and the passing and failing name
    counts per judged check. An info row is written but never counted."""

    def __init__(self, training_window_end: datetime) -> None:
        self.facts: list[_Fact] = []
        self.failing: dict[str, int] = defaultdict(int)
        self.passing: dict[str, int] = defaultdict(int)
        self._twe = training_window_end

    def verdict(
        self, subject: str, check: str, metric: float | None, threshold: float | None, passed: bool
    ) -> None:
        self.info(subject, check, metric, threshold, passed)
        (self.passing if passed else self.failing)[check] += 1

    def info(
        self,
        subject: str,
        check: str,
        metric: float | None,
        threshold: float | None,
        passed: bool,
    ) -> None:
        self.facts.append(
            (_MONITOR_TYPE_VERDICT, subject, check, metric, threshold, passed, self._twe)
        )

    def coverage_cache(self, names: Sequence[str], drift: Mapping[str, int]) -> None:
        """The coverage_cache verdicts of all names from the ledger drift counts."""
        for symbol in names:
            n = drift.get(symbol, 0)
            self.verdict(f"{symbol}|{GRID_SOURCE_TF}", "coverage_cache", float(n), 0.0, not n)

    def counts(self) -> tuple[dict[str, int], dict[str, int]]:
        """(failing, passing) name counts per check."""
        return dict(self.failing), dict(self.passing)


class _GridOutcome(NamedTuple):
    completeness: _Judged
    shortfalls: list[CompletenessCell]
    masked: _Judged
    pooled_share: dict[str, float]
    masked_by_tf: dict[str, int]
    masked_derived_by_tf: dict[str, int]
    partial_by_tf: dict[str, int]


class _VerdictRun(NamedTuple):
    """The 1d report of one audit run: the rows to write and the numbers the log reports."""

    facts: list[_Fact]
    failing_by_check: dict[str, int]
    passing_by_check: dict[str, int]
    timings: dict[str, float]
    untraced_hidden: _Judged
    n_names: int
    # Held names failing freshness_1d, with the hold's cause (plan 185-51).
    held_stale: tuple[str, ...] = ()
    # Current members failing freshness_1d with no listing_end row (todo 673), and how many
    # current members were judged.
    stale_unlisted: tuple[StaleUnlisted, ...] = ()
    n_members: int = 0


@dataclass(frozen=True)
class _Params:
    venue_close_rel: float
    adjusted_step_rel: float
    jump_sigma: float
    seam_scale_sessions: int
    dividend_sessions: int
    lookback_sessions: int
    completeness_min_share: float
    completeness_years: int
    nightly_max_age_hours: int
    nightly_running_minutes: int
    venues: tuple[str, ...]
    venue_timeframes: tuple[str, ...]
    switches: dict[str, bool]
    # A request's answer is persisted by a load at most this many seconds later (migration
    # 479's infra.selection_gate.request_load_match_s); the adjusted pairing reads raw as of
    # the run's last answer plus this window.
    load_match_s: float = 5.0

    @classmethod
    def from_apr(cls, apr: Mapping[str, Any]) -> _Params:
        """Fallbacks are the migration 407 seeds (and 401/437 for the switches and lists)."""
        key = "threshold.bar_reconciliation."
        return cls(
            venue_close_rel=float(_cfg(apr, key + "venue_close_tolerance_rel", 0.0005)),
            adjusted_step_rel=float(_cfg(apr, key + "adjusted_ratio_step_rel", 0.02)),
            jump_sigma=float(_cfg(apr, key + "unexplained_jump_sigma", 8.0)),
            seam_scale_sessions=int(_cfg(apr, key + "seam_scale_sessions", 60)),
            dividend_sessions=int(_cfg(apr, key + "dividend_freshness_sessions", 3)),
            lookback_sessions=int(_cfg(apr, key + "lookback_sessions", 5)),
            completeness_min_share=float(_cfg(apr, key + "completeness_min_share", 0.996)),
            completeness_years=int(_cfg(apr, key + "completeness_years", 1)),
            nightly_max_age_hours=int(_cfg(apr, key + "nightly_max_age_hours", 26)),
            nightly_running_minutes=int(_cfg(apr, key + "nightly_running_minutes", 30)),
            venues=tuple(
                _cfg(
                    apr,
                    "infra.ibkr.venue_fallback.exchanges",
                    ["NYSE", "ARCA", "ISLAND", "AMEX", "BATS"],
                )
            ),
            venue_timeframes=tuple(_cfg(apr, "infra.ibkr.venue_fallback.timeframes", ["1d"])),
            switches={
                name: bool(_cfg(apr, f"infra.bar_derivation.{name}", False))
                for name in ("venue_bars_1d", "venue_bars_intraday", "intraday_recovery_unlocked")
            },
            load_match_s=float(_cfg(apr, "infra.selection_gate.request_load_match_s", 5.0)),
        )


@dataclass(frozen=True)
class _IntegrityParams:
    """Thresholds of the verdict report (migration 449 for 1d, 450 for intraday, 455 for
    freshness_1d; basis keys are 185-36's)."""

    session_coverage_min: float
    report_max_age_hours: int
    basis_window_sessions: int
    basis_tolerance_bp: float
    slot_coverage_min_intraday: float = 0.995
    intraday_full_sweep_days: int = 7
    # Worker processes judging the intraday names (migration 671); 1 is the serial loop.
    intraday_workers: int = 1
    # Migration 677 (todo 770 ruling 2): the slot_coverage end grace, partial-session share and the
    # date from which a last 1d bar is not end evidence.
    intraday_end_grace_sessions: int = SlotCoveragePolicy.end_grace_sessions
    partial_session_share: float = SlotCoveragePolicy.partial_session_share
    end_evidence_before: date = SlotCoveragePolicy.end_evidence_before
    freshness_max_lag_sessions_1d: int = 2
    # A request's answer is persisted by a load at most this many seconds later (migration 479's
    # infra.selection_gate.request_load_match_s): the refused-load guard of the answered-window
    # read (the same rule the fetcher's planner applies, todo 567).
    load_match_s: float = 5.0
    # Migration 567's threshold.split_continuity.rel_tol (todo 587, split_continuity).
    split_continuity_rel_tol: float = 0.3
    # Longest the coverage_cache check waits for the exclusive ledger lock (migration 646).
    coverage_cache_lock_timeout_s: int = 900

    @classmethod
    def from_apr(cls, apr: Mapping[str, Any]) -> _IntegrityParams:
        return cls(
            coverage_cache_lock_timeout_s=int(
                _cfg(apr, "infra.bar_integrity.coverage_cache_lock_timeout_s", 900)
            ),
            freshness_max_lag_sessions_1d=int(
                _cfg(apr, "threshold.bar_integrity.freshness_max_lag_sessions_1d", 2)
            ),
            slot_coverage_min_intraday=float(
                _cfg(apr, "threshold.bar_integrity.slot_coverage_min_intraday", 0.995)
            ),
            intraday_full_sweep_days=int(
                _cfg(apr, "infra.bar_integrity.intraday_full_sweep_days", 7)
            ),
            intraday_workers=int(_cfg(apr, "infra.bar_integrity.intraday_workers", 4)),
            intraday_end_grace_sessions=int(
                _cfg(apr, "threshold.bar_integrity.intraday_end_grace_sessions", 5)
            ),
            partial_session_share=float(
                _cfg(apr, "threshold.bar_integrity.partial_session_share", 0.25)
            ),
            end_evidence_before=date.fromisoformat(
                str(_cfg(apr, "threshold.bar_integrity.intraday_end_evidence_before", "2026-11-13"))
            ),
            session_coverage_min=float(
                _cfg(apr, "threshold.bar_integrity.session_coverage_min_1d", 0.999)
            ),
            report_max_age_hours=int(_cfg(apr, "threshold.bar_integrity.report_max_age_hours", 30)),
            basis_window_sessions=int(
                _cfg(apr, "threshold.bar_integrity.fallback_basis_window_sessions", 20)
            ),
            basis_tolerance_bp=float(
                _cfg(apr, "threshold.bar_integrity.fallback_basis_tolerance_bp", 10.0)
            ),
            load_match_s=float(_cfg(apr, "infra.selection_gate.request_load_match_s", 5.0)),
            split_continuity_rel_tol=float(_cfg(apr, "threshold.split_continuity.rel_tol", 0.3)),
        )


# ---------------------------------------------------------------------------
# The intraday verdicts (plan 185-40, data layer integrity design sections 5 and 6)
# ---------------------------------------------------------------------------

_INTRADAY_NAMES_SQL = """
SELECT i.symbol FROM instruments i
WHERE EXISTS (SELECT 1 FROM market_data_ohlcv m WHERE m.symbol = i.symbol AND m.timeframe = '5m')
ORDER BY i.symbol
"""
# Raw table (allow-listed): the stray vendor rows are exactly what the tradeable view would
# hide. A row of the grid's own (vendor, kind) is the derivation's, anything else is stray.
_STRAY_VENDOR_SQL = """
SELECT symbol, timeframe, count(*) AS n FROM market_data_ohlcv
WHERE timeframe = ANY($1::text[])
  AND (vendor, kind) IS DISTINCT FROM ($2::text, $3::text)
  AND symbol = ANY($4::text[])
GROUP BY 1, 2
"""
_PREVIOUS_DIGEST_VERDICT_SQL = """
SELECT DISTINCT ON (subject) subject, passed, evaluated_at FROM integrity_monitor
WHERE monitor_type = $1 AND metric_name = $2 AND subject LIKE '%|5m'
ORDER BY subject, evaluated_at DESC
"""
# The newest grid_recompute verdict per (symbol|timeframe) subject: a name without a passing one is
# judged over every month, so the check never passes on an empty digest scope (a first run, or a
# name that failed last time).
_PREVIOUS_RECOMPUTE_SQL = """
SELECT DISTINCT ON (subject) subject, passed FROM integrity_monitor
WHERE monitor_type = $1 AND metric_name = $2
ORDER BY subject, evaluated_at DESC
"""
_LATEST_SWEEP_SQL = """
SELECT max(evaluated_at) FROM integrity_monitor WHERE monitor_type = $1 AND metric_name = $2
"""
# Loads that changed something: the months a digest recompute has to look at.
_CHANGING_LOADS_SQL = """
SELECT symbol, loaded_at, first_bar, last_bar FROM ohlcv_load
WHERE timeframe = ANY($1::text[]) AND loaded_at > $2
  AND (n_new + n_changed + coalesce(n_removed, 0)) > 0
"""
_COVERAGE_ROWS_SQL = """
SELECT symbol, timeframe, provider, earliest_timestamp, latest_timestamp, row_count,
       last_fetch_status
FROM ohlcv_coverage WHERE symbol = ANY(%s)
"""
_WRITER_ROLE = "bar_derivation_writer"


def coverage_cache_drift(
    dsn: str,
    symbols: Sequence[str],
    *,
    lock_timeout_s: int,
    connect: Any = psycopg.connect,
    rebuild: Any = rebuild_from_stored_state,
) -> dict[str, int]:
    """Ledger series per symbol whose stored row differs from the rebuild.

    The rebuild runs inside a transaction that is always rolled back (the rebuilt rows are read
    before the rollback and nothing reaches the ledger), under the exclusive ledger lock taken
    before the first read, so no writer's delta slips between the two snapshots (todo 640) and no
    other lock is needed. The wait for that lock is bounded by `lock_timeout_s`: past it the check
    raises `LedgerLockTimeout` (loud, after the other verdicts are written) and never runs
    unlocked (todo 728). last_fetched_at and consecutive_failures are the fetcher's own and are
    not compared. A ledger row for a series with no bars and no requests is untouched by the
    rebuild and so cannot show here.
    """
    conn = connect(dsn)
    try:
        with conn.cursor() as cur:
            take_ledger_lock(  # before the read, so no delta slips between
                cur, exclusive=True, timeout_s=lock_timeout_s
            )
            cur.execute(_COVERAGE_ROWS_SQL, (list(symbols),))
            committed = {(r[0], r[1], r[2]): tuple(r[3:]) for r in cur.fetchall()}
            cur.execute(f"SET LOCAL ROLE {_WRITER_ROLE}")
            rebuild(cur, list(symbols))
            cur.execute(_COVERAGE_ROWS_SQL, (list(symbols),))
            rebuilt = {(r[0], r[1], r[2]): tuple(r[3:]) for r in cur.fetchall()}
    finally:
        conn.rollback()
        conn.close()
    drift: dict[str, int] = defaultdict(int)
    for key in committed.keys() | rebuilt.keys():
        if committed.get(key) != rebuilt.get(key):
            drift[key[0]] += 1
    return dict(drift)


class _IntradayRun(NamedTuple):
    """The intraday report of one audit run: the rows to write and the numbers the log reports."""

    facts: list[_Fact]
    failing_by_check: dict[str, int]
    passing_by_check: dict[str, int]
    timings: dict[str, float]
    n_names: int
    full_sweep: bool
    recompute_failing: list[str]  # "SYM|tf|findings=n" of every name failing grid_recompute
    names: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Window:
    """The audit's session calendar, fixed once per run from `now`."""

    sessions: dict[date, tuple[datetime, datetime]]
    completed: tuple[date, ...]  # completed session dates, ascending
    lookback: tuple[date, ...]
    year_start: datetime

    @property
    def last_session(self) -> date:
        return self.completed[-1]

    @property
    def judge_from(self) -> date:
        return self.lookback[0]

    def session_before(self, n: int) -> date:
        """The completed session `n` sessions before the first judged one (clamped)."""
        index = max(0, len(self.completed) - len(self.lookback) - n)
        return self.completed[index]

    @property
    def end(self) -> datetime:
        return self.sessions[self.last_session][1]

    @property
    def training_window_end(self) -> datetime:
        return day_start(self.last_session)

    @classmethod
    def build(cls, now: datetime, params: _Params) -> _Window:
        # One year earlier than the completeness window needs: early in January the last
        # completed session (and so the window) still belongs to the previous year.
        first_year = now.year - params.completeness_years
        # Enough calendar days for the seam scale window ahead of the judged sessions.
        span_days = 2 * (params.seam_scale_sessions + params.lookback_sessions) + 14
        start = min(date(first_year, 1, 1), now.date() - timedelta(days=span_days))
        sessions = nyse_sessions(start, now.date())
        completed = tuple(d for d, (_, close) in sorted(sessions.items()) if close <= now)
        if not completed:
            raise RuntimeError(f"no completed NYSE session between {start} and {now.date()}")
        return cls(
            sessions=sessions,
            completed=completed,
            lookback=completed[-params.lookback_sessions :],
            year_start=datetime(
                completed[-1].year - params.completeness_years + 1, 1, 1, tzinfo=UTC
            ),
        )


@dataclass(frozen=True)
class _Corpus1d:
    """The corpus-wide inputs of the 1d report, read once before the names are judged."""

    policy_rows: list[PolicyRow]
    sessions: list[date]
    era_start: date
    lineage_missing: dict[str, list[date]]  # visible bars with no request ids, per name
    hidden: dict[str, int]  # quarantined bars with no request ids, per name
    empty_spans: dict[str, list[tuple[date, date]]]
    latest_load: dict[str, datetime]
    listing_end: dict[str, date]  # the recorded last session, or the caller's earlier end
    recorded_ends: frozenset[str]  # the names with a listing_end row
    members: set[str]  # the current universe members
    seams: dict[str, int]  # unexplained seam findings per name
    delivered: date  # the session session_coverage is judged up to (todo 675)

    @classmethod
    async def load(
        cls,
        conn: Any,
        window: _Window,
        seam_samples: Iterable[str],
        last_sessions: Mapping[str, date] | None,
    ) -> _Corpus1d:
        policy_rows = _policy_rows(await conn.fetch(_SELECT_POLICY_1D_SQL))
        first_bar = await conn.fetchval(
            _FIRST_1D_BAR_SQL, list(CANONICAL_1D_VENDORS), list(CANONICAL_1D_KINDS)
        )
        era_start = get_market_calendar().first_session("NYSE")
        sessions = sorted(nyse_sessions(first_bar.date(), window.last_session)) if first_bar else []
        # session_coverage is judged up to the last session the capture has delivered, never past
        # the last completed one: between a close and the next capture the completed session has
        # no bar for any name, and the verdict would depend on the hour of the refresh (todo 675).
        delivered = await conn.fetchval(
            _DELIVERED_1D_SESSION_SQL, day_start(window.last_session) + timedelta(days=1)
        )
        delivered = (
            window.last_session if delivered is None else min(delivered, window.last_session)
        )
        missing: dict[str, list[date]] = defaultdict(list)
        hidden: dict[str, int] = defaultdict(int)
        for r in await conn.fetch(_LINEAGE_MISSING_SQL):
            if r["visible"]:
                missing[r["symbol"]].append(r["bar_date"])
            else:
                hidden[r["symbol"]] += 1
        spans: dict[str, list[tuple[date, date]]] = defaultdict(list)
        for r in await conn.fetch(_EMPTY_SESSIONS_SQL):
            spans[r["symbol"]].append((r["span_start"], r["span_end"]))
        latest_load = {r["symbol"]: r["loaded_at"] for r in await conn.fetch(_LATEST_1D_LOAD_SQL)}
        listing_end = {r["symbol"]: r["last_session"] for r in await conn.fetch(_LISTING_END_SQL)}
        recorded_ends = frozenset(listing_end)
        members = {r["symbol"] for r in await conn.fetch(_CURRENT_MEMBERS_SQL)}
        for symbol, last in (last_sessions or {}).items():  # the earlier end wins
            listing_end[symbol] = min(last, listing_end.get(symbol, last))
        return cls(
            policy_rows,
            sessions,
            era_start,
            missing,
            hidden,
            spans,
            latest_load,
            listing_end,
            recorded_ends,
            members,
            findings_by_symbol(seam_samples),
            delivered,
        )

    def untraced_hidden(self) -> _Judged:
        """untraced_quarantined_1d: the hidden bars with no request ids, per name."""
        n_hidden = sum(self.hidden.values())
        samples = tuple(f"{s}={n}" for s, n in sorted(self.hidden.items()))
        return _Judged(CheckResult(n_hidden, samples), n_hidden)


def _stale_1d(
    symbol: str, report: NameReport1d, inputs: NameInputs1d, holds: Sequence[Hold]
) -> tuple[tuple[int, date | None], list[str]] | None:
    """A name failing freshness_1d: (sessions behind, its last stored bar) and, when it is held,
    the held line with the hold's cause (plan 185-51). None when the name is fresh."""
    stale = next(
        (v for v in report.verdicts if v.check == CHECK_FRESHNESS_1D and not v.passed), None
    )
    if stale is None:
        return None
    last_bar = max((b.timestamp.date() for b in inputs.stored), default=None)
    held = (
        [
            f"{symbol}: freshness_1d {stale.metric_value:.0f} sessions behind; held: "
            + "; ".join(h.cause() for h in holds)
        ]
        if holds
        else []
    )
    return (int(stale.metric_value), last_bar), held


def _name_facts_1d(
    out: _FactCollector, subject: str, report: NameReport1d, holds: Sequence[Hold]
) -> None:
    """One name's 1d rows: its verdicts, then the refused head, unserved primary, proven start and
    held info rows."""
    for v in report.verdicts:
        out.verdict(subject, v.check, v.metric_value, v.threshold_value, v.passed)
    out.info(subject, INFO_REFUSED_HEAD, float(report.refused_head), None, True)
    out.info(subject, INFO_UNSERVED_PRIMARY, float(report.unserved_primary), None, True)
    # design D4 (todo 532): where the name's rebuild and panel begin. Written on every run: a
    # name with no start (its latest session unanswered) gets a failing row, so the reader never
    # keeps an earlier run's start for a name that no longer passes.
    proven = report.proven_start
    out.info(
        subject,
        INFO_PROVEN_START,
        float(proven.toordinal()) if proven else 0.0,
        None,
        proven is not None,
    )
    out.info(subject, INFO_HELD, float(len(holds)), 0.0, not holds)


async def _read_tier_months(conn: Any) -> dict[str, frozenset[tuple[int, int]]]:
    """Per name, the (year, month) pairs its 5m tier covers."""
    tiers: dict[str, frozenset[tuple[int, int]]] = defaultdict(frozenset)
    for r in await conn.fetch(_TIER_5M_MONTHS_SQL):
        tiers[r["symbol"]] |= {(r["year"], r["month"])}
    return dict(tiers)


@dataclass(frozen=True)
class _IntradayCorpus:
    """The corpus-wide inputs of the intraday report, read once before the names are judged."""

    names: list[str]
    # The newest 5m digest_fresh verdict (passed, evaluated_at) and grid_recompute pass per subject.
    previous: dict[str, tuple[bool, datetime]]
    recompute_passed: dict[str, bool]
    full_sweep: bool
    loads: dict[str, list[tuple[datetime, date | None, date | None]]]  # changing loads per name
    stray: dict[str, dict[str, int]]
    listing_end: dict[str, date]
    tier_months: dict[str, frozenset[tuple[int, int]]] = field(default_factory=dict)

    @classmethod
    async def load(cls, conn: Any, integ: _IntegrityParams, run_start: datetime) -> _IntradayCorpus:
        names = [r["symbol"] for r in await conn.fetch(_INTRADAY_NAMES_SQL)]
        previous = {
            r["subject"]: (r["passed"], r["evaluated_at"])
            for r in await conn.fetch(
                _PREVIOUS_DIGEST_VERDICT_SQL, _MONITOR_TYPE_VERDICT, "digest_fresh"
            )
        }
        recompute_passed = {
            r["subject"]: r["passed"]
            for r in await conn.fetch(
                _PREVIOUS_RECOMPUTE_SQL, _MONITOR_TYPE_VERDICT, CHECK_GRID_RECOMPUTE
            )
        }
        last_sweep = await conn.fetchval(
            _LATEST_SWEEP_SQL, _MONITOR_TYPE_VERDICT, INFO_DIGEST_FULL_SWEEP
        )
        full_sweep = last_sweep is None or run_start - last_sweep >= timedelta(
            days=integ.intraday_full_sweep_days
        )
        loads: dict[str, list[tuple[datetime, date | None, date | None]]] = defaultdict(list)
        if not full_sweep and previous:
            since = min(at for _, at in previous.values())
            for r in await conn.fetch(_CHANGING_LOADS_SQL, list(INTRADAY_DIGEST_TFS), since):
                loads[r["symbol"]].append((r["loaded_at"], r["first_bar"], r["last_bar"]))
        stray: dict[str, dict[str, int]] = defaultdict(dict)
        for r in await conn.fetch(
            _STRAY_VENDOR_SQL, sorted(GRID_TIMEFRAMES), DERIVED_PAIR[0], DERIVED_PAIR[1], names
        ):
            stray[r["symbol"]][r["timeframe"]] = r["n"]
        listing_end = {r["symbol"]: r["last_session"] for r in await conn.fetch(_LISTING_END_SQL)}
        tiers = await _read_tier_months(conn)
        return cls(
            names,
            previous,
            recompute_passed,
            full_sweep,
            loads,
            stray,
            listing_end,
            tiers,
        )

    def scope(self, symbol: str) -> frozenset[datetime] | None:
        """The months a name's digests are recomputed over (None: every month)."""
        before, at = self.previous.get(f"{symbol}|{GRID_SOURCE_TF}", (None, None))
        return digest_scope(
            # grid_recompute needs a passing record of its own before it may skip months
            full_sweep=self.full_sweep
            or not all(
                self.recompute_passed.get(f"{symbol}|{tf}") is True for tf in GRID_TIMEFRAMES
            ),
            previous_at=at,
            previous_passed=before,
            loads=self.loads.get(symbol, ()),
        )


# ---------------------------------------------------------------------------
# The intraday name loop, serial or in worker processes (verdicts identical either way)
# ---------------------------------------------------------------------------

_INTRADAY_PROGRESS_EVERY = 250  # names between two intraday progress lines (a log cadence)
_INTRADAY_CHUNK_NAMES = 25  # names per worker task (work granularity; results merge in order)
# Workers start from a clean forkserver, never a fork of this process's event loop and pool.
_WORKER_START_METHOD = "forkserver"


class _NameTask(NamedTuple):
    """One name's corpus-derived inputs, read in main before the name is judged."""

    symbol: str
    scope: frozenset[datetime] | None
    stray: dict[str, int]
    listing_end: date | None
    # The (year, month) pairs of the name's 5m tier; slot_coverage judges only these.
    tier_months: frozenset[tuple[int, int]] | None


class _ChunkParams(NamedTuple):
    """The run-wide values every name is judged with (all picklable)."""

    last_session: date
    end: datetime
    min_slot_coverage: float
    split_continuity_rel_tol: float
    load_match_s: float
    horizon: datetime
    # Judge slot_coverage alone (the --slot-coverage-only audit): no grid, digest or split reads.
    slot_coverage_only: bool = False
    slot_policy: SlotCoveragePolicy = SlotCoveragePolicy()


class _ChunkResult(NamedTuple):
    """A chunk's verdicts per name, in the chunk's order, and the seconds its names took."""

    verdicts: list[list[IntradayVerdict]]
    timings: dict[str, float]


def _slot_policy(integ: _IntegrityParams) -> SlotCoveragePolicy:
    return SlotCoveragePolicy(
        integ.intraday_end_grace_sessions,
        integ.partial_session_share,
        integ.end_evidence_before,
    )


@lru_cache(maxsize=1)
def _calendar(last_session: date) -> SessionCalendar:
    """One calendar per process (a worker reuses it across its chunks; `between` answers the
    same for any extension history)."""
    return SessionCalendar(last_session)


async def _judge_name(
    conn: Any,
    task: _NameTask,
    params: _ChunkParams,
    calendar: SessionCalendar,
    timings: dict[str, float],
) -> list[IntradayVerdict]:
    """Read and judge one name: the one body both the serial loop and a worker run."""
    started = perf_counter()
    if params.slot_coverage_only:
        slot_inputs = await load_slot_coverage_inputs(
            conn,
            task.symbol,
            listing_end=task.listing_end,
            tier_months=task.tier_months,
            match_s=params.load_match_s,
        )
        timings["load"] = timings.get("load", 0.0) + (perf_counter() - started)
        return slot_coverage_verdicts(
            slot_inputs, calendar, params.end, params.min_slot_coverage, params.slot_policy
        )
    inputs = await load_intraday_inputs(
        conn,
        task.symbol,
        scope=task.scope,
        stray=task.stray,
        listing_end=task.listing_end,
        tier_months=task.tier_months,
        match_s=params.load_match_s,
        horizon=params.horizon,
    )
    timings["load"] = timings.get("load", 0.0) + (perf_counter() - started)
    return judge_name_intraday(
        inputs,
        calendar,
        params.end,
        params.min_slot_coverage,
        params.split_continuity_rel_tol,
        timings=timings,
        policy=params.slot_policy,
    )


async def _connect_read_only(dsn: str) -> asyncpg.Connection:
    """A worker's connection: JSONB codecs and every transaction read-only, so a worker cannot
    write even by mistake."""
    conn = await asyncpg.connect(dsn, server_settings={"default_transaction_read_only": "on"})
    await _setup_codecs(conn)
    return conn


async def _judge_chunk_async(
    dsn: str, tasks: Sequence[_NameTask], params: _ChunkParams
) -> _ChunkResult:
    conn = await _connect_read_only(dsn)
    try:
        calendar = _calendar(params.last_session)
        timings: dict[str, float] = {}
        verdicts = [await _judge_name(conn, t, params, calendar, timings) for t in tasks]
    finally:
        await conn.close()
    return _ChunkResult(verdicts, timings)


def _judge_chunk(dsn: str, tasks: Sequence[_NameTask], params: _ChunkParams) -> _ChunkResult:
    """Worker entry point: compute and read only, on its own connection; any error propagates
    to main and fails the run."""
    return asyncio.run(_judge_chunk_async(dsn, tasks, params))


async def _ordered_chunk_results(
    fn: Callable[..., Any],
    chunk_args: Sequence[tuple[Any, ...]],
    workers: int,
) -> AsyncIterator[Any]:
    """`fn(*args)` for every chunk in `workers` processes, yielded in the chunks' order. The
    first failed chunk raises here and cancels the rest, so no partial result is ever used."""
    pool = make_worker_pool(
        min(workers, len(chunk_args)),
        1,
        mp_context=multiprocessing.get_context(_WORKER_START_METHOD),
    )
    try:
        futures = [asyncio.wrap_future(pool.submit(fn, *args)) for args in chunk_args]
        for future in futures:
            yield await future
    finally:
        pool.shutdown(wait=True, cancel_futures=True)


async def _judge_names_parallel(
    dsn: str,
    tasks: Sequence[_NameTask],
    params: _ChunkParams,
    workers: int,
) -> AsyncIterator[tuple[_NameTask, list[IntradayVerdict], dict[str, float] | None]]:
    """Every name's verdicts in `tasks` order from `workers` processes. A chunk's timings ride
    with its first name (None for the rest)."""
    chunks = [
        tuple(tasks[i : i + _INTRADAY_CHUNK_NAMES])
        for i in range(0, len(tasks), _INTRADAY_CHUNK_NAMES)
    ]
    if not chunks:
        return
    results = _ordered_chunk_results(
        _judge_chunk, [(dsn, chunk, params) for chunk in chunks], workers
    )
    async for chunk, result in _zip_async(chunks, results):
        for i, (task, verdicts) in enumerate(zip(chunk, result.verdicts, strict=True)):
            yield task, verdicts, result.timings if i == 0 else None


async def _verdicts_in_order(
    conn: Any,
    tasks: Sequence[_NameTask],
    params: _ChunkParams,
    workers: int,
    dsn: str | None,
    timings: dict[str, float],
) -> AsyncIterator[tuple[str, list[IntradayVerdict]]]:
    """Every name's verdicts in `tasks` order: serially on `conn`, or in `workers` processes on
    their own connections (`dsn`). Worker seconds are summed into `timings`."""
    if workers <= 1:
        calendar = _calendar(params.last_session)
        for task in tasks:
            yield task.symbol, await _judge_name(conn, task, params, calendar, timings)
        return
    if dsn is None:
        raise ValueError("intraday workers need the database dsn")
    async for task, verdicts, chunk_timings in _judge_names_parallel(dsn, tasks, params, workers):
        for check, seconds in (chunk_timings or {}).items():
            timings[check] = timings.get(check, 0.0) + seconds
        yield task.symbol, verdicts


async def _zip_async(left: Sequence[Any], right: AsyncIterator[Any]) -> AsyncIterator[Any]:
    i = 0
    async for item in right:
        yield left[i], item
        i += 1


class BarReconciliationAudit(BaseBatch):
    """D7 nightly reconciliation audit, chained after every nightly backfill run."""

    job_name = _JOB
    compute_version = "1.0.0"
    _slot_coverage_only = False

    def __init__(self, db_dsn: str, *, slot_coverage_only: bool = False) -> None:
        super().__init__(db_dsn)
        # Judge and write the intraday slot_coverage verdicts only (--slot-coverage-only), through
        # the same writer; the full audit's other reports, checks and alert gauges are skipped.
        self._slot_coverage_only = slot_coverage_only

    async def _execute_slot_coverage_only(self, pool: asyncpg.Pool) -> None:
        now = datetime.now(UTC)
        async with pool.acquire() as conn:
            apr = await load_apr_dict_async(conn, _APR_PATTERNS)
            integ = _IntegrityParams.from_apr(apr)
            window = _Window.build(now, _Params.from_apr(apr))
            run = await self._verdict_report_slot_coverage(
                conn, integ, window, workers=integ.intraday_workers, dsn=self._db_dsn
            )
        async with pool.acquire() as conn:
            await self._write_verdicts(conn, run, now)
        self._log_intraday(run)

    async def execute(self, pool: asyncpg.Pool) -> None:
        if self._slot_coverage_only:
            await self._execute_slot_coverage_only(pool)
            return
        now = datetime.now(UTC)
        async with pool.acquire() as conn:
            apr = await load_apr_dict_async(conn, _APR_PATTERNS)
            params = _Params.from_apr(apr)
            window = _Window.build(now, params)
            compute = await self._universe(conn, dimension_where_clause("compute", "i"))
            compute_1d = await self._universe(conn, dimension_where_clause("compute_1d", "i"))
            # The canonical 1d universe the daily stage derives (bar_derivation): judged as derived.
            active = await self._universe(conn, dimension_where_clause(CANONICAL_1D_DIMENSION, "i"))
            previous_verdict_at = await conn.fetchval(_NEWEST_VERDICT_SQL, _MONITOR_TYPE_VERDICT)

            checks: dict[str, _Judged] = {
                "route_disagreement": await self._route_disagreement(conn, params, window),
                "adjusted_vs_trades": await self._adjusted_vs_trades(conn, params, window),
                "unexplained_seams": await self._seams(conn, params, window, compute_1d),
                "late_heads": await self._late_heads(conn, params),
                "listing_venue_coverage": await self._listing_venue_coverage(conn, params),
                "unconfirmed_empty": await self._unconfirmed_empty(conn, params),
                "partial_daily": await self._partial_daily(conn, window, active),
                "dividend_freshness": await self._dividend_freshness(conn, params, window),
                "nightly_skipped": await self._nightly_skipped(conn, params, now),
                "stray_sources": await self._stray_sources(conn, window),
                "switches": self._switches(params),
                "isolated_wick": await self._isolated_wick(conn),
                "spread_leg_pairs": await self._spread_leg_pairs(conn),
            }
            checks.update(await self._split_basis_checks(conn))
            grid = await self._grid_checks(conn, params, window, compute)
            checks["completeness"] = grid.completeness
            checks["masked_slots"] = grid.masked
            holds = await read_held(conn, "1d")
            checks["held_names"] = _Judged(check_held_names(holds), len(active))
            integ = _IntegrityParams.from_apr(apr)
            verdicts = await self._verdict_report_1d(
                conn,
                integ,
                window,
                active,  # every active name: a promotion candidate is judged, never absent (todo 502)
                checks["unexplained_seams"].result.samples,
                now,
                holds=holds,
            )
            checks["untraced_quarantined_1d"] = verdicts.untraced_hidden
            checks[STALE_UNLISTED_CHECK] = _Judged(
                stale_unlisted_result(verdicts.stale_unlisted), verdicts.n_members
            )

        await self._report(pool, window, params, checks, grid)
        async with pool.acquire() as conn:
            await self._write_verdicts(conn, verdicts, now)
        self._log_verdicts(verdicts)
        intraday = await self._intraday_report(
            pool, integ, window, now, already=len(verdicts.facts)
        )
        async with pool.acquire() as conn:
            refused = await conn.fetch(_REFUSED_LOADS_24H_SQL, now - timedelta(hours=24))
            unreviewed = await conn.fetchval(_UNREVIEWED_BASIS_SQL, sorted(BASIS_SIGNATURES))
        record_alert_gauges(
            failing_by_check=merge_failing_by_check(
                zero_for_judged(verdicts.passing_by_check),
                verdicts.failing_by_check,
                zero_for_judged(intraday.passing_by_check),
                intraday.failing_by_check,
                {
                    STALE_UNLISTED_CHECK: len(verdicts.stale_unlisted)
                },  # 0 records, so the alert resolves
            ),
            previous_verdict_at=previous_verdict_at,
            run_start=now,
            max_age_hours=integ.report_max_age_hours,
            refused_by_source={r["source"]: r["n"] for r in refused},
            unreviewed_basis_flags=int(unreviewed or 0),
        )

    # -- loaders -------------------------------------------------------------

    @staticmethod
    async def _split_basis_checks(conn: Any) -> dict[str, _Judged]:
        """Disclosed verdicts (todo 770 design sections 4 and D), never gates: market split rows
        recorded after the last selection of a series they cover, and rows whose effective_date
        is not the session before ex_date. Reads corporate_action and the large digest table's
        (symbol, timeframe) primary-key prefix for the split names only; ex_date exists from
        migration 687, so before it the second check judges nothing."""
        has_ex = bool(await conn.fetchval(_EX_DATE_COLUMN_SQL))
        rows = await conn.fetch(_MARKET_SPLITS_EX_SQL if has_ex else _MARKET_SPLITS_SQL)
        splits = [
            SplitRow(
                r["symbol"], r["effective_date"], r["recorded_at"], r["ex_date"] if has_ex else None
            )
            for r in rows
        ]
        keys = sorted({(s.symbol, s.effective_date) for s in splits})
        series = [
            SeriesSelection(
                r["symbol"],
                r["timeframe"],
                r["effective_date"],
                r["selected_at"],
                r["last_range_end"],
            )
            for r in await conn.fetch(
                _SERIES_SELECTION_SQL,
                [k[0] for k in keys],
                [k[1] for k in keys],
                list(_SPLIT_BASIS_TIMEFRAMES),
            )
        ]
        return {
            "split_recorded_after_selection": _Judged(
                check_split_recorded_after_selection(splits, series), len(series)
            ),
            "split_effective_date_basis": _Judged(
                check_split_effective_date_basis(splits),
                sum(1 for s in splits if s.ex_date is not None),
            ),
        }

    @staticmethod
    async def _universe(conn: Any, clause: str) -> list[str]:
        rows = await conn.fetch(_UNIVERSE_SQL.format(clause=clause))
        return [r["symbol"] for r in rows]

    @staticmethod
    async def _route_disagreement(conn: Any, params: _Params, window: _Window) -> _Judged:
        venue_rows = await conn.fetch(_VENUE_OBS_SQL, window.judge_from, list(params.venues))
        symbols = sorted({r["symbol"] for r in venue_rows})
        if not symbols:
            return _Judged(CheckResult(0, ()), 0)
        smart_rows = await conn.fetch(_SMART_OBS_SQL, symbols, window.judge_from, KIND_TRADES)
        listing = {
            r["symbol"]: r["primary_exchange"] for r in await conn.fetch(_LISTING_SQL, symbols)
        }
        venue = [(r["symbol"], r["bar_date"], r["route"], r["close"]) for r in venue_rows]
        smart = [(r["symbol"], r["bar_date"], COVERAGE_ROUTE, r["close"]) for r in smart_rows]
        smart_keys = {(s, d) for s, d, _, _ in smart}
        n_judged = sum(
            1
            for s, d, route, _ in venue
            if (s, d) in smart_keys and VENUE_ROUTE_ALIASES.get(route, route) == listing.get(s)
        )
        result = check_route_disagreement(venue + smart, params.venue_close_rel, listing=listing)
        logger.info(
            "bar_reconciliation.route_disagreement_non_listing",
            n_disagreeing=check_route_disagreement(venue + smart, params.venue_close_rel).n_findings
            - result.n_findings,
        )
        return _Judged(result, n_judged)

    @staticmethod
    async def _adjusted_vs_trades(conn: Any, params: _Params, window: _Window) -> _Judged:
        pair_from = window.session_before(1)
        kinds = [KIND_TRADES, KIND_ADJUSTED]
        current: dict[str, dict[tuple[str, date], tuple[float, datetime | None]]] = defaultdict(
            dict
        )
        for r in await conn.fetch(_PAIR_CURRENT_SQL, pair_from, VENDOR_IBKR, kinds):
            current[r["symbol"]][(r["kind"], r["bar_date"])] = (r["close"], r["served_at"])
        displaced: dict[str, dict[tuple[str, date], list[tuple[float, datetime]]]] = defaultdict(
            lambda: defaultdict(list)
        )
        for r in await conn.fetch(_PAIR_DISPLACED_SQL, pair_from, VENDOR_IBKR, kinds):
            displaced[r["symbol"]][(r["kind"], r["bar_date"])].append(
                (r["old_close"], r["loaded_at"])
            )
        pairs: dict[str, list[tuple[date, float, float]]] = {}
        for r in await conn.fetch(_ADJUSTED_RUNS_SQL):
            run = AdjustedRun(
                r["run_end"] + timedelta(seconds=params.load_match_s),
                r["adjusted_from"],
                r["adjusted_to"],
                r["adjusted_answered"],
            )
            series = adjusted_pairs(
                run, current.get(r["symbol"], {}), displaced.get(r["symbol"], {}), pair_from
            )
            if series:
                pairs[r["symbol"]] = series
        if not pairs:
            return _Judged(CheckResult(0, ()), 0)
        explained = {
            (r["symbol"], r["day"])
            for r in await conn.fetch(_EXPLAINED_DATES_SQL, sorted(pairs), pair_from)
        }
        n_judged = sum(max(0, len(p) - 1) for p in pairs.values())
        return _Judged(
            check_adjusted_vs_trades(pairs, explained, params.adjusted_step_rel), n_judged
        )

    @staticmethod
    async def _partial_daily(conn: Any, window: _Window, active: list[str]) -> _Judged:
        lookback = set(window.lookback)
        latest = [
            (r["symbol"], r["bar_date"], r["fetched_at"])
            for r in await conn.fetch(_SMART_OBS_SQL, active, window.judge_from, KIND_TRADES)
            if r["bar_date"] in lookback
        ]
        return _Judged(check_partial_daily(latest, window.sessions), len(latest))

    @staticmethod
    async def _seams(conn: Any, params: _Params, window: _Window, compute_1d: list[str]) -> _Judged:
        seam_from = window.session_before(params.seam_scale_sessions)
        closes: dict[str, list[tuple[date, float]]] = defaultdict(list)
        for r in await conn.fetch(_DAILY_CLOSES_SQL, compute_1d, day_start(seam_from)):
            closes[r["symbol"]].append((r["timestamp"].date(), r["close"]))
        actions = {
            (r["symbol"], r["day"])
            for r in await conn.fetch(_EXPLAINED_DATES_SQL, compute_1d, seam_from)
        }
        flags = {
            (r["symbol"], r["timestamp"].date())
            for r in await conn.fetch(_QUARANTINE_1D_SQL, day_start(seam_from))
        }
        n_judged = sum(1 for series in closes.values() for d, _ in series if d >= window.judge_from)
        result = check_unexplained_seams(
            closes, actions, flags, params.jump_sigma, judge_from=window.judge_from
        )
        return _Judged(result, n_judged)

    @staticmethod
    async def _late_heads(conn: Any, params: _Params) -> _Judged:
        inventory: dict[str, date] = {}
        lineage: dict[str, date] = {}
        for r in await conn.fetch(_VENUE_FIRST_SQL, list(params.venues)):
            symbol = r["symbol"]
            inventory[symbol] = min(d for d in (r["first_bar"], r["smart_head"]) if d is not None)
            head = await conn.fetchval(_CANONICAL_HEAD_SQL, symbol)
            if head is not None:
                lineage[symbol] = head.date()
        return _Judged(check_late_heads(inventory, lineage), len(inventory))

    @staticmethod
    async def _listing_venue_coverage(conn: Any, params: _Params) -> _Judged:
        rows = await conn.fetch(
            _LISTING_COVERAGE_SQL.format(clause=dimension_where_clause("compute_1d", "i")),
            list(params.venues),
        )
        stored = {r["symbol"]: (r["n_rows"], r["n_closed"]) for r in rows}
        return _Judged(check_listing_venue_coverage(stored, stored), len(stored))

    @staticmethod
    async def _unconfirmed_empty(conn: Any, params: _Params) -> _Judged:
        """Rows of the timeframes venue fallback covers are judged; the others cannot be
        confirmed by every route until verify-only reaches them (D-20) and are logged."""
        rows = await conn.fetch(_EMPTY_HISTORY_SQL)
        judged = [r for r in rows if r["timeframe"] in params.venue_timeframes]
        if len(judged) < len(rows):
            logger.info(
                "bar_reconciliation.unconfirmable_empty_history",
                n_rows=len(rows) - len(judged),
                timeframes=sorted({r["timeframe"] for r in rows} - set(params.venue_timeframes)),
            )
        result_rows: list[tuple[str, datetime, datetime]] = []
        confirmed: dict[str, list[tuple[datetime, datetime]]] = {}
        for r in judged:
            symbol, tf = r["symbol"], r["timeframe"]
            slack = timedelta(days=1) + timedelta(minutes=_TF_MINUTES[tf])
            answers = await conn.fetch(_EMPTY_ANSWERS_SQL, symbol, tf)
            spans = confirmed_spans_from_requests(
                [tuple(a) for a in answers], params.venues, slack=slack
            )
            confirmed[f"{symbol}|{tf}"] = [
                span
                for span in spans
                if not await conn.fetchval(_HAS_REAL_BAR_SQL, symbol, tf, span[0], span[1])
            ]
            result_rows.append((f"{symbol}|{tf}", r["verified_from"], r["empty_through"]))
        # Slack for the cover test is the 1d one: venue fallback is 1d-only (migration 437).
        slack_1d = timedelta(days=1) + timedelta(minutes=_TF_MINUTES["1d"])
        result = check_unconfirmed_empty(result_rows, confirmed, slack=slack_1d)
        return _Judged(result, len(result_rows))

    @staticmethod
    async def _dividend_freshness(conn: Any, params: _Params, window: _Window) -> _Judged:
        rows = await conn.fetch(
            _DIVIDEND_COVERAGE_SQL.format(clause=dimension_where_clause("compute_1d", "i")),
            AssetClass.EQUITY.value,
        )
        coverage = {r["symbol"]: r["covered_to"] for r in rows}
        result = check_dividend_freshness(
            coverage,
            window.last_session,
            params.dividend_sessions,
            session_dates=window.completed,
        )
        return _Judged(result, len(coverage))

    @staticmethod
    async def _nightly_skipped(conn: Any, params: _Params, now: datetime) -> _Judged:
        since = now - timedelta(hours=params.nightly_max_age_hours * 3)
        row = await conn.fetchrow(_NIGHTLY_RUN_SQL, NIGHTLY_SOURCE, NIGHTLY_CALLER, since)
        status = nightly_run_status(row, now=now, running_minutes=params.nightly_running_minutes)
        if status == "running":
            return _Judged(CheckResult(0, ()), 0)  # still answering: unjudged, not a finding
        result = check_nightly_skipped(status, now=now, max_age_hours=params.nightly_max_age_hours)
        return _Judged(result, 1)

    @staticmethod
    async def _stray_sources(conn: Any, window: _Window) -> _Judged:
        rows = await conn.fetch(
            _SOURCE_COUNTS_SQL, sorted(ALLOWED_PAIRS), day_start(window.judge_from)
        )
        counts: dict[tuple[str, tuple[str, str]], int] = defaultdict(int)
        # One row per (timeframe, vendor, kind, symbol) from the GROUP BY: a list holds each
        # once.
        names_by_key: dict[tuple[str, tuple[str, str]], list[str]] = defaultdict(list)
        for r in rows:
            key = (r["timeframe"], (r["vendor"], r["kind"]))
            counts[key] += r["n"]
            names_by_key[key].append(r["symbol"])
        result = check_stray_sources(counts)
        stray = {
            f"{tf}:{vendor}/{kind}": sorted(names)
            for (tf, (vendor, kind)), names in names_by_key.items()
            if (vendor, kind) not in ALLOWED_PAIRS[tf]
        }
        if stray:
            logger.error("bar_reconciliation.stray_source_symbols", symbols_by_source=stray)
        return _Judged(result, sum(counts.values()))

    @staticmethod
    def _switches(params: _Params) -> _Judged:
        """The study verdict file; absent, nothing passed (D-17: venue bars stay unused)."""
        try:
            results = json.loads(_VERDICT_FILE.read_text())["results"]
            verdict = {tf: bool(results[tf]["passed"]) for tf in results}
        except FileNotFoundError:
            verdict = {}
        return _Judged(check_switches(params.switches, verdict), len(SWITCH_VERDICT_TF))

    @staticmethod
    async def _spread_leg_pairs(conn: Any) -> _Judged:
        rows = [(r["symbol"], r["evidence"]) for r in await conn.fetch(_SPREAD_LEG_SQL)]
        symbols = frozenset(r["symbol"] for r in await conn.fetch(_INSTRUMENT_SYMBOLS_SQL))
        problems = spread_leg_problems(rows, symbols)
        return _Judged(CheckResult(len(problems), tuple(problems)), len(rows))

    @staticmethod
    async def _isolated_wick(conn: Any) -> _Judged:
        """Every served bar past the rule's ratio floor, with its adjacent traded bars, judged
        by the scrub rule itself (one source of the rule; the SQL ratio is only a prefilter)."""
        # The wick thresholds only: the busted windows file is no input to this check.
        apr = await load_apr_dict_async(conn, ["threshold.bar_scrub.%"])
        params = ScrubParams.from_apr(apr, "1d", busted_trade_windows=())
        served: list[tuple[str, str]] = []
        n_judged = 0
        for tf in _ISOLATED_WICK_TFS:
            rows = await conn.fetch(_WICK_CANDIDATES_SQL, tf, params.isolated_wick_min_ratio)
            n_judged += len(rows)
            for r in rows:
                bars, middle = wick_window(r, tf)
                if any(f.index == middle for f in isolated_wick(bars, params)):
                    served.append((r["symbol"], tf))
        return _Judged(check_isolated_wick(served), n_judged)

    async def _grid_checks(
        self, conn: Any, params: _Params, window: _Window, compute: list[str]
    ) -> _GridOutcome:
        """Completeness (5m, 15m, 1h) and masked 15m/1h slots over the completeness years,
        one symbol at a time from the same reads."""
        start, end = window.year_start, window.end
        grid_tfs = list(GRID_TIMEFRAMES)
        cells: list[CompletenessCell] = []
        masked_by_tf: dict[str, int] = defaultdict(int)
        # Every grid timeframe gets a fact, zero included (a clean run is a recorded pass).
        masked_derived: dict[str, int] = dict.fromkeys(grid_tfs, 0)
        partial_by_tf: dict[str, int] = defaultdict(int)
        masked_samples: list[str] = []
        no_history: list[str] = []
        for symbol in compute:
            stored_rows = {
                tf: await conn.fetch(_GRID_ROWS_SQL, symbol, tf, start, end) for tf in _GRID_MINUTES
            }
            answered = await answered_windows_5m(conn, symbol, params.load_match_s)
            for tf, minutes in _GRID_MINUTES.items():
                real = [r["timestamp"] for r in stored_rows[tf]]
                has_before = await conn.fetchval(_HAS_REAL_BEFORE_SQL, symbol, tf, start)
                if not real and not has_before:
                    no_history.append(f"{symbol}|{tf}")
                    continue
                first = start if has_before else min(real)
                slots = session_slots(window.sessions, minutes, first, end)
                cells += completeness_cells(
                    symbol, tf, slots, real, answered, timedelta(minutes=minutes), window.sessions
                )

            fine = [
                (r["timestamp"], r["volume"])
                for r in stored_rows[GRID_SOURCE_TF]
                if r["volume"] > 0
            ]
            if not fine:
                continue
            partial = {
                (r["timeframe"], r["timestamp"])
                for r in await conn.fetch(
                    _PARTIAL_FLAGS_SQL, symbol, grid_tfs, _PARTIAL_RULE, start, end
                )
            }
            for tf in grid_tfs:
                coarse = {
                    r["timestamp"]: ("partial" if (tf, r["timestamp"]) in partial else "real")
                    for r in stored_rows[tf]
                }
                by_slot = bucket_fine_volume(fine, window.sessions, GRID_TIMEFRAMES[tf])
                masked = check_masked_slots(coarse, by_slot)
                partial_by_tf[tf] += sum(
                    1 for slot, v in by_slot.items() if v > 0 and coarse.get(slot) == "partial"
                )
                if masked.n_findings:
                    derived = any((r["vendor"], r["kind"]) == DERIVED_PAIR for r in stored_rows[tf])
                    masked_by_tf[tf] += masked.n_findings
                    if derived:
                        masked_derived[tf] += masked.n_findings
                    masked_samples.append(
                        f"{symbol}|{tf}|masked={masked.n_findings}|derived={str(derived).lower()}"
                    )

        completeness, pooled = check_completeness(cells, params.completeness_min_share)
        if no_history:
            logger.info("bar_reconciliation.completeness_no_history", cells=no_history)
        n_masked = sum(masked_by_tf.values())
        return _GridOutcome(
            completeness=_Judged(completeness, len(cells)),
            shortfalls=[
                c for c in cells if c.n_expected and c.share < params.completeness_min_share
            ],
            masked=_Judged(CheckResult(n_masked, tuple(masked_samples)), len(compute)),
            pooled_share=pooled,
            masked_by_tf=dict(masked_by_tf),
            masked_derived_by_tf=dict(masked_derived),
            partial_by_tf=dict(partial_by_tf),
        )

    # -- the 1d verdict report ----------------------------------------------------

    @staticmethod
    async def _verdict_report_1d(
        conn: Any,
        integ: _IntegrityParams,
        window: _Window,
        names: list[str],
        seam_samples: Iterable[str],
        run_start: datetime,
        *,
        holds: Mapping[str, Sequence[Hold]] | None = None,
        last_sessions: Mapping[str, date] | None = None,
    ) -> _VerdictRun:
        """Judge every name given on the nine 1d checks (design section 6; freshness_1d against
        the last completed session, fixed once per run in `window`). The caller passes the
        backfill dimension (every active name, todo 502): a promotion candidate without a
        verdict is held as missing by the gate, so the judged universe is the candidates, not
        the promoted set. A name with no 1d history judges failing (session_coverage 0), never
        absent.

        `last_sessions` (symbol to date) ends a name's judgement earlier than its listing end, for
        a member whose membership span the compute reads only up to there.

        Whole-corpus reads happen once (policy, lineage, answered-empty spans, latest loads);
        each name's observations, splits, stored rows, flags and digests are read, judged and
        dropped in turn, never as a corpus frame. A finding never raises.
        """
        corpus = await _Corpus1d.load(conn, window, seam_samples, last_sessions)
        out = _FactCollector(window.training_window_end)
        timings: dict[str, float] = {}
        held_stale: list[str] = []
        stale_failing: dict[str, tuple[int, date | None]] = {}
        holds = holds or {}
        started = monotonic()
        for done, symbol in enumerate(names, 1):
            inputs = await BarReconciliationAudit._name_inputs_1d(
                conn,
                symbol,
                policy_rows=corpus.policy_rows,
                lineage_missing=corpus.lineage_missing.get(symbol, ()),
                empty_spans=corpus.empty_spans.get(symbol, ()),
                seam_findings=corpus.seams.get(symbol, 0),
                latest_load_at=corpus.latest_load.get(symbol),
                listing_end=corpus.listing_end.get(symbol),
            )
            report = judge_name_1d(
                inputs,
                corpus.sessions,
                window.last_session,
                run_start,
                integ,
                era_start=corpus.era_start,
                delivered_session=corpus.delivered,
                timings=timings,
            )
            name_holds = holds.get(symbol, ())
            _name_facts_1d(out, f"{symbol}|1d", report, name_holds)
            stale = _stale_1d(symbol, report, inputs, name_holds)
            if stale is not None:
                stale_failing[symbol], held = stale
                held_stale += held
            if done % verdict_progress_every(len(names)) == 0 and done < len(names):
                logger.info(
                    "bar_integrity.verdict_progress",
                    **verdict_progress(done, len(names), monotonic() - started),
                )
        return _VerdictRun(
            out.facts,
            *out.counts(),
            timings,
            corpus.untraced_hidden(),
            len(names),
            tuple(held_stale),
            stale_unlisted_members(stale_failing, corpus.members, corpus.recorded_ends),
            len(corpus.members & set(names)),
        )

    @staticmethod
    async def _name_inputs_1d(
        conn: Any,
        symbol: str,
        *,
        policy_rows: list[PolicyRow],
        lineage_missing: Iterable[date],
        empty_spans: Iterable[tuple[date, date]],
        seam_findings: int,
        latest_load_at: datetime | None,
        listing_end: date | None = None,
    ) -> NameInputs1d:
        digests = {
            r["range_start"]: (r["digest"], r["rule_version"])
            for r in await conn.fetch(_SELECT_CURRENT_1D_DIGESTS_SQL, symbol)
        }
        return NameInputs1d(
            symbol=symbol,
            observations=_observations(
                await conn.fetch(
                    _SELECT_DAILY_RAW_SQL,
                    symbol,
                    _RAW_DAILY_VENDORS,
                    _RAW_DAILY_KINDS,
                    _RAW_DAILY_ZONES,
                )
            ),
            policy_rows=policy_rows,
            splits=_splits(await conn.fetch(_SELECT_DAILY_SPLITS_SQL, symbol)),
            stored=[
                StoredBar(
                    r["timestamp"],
                    r["open"],
                    r["high"],
                    r["low"],
                    r["close"],
                    r["volume"],
                    r["vendor"],
                    r["kind"],
                )
                for r in await conn.fetch(
                    _SELECT_STORED_1D_SQL,
                    symbol,
                    list(CANONICAL_1D_VENDORS),
                    list(CANONICAL_1D_KINDS),
                )
            ],
            flags=[
                (r["timestamp"], r["rule"], r["quarantine"])
                for r in await conn.fetch(_SELECT_1D_FLAG_RULES_SQL, symbol)
            ],
            current_digests=digests,
            lineage_missing_dates=list(lineage_missing),
            empty_spans=list(empty_spans),
            seam_findings=seam_findings,
            latest_load_at=latest_load_at,
            listing_end=listing_end,
            cutover_from=await read_daily_cutover(conn, symbol, datetime.now(UTC)),
        )

    @staticmethod
    async def _write_verdicts(
        conn: Any, run: _VerdictRun | _IntradayRun, run_start: datetime, *, already: int = 0
    ) -> None:
        """Write the verdict rows in groups of names, then confirm every row landed.

        `already` is the number of verdict rows this run wrote earlier (the 1d report), so the
        read-back of a second write counts both.

        integrity_monitor's writer swallows an insert failure into a warning, so the count is
        read back: a short write raises (a silent gap in the report would read as a missing
        verdict, which the gates treat as failing, but the cause must be loud).
        """
        per_group = _VERDICT_GROUP_NAMES * (len(CHECKS_1D) + 2)
        for i in range(0, len(run.facts), per_group):
            await emit_integrity_facts_async(conn, run.facts[i : i + per_group])
        written = await conn.fetchval(
            "SELECT count(*) FROM integrity_monitor WHERE monitor_type = $1 AND evaluated_at >= $2",
            _MONITOR_TYPE_VERDICT,
            run_start,
        )
        if written < already + len(run.facts):
            raise RuntimeError(
                f"bar_integrity verdicts: wrote {written} of {already + len(run.facts)} rows"
            )

    # -- intraday verdicts (plan 185-40) -----------------------------------------

    async def _intraday_report(
        self,
        pool: asyncpg.Pool,
        integ: _IntegrityParams,
        window: _Window,
        run_start: datetime,
        *,
        already: int,
    ) -> _IntradayRun:
        async with pool.acquire() as conn:
            run = await self._verdict_report_intraday(
                conn,
                integ,
                window,
                run_start,
                workers=integ.intraday_workers,
                dsn=self._db_dsn,
            )
        async with pool.acquire() as conn:
            await self._write_verdicts(conn, run, run_start, already=already)
        # Last: the other verdicts are already written and no pool connection is held while the
        # rebuild runs.
        run = await self._coverage_step(
            pool,
            window,
            run_start,
            run,
            already=already,
            lock_timeout_s=integ.coverage_cache_lock_timeout_s,
        )
        self._log_intraday(run)
        return run

    async def _coverage_step(
        self,
        pool: asyncpg.Pool,
        window: _Window,
        run_start: datetime,
        run: _IntradayRun,
        *,
        already: int,
        lock_timeout_s: int,
    ) -> _IntradayRun:
        """The coverage_cache verdicts of all names, written as a second group of rows; the
        returned run counts them."""
        names = list(run.names)
        started = perf_counter()
        drift = (
            await asyncio.to_thread(
                coverage_cache_drift, self._db_dsn, names, lock_timeout_s=lock_timeout_s
            )
            if names
            else {}
        )
        timings = {**run.timings, "coverage_cache": perf_counter() - started}
        out = _FactCollector(window.training_window_end)
        out.coverage_cache(names, drift)
        part = run._replace(facts=out.facts)
        async with pool.acquire() as conn:
            await self._write_verdicts(conn, part, run_start, already=already + len(run.facts))
        return run._replace(
            facts=[*run.facts, *out.facts],
            timings=timings,
            failing_by_check={
                **run.failing_by_check,
                "coverage_cache": out.failing.get("coverage_cache", 0),
            },
            passing_by_check={
                **run.passing_by_check,
                "coverage_cache": out.passing.get("coverage_cache", 0),
            },
        )

    @staticmethod
    async def _verdict_report_intraday(
        conn: Any,
        integ: _IntegrityParams,
        window: _Window,
        run_start: datetime,
        *,
        workers: int = 1,
        dsn: str | None = None,
    ) -> _IntradayRun:
        """Judge every name holding 5m bars on the intraday checks (design section 6), serially
        or in `workers` processes on their own read connections (`dsn`); main collects the
        verdicts in the names' order, so the facts are the same either way. In parallel mode
        the per-check and `load` seconds in the report are summed worker seconds (more than the
        wall time); `wall_total` is the loop's wall clock; `fact_collect` is in-memory fact
        collection in main, not a database write. The
        coverage ledger verdicts follow in `_coverage_step`, after these are written. A finding
        never raises."""
        corpus = await _IntradayCorpus.load(conn, integ, run_start)
        names = corpus.names
        out = _FactCollector(window.training_window_end)
        timings: dict[str, float] = {}
        recompute_failing: list[str] = []
        params = _ChunkParams(
            window.last_session,
            window.end,
            integ.slot_coverage_min_intraday,
            integ.split_continuity_rel_tol,
            integ.load_match_s,
            run_start,
            slot_policy=_slot_policy(integ),
        )
        tasks = [
            _NameTask(
                symbol,
                corpus.scope(symbol),
                corpus.stray.get(symbol, {}),
                corpus.listing_end.get(symbol),
                corpus.tier_months.get(symbol, frozenset()),
            )
            for symbol in names
        ]
        started = monotonic()
        last_logged = 0

        done = 0
        async for symbol, verdicts in _verdicts_in_order(
            conn, tasks, params, workers, dsn, timings
        ):
            write_started = perf_counter()
            for v in verdicts:
                out.verdict(f"{symbol}|{v.timeframe}", v.check, v.metric, v.threshold, v.passed)
                if v.check == CHECK_GRID_RECOMPUTE and not v.passed:
                    recompute_failing.append(
                        f"{symbol}|{v.timeframe}|findings={int(v.metric or 0)}"
                    )
            timings["fact_collect"] = timings.get("fact_collect", 0.0) + (
                perf_counter() - write_started
            )
            done += 1
            if done // _INTRADAY_PROGRESS_EVERY > last_logged and done < len(names):
                last_logged = done // _INTRADAY_PROGRESS_EVERY
                logger.info(
                    "bar_integrity.intraday_verdict_progress",
                    workers=max(workers, 1),
                    **verdict_progress(done, len(names), monotonic() - started),
                )
        if workers > 1:
            timings["wall_total"] = monotonic() - started
        if corpus.full_sweep:
            out.info(SWEEP_SUBJECT, INFO_DIGEST_FULL_SWEEP, float(len(names)), None, True)
        return _IntradayRun(
            out.facts,
            *out.counts(),
            timings,
            len(names),
            corpus.full_sweep,
            recompute_failing,
            tuple(names),
        )

    @staticmethod
    async def _verdict_report_slot_coverage(
        conn: Any,
        integ: _IntegrityParams,
        window: _Window,
        *,
        workers: int = 1,
        dsn: str | None = None,
    ) -> _IntradayRun:
        """The slot_coverage verdict of every name holding 5m bars, and no other check: the same
        verdict `_verdict_report_intraday` writes (the same `_judge_name` body, serial or in
        `workers` processes), from the slot reads alone (no grids, digests, splits or stray
        scan)."""
        names = [r["symbol"] for r in await conn.fetch(_INTRADAY_NAMES_SQL)]
        listing_end = {r["symbol"]: r["last_session"] for r in await conn.fetch(_LISTING_END_SQL)}
        tiers = await _read_tier_months(conn)
        params = _ChunkParams(
            window.last_session,
            window.end,
            integ.slot_coverage_min_intraday,
            integ.split_continuity_rel_tol,
            integ.load_match_s,
            window.end,
            slot_coverage_only=True,
            slot_policy=_slot_policy(integ),
        )
        tasks = [
            _NameTask(s, None, {}, listing_end.get(s), tiers.get(s, frozenset())) for s in names
        ]
        out = _FactCollector(window.training_window_end)
        timings: dict[str, float] = {}
        started = perf_counter()
        async for symbol, verdicts in _verdicts_in_order(
            conn, tasks, params, workers, dsn, timings
        ):
            for v in verdicts:
                out.verdict(f"{symbol}|{v.timeframe}", v.check, v.metric, v.threshold, v.passed)
        timings["wall_total"] = perf_counter() - started
        return _IntradayRun(out.facts, *out.counts(), timings, len(names), False, [], tuple(names))

    @staticmethod
    def _log_intraday(run: _IntradayRun) -> None:
        """Per-check pass and fail name counts, the skip count and the timings."""
        for check in CHECKS_INTRADAY:
            FINDINGS_TOTAL.add(
                run.failing_by_check.get(check, 0), {"check": f"bar_integrity_intraday_{check}"}
            )
        logger.info(
            "bar_integrity.report_intraday",
            n_names=run.n_names,
            full_sweep=run.full_sweep,
            failing_by_check=run.failing_by_check,
            passing_by_check=run.passing_by_check,
            seconds_by_check={k: round(v, 1) for k, v in run.timings.items()},
        )
        if run.recompute_failing:
            logger.error("bar_integrity.grid_recompute_findings", names=run.recompute_failing)
        print("\n# Intraday verdict report (bar_integrity)\n")
        print(f"{'check':<20} {'pass':>7} {'fail':>7} {'seconds':>9}")
        for check in CHECKS_INTRADAY:
            print(
                f"{check:<20} {run.passing_by_check.get(check, 0):>7} "
                f"{run.failing_by_check.get(check, 0):>7} {run.timings.get(check, 0.0):>9.1f}"
            )
        print(f"names {run.n_names}; full digest sweep {run.full_sweep}")

    # -- reporting -----------------------------------------------------------

    async def _report(
        self,
        pool: asyncpg.Pool,
        window: _Window,
        params: _Params,
        checks: Mapping[str, _Judged],
        grid: _GridOutcome,
    ) -> None:
        for name, judged in checks.items():
            n = judged.result.n_findings
            FINDINGS_TOTAL.add(n, {"check": name})
            if n and name not in _INFORMATIONAL_CHECKS:
                logger.error(
                    "bar_reconciliation.findings",
                    check=name,
                    n_findings=n,
                    n_judged=judged.n_judged,
                    subjects=list(judged.result.samples),
                )
            else:
                logger.info(
                    "bar_reconciliation.clean",
                    check=name,
                    n_judged=judged.n_judged,
                    notes=list(judged.result.samples),
                )
        for tf, share in grid.pooled_share.items():
            COMPLETENESS_SHARE.set(share, {"check": "completeness", "timeframe": tf})
        logger.info(
            "bar_reconciliation.grid",
            pooled_completeness=grid.pooled_share,
            masked_by_tf=grid.masked_by_tf,
            masked_derived_by_tf=grid.masked_derived_by_tf,
            partial_with_volume_by_tf=grid.partial_by_tf,
        )

        twe = window.training_window_end
        async with pool.acquire() as conn:
            if await conn.fetchval(_ALREADY_RECORDED_SQL, _MONITOR_TYPE, twe):
                logger.info("bar_reconciliation.facts_already_recorded", session=str(twe.date()))
            else:
                # All or nothing: a run killed mid-emission leaves no facts, so the retry's
                # already-recorded guard cannot skip the facts it never wrote.
                async with conn.transaction():
                    await self._emit_facts(conn, twe, params, checks, grid)

        self._print_report(window, checks, grid)

    @staticmethod
    async def _emit_facts(
        conn: Any,
        twe: datetime,
        params: _Params,
        checks: Mapping[str, _Judged],
        grid: _GridOutcome,
    ) -> None:
        """One summary fact per check (its own metric name, so the session-date idempotency
        guard keeps each), plus the per-cell detail the metrics deliberately omit."""
        for name, judged in checks.items():
            n = judged.result.n_findings
            subject = f"check={name}"
            await emit_integrity_fact_async(
                conn,
                _MONITOR_TYPE,
                subject,
                f"{name}_findings",
                float(n),
                0.0,
                n == 0 or name in _INFORMATIONAL_CHECKS,
                twe,
                idempotency_check=True,
            )
            await emit_integrity_fact_async(
                conn,
                _MONITOR_TYPE,
                subject,
                f"{name}_judged",
                float(judged.n_judged),
                None,
                True,
                twe,
                idempotency_check=True,
            )
        for cell in grid.shortfalls:
            await emit_integrity_fact_async(
                conn,
                _MONITOR_TYPE,
                f"check=completeness|symbol={cell.symbol}|tf={cell.timeframe}|year={cell.year}",
                "completeness_share",
                cell.share,
                params.completeness_min_share,
                False,
                twe,
            )
        for tf, n in grid.masked_derived_by_tf.items():
            await emit_integrity_fact_async(
                conn,
                _MONITOR_TYPE,
                f"check=masked_slots|tf={tf}",
                "masked_slots_derived_symbols",
                float(n),
                0.0,
                n == 0,
                twe,
            )

    @staticmethod
    def _log_verdicts(run: _VerdictRun) -> None:
        """The report's per-check pass and fail name counts, its timings and the blocking runs."""
        for check in CHECKS_1D:
            FINDINGS_TOTAL.add(
                run.failing_by_check.get(check, 0), {"check": f"bar_integrity_{check}"}
            )
        logger.info(
            "bar_integrity.report_1d",
            n_names=run.n_names,
            failing_by_check=run.failing_by_check,
            passing_by_check=run.passing_by_check,
            seconds_by_check={k: round(v, 1) for k, v in run.timings.items()},
        )
        if run.held_stale:
            logger.error("bar_integrity.freshness_1d_held", names=list(run.held_stale))
        print("\n# 1d verdict report (bar_integrity)\n")
        print(f"{'check':<22} {'pass':>7} {'fail':>7} {'seconds':>9}")
        for check in CHECKS_1D:
            print(
                f"{check:<22} {run.passing_by_check.get(check, 0):>7} "
                f"{run.failing_by_check.get(check, 0):>7} {run.timings.get(check, 0.0):>9.1f}"
            )
        for line in run.held_stale:
            print(f"held: {line}")

    @staticmethod
    def _print_report(
        window: _Window,
        checks: Mapping[str, _Judged],
        grid: _GridOutcome,
    ) -> None:
        print("# Bar reconciliation audit (D7)\n")
        print(
            f"Last session: {window.last_session}; judged sessions: {', '.join(map(str, window.lookback))}"
        )
        print(f"Completeness window from {window.year_start.date()}\n")
        print(f"{'check':<22} {'findings':>9} {'judged':>9}")
        for name, judged in checks.items():
            print(f"{name:<22} {judged.result.n_findings:>9} {judged.n_judged:>9}")
        print(f"\nPooled completeness by timeframe: {grid.pooled_share}")
        print(f"Masked slots by timeframe: {grid.masked_by_tf}")
        print(f"Masked slots on derived symbols: {grid.masked_derived_by_tf}")
        print(f"Partial-constituent slots with 5m volume (not masked): {grid.partial_by_tf}")
        total = sum(j.result.n_findings for j in checks.values())
        print(f"\n{'FINDINGS' if total else 'CLEAN'} -- observability only, never a hard gate.")


if __name__ == "__main__":
    try:
        init_otel_providers("indicagent-bar-reconciliation-audit")
    except OTelInitError as error:
        logger.warning("bar_reconciliation.otel_init_failed", error=str(error))

    settings = Settings()
    db_dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    asyncio.run(
        BarReconciliationAudit(
            db_dsn=db_dsn, slot_coverage_only="--slot-coverage-only" in sys.argv[1:]
        ).run()
    )

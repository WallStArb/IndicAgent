"""Recover the splits canonical 1d carries unadjusted, from an external split calendar (todo 587).

Canonical 1d must be split-adjusted (services/dividend_event_writer.py's basis; the panel builds on
it), but IBKR smart_trades 1d before 2016 misses about half of its splits (measured 2026-11-04).
This tool finds them from the calendar, never from jumps (a 3:2 or 5:4 split sits under any jump
threshold), and records each confirmed one as a corporate_action row, inferred_by calendar_audit
(migration 567, its own single-writer segment). Raw is never touched; applying the factor is the
daily rule's job (d2-v5), and the rows land in the same landing as that rule (todo 587, Order).

Two steps, with the evidence a reviewed, committed file between them:

--audit --out CSV [--symbols ...]: read-only. Per name, Yahoo's daily split-adjusted closes and
    split events (src/providers/yahoo.py), canonical 1d (the tradeable view) and the raw 1d series
    canonical is served from (daily_rule.RESCALABLE_SERIES). A split is confirmed by:
    1. the calendar: a recognised split ratio (APR infra.backfill.split_ratio_*, which refuses the
       spin-offs Yahoo writes as fractional splits) on its date;
    2. the price step: canonical steps by -log ratio across the date beyond Yahoo's adjusted step,
       Yahoo's adjusted close continuous (judge_calendar_split, threshold.split_continuity.rel_tol).
    A spin-off a calendar writes as a clean ratio is an explicit exclusion on the operator's list
    (config/corporate_actions/spin_off_exclusions.csv: excluded_spin_off, no row; it belongs to the
    dividend/total-return layer). No automatic veto: volume and new-listing witnesses were
    measured and rejected (2026-11-04: a co-listing within a week occurs on 69% of sessions).
    Then every raw series with an observation before the date is measured on its own: its close
    over Yahoo's adjusted close, medians over threshold.split_calendar.route_sessions sessions on each side inside
    the neighbouring calendar events, steps by -log ratio (unadjusted, the row names it in
    unadjusted_routes and the rule rescales it), 0 (adjusted) or anything else (conflict). A
    split with a conflicting or unmeasurable series gets no row (route_conflict): the scale is
    measured per series, never assumed across a vendor seam. Every event is written with its
    verdict and evidence.
--quarantine-unconfirmed CSV [--commit]: quarantine the first new-scale canonical bar of every
    candidate left unconfirmed (excluded_spin_off, route_conflict, conflict) under bar_quality_flag rule
    unconfirmed_split, and every bar of config/corporate_actions/operator_bad_bars.csv under rule
    operator_bad_bar, through bar_scrub.write_flags; dry run unless --commit.
--apply CSV [--commit]: re-judge each confirmed line under the current APR and insert it unless
    the name already has any corporate_action row (current, superseded or void) within a week of
    the date; one transaction under bar_derivation_writer. Dry run unless --commit.
--apply-rows CSV [--commit]: insert the operator rows file (todo 592) as corporate_action rows,
    same transaction and same existing-row guard. The calendar itself cannot confirm these: the
    vendor restated its history at its own date or depth (FBIZ, IJR, NVDA, PATK, WST), or the
    split witness is another raw series rather than Yahoo's calendar (UHAL). Each line carries
    the measured factor, the rescaled series, the day's real move, and its evidence; the rule
    (d2-v5) rescales it exactly as a confirmed split. Dry run unless --commit.
--apply-massive CSV [--commit]: insert the proposed rows file of ops_massive_split_audit.py
    (todo 600, admission step 4: Massive splits missing from corporate_action, each confirmed by
    the vendor's own unadjusted tape) as corporate_action rows, inferred_by massive_reference,
    recorded_at the capture's serve time (the announcement-time rule: a reference-derived row is
    knowable from its capture, never from its effective date). Every line is re-judged (a
    recognised split ratio under the current APR, the orientation, status proposed) and every
    cited reference_raw page must exist with that serve time; same transaction and existing-row
    guard as --apply. A line with a `supersedes` action id (the audit's redate_rows.csv: a
    recorded split dated sessions off the vendor's, todo 608 item 7) replaces that current
    restatement-source row instead of being blocked by it: the new row's `supersedes` names it,
    so the current view shows only the vendor-dated row (check_redate). --commit is refused unless the consumers know the code
    (MASSIVE_REFERENCE_CONSUMERS_READY, from corporate_actions.SPLIT_SOURCES; d2-v6 reads it).
--apply-market CSV [--commit]: insert an audit's market_unadjusted lines (todo 630) as
    corporate_action rows, inferred_by calendar_market: a market split the Yahoo calendar lists,
    canonical (Massive, served unadjusted) steps by in full, at least one incumbent (IBKR, Alpaca)
    is measured and every measured one reads adjusted by the same ratio, and the break day is the
    calendar's day; Massive's reference omits it. Every line is re-judged under the current APR;
    detail carries the evidence and the canonical closes; same transaction and existing-row guard
    as --apply, an operator route correction nearby never blocks it. The row means what a
    massive_reference row means (it rescales Massive, stales and rescales no incumbent). Dry run
    unless --commit.
    A line whose only route is massive/sip_flat (todo 633) is a market split of a Massive-served
    series and lands as a calendar_market row: factor is the filing's split ratio alone, an
    optional calendar_factor column keeps Yahoo's combined factor as evidence, and the line is
    refused unless the factor is a recognised ratio and canonical's stored step less
    calendar_adjusted_step reads unadjusted. Example, a 1-for-3 reverse split inside a combined
    event (columns symbol,effective_date,factor,unadjusted_routes,calendar_adjusted_step,reason,
    evidence,calendar_factor): ENOV,2022-04-04,0.333333333333,massive/sip_flat,0.047553,<reason>,<filing>,0.581
--sweep --out CSV [--rows-out CSV] [--symbols ...]: read-only (todo 592, the class emerged).
    Every lone break of canonical 1d - a |ln step| over the sweep threshold on a day when at
    most the sweep's name cap steps, so market-wide crash days stay out - classified by the
    per-series method that decided the ten landed cases: Yahoo's adjusted close is the
    continuity witness (it carries real moves, never split rescales), and every rescalable raw
    series is measured on its own across the break. Verdicts: single_bar_reversal (next session
    reverses the step; the odd bar quarantines via operator_bad_bars.csv), real_move (Yahoo
    adjusted carries the step; left alone), junction_rescale (canonical switches serving series
    and the pre series sits off correct by a constant factor; a rescale row), inseries_rescale
    (the serving tape itself switches scale at the break, a calendar event nearby: the FBIZ
    class; a rescale row), unrecorded_split (the tape switches scale with no calendar record -
    the jump side is dominated by unrecorded reverse splits; a rescale row), reported (anything
    the witnesses do not decide: no fix without vendor agreement). --rows-out writes the
    operator-rows lines for the three row verdicts; the worker reviews and lands them through
    --apply-rows.

effective_date is the last day on the old scale (migration 400's definition).
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import math
import statistics
import sys
import time
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import asdict, dataclass, fields, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID

project_root = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(project_root))

import psycopg  # noqa: E402

from scripts.infrastructure._write_mode_args import add_write_mode_args  # noqa: E402
from scripts.ops._common import file_sha256  # noqa: E402
from scripts.ops.bars import ops_massive_split_gap as split_gap  # noqa: E402
from scripts.ops.bars.ops_split_detect import SPLIT_RULE_KEYS, split_rule_from_apr  # noqa: E402
from services.bar_selection import read_split_rows  # noqa: E402
from src.config.apr_read import read_apr, read_apr_value_async
from src.config.settings import Settings  # noqa: E402
from src.intelligence.bars.corporate_actions import (  # noqa: E402
    CALENDAR_MARKET_SOURCE,
    MASSIVE_REFERENCE_SOURCE,
    RESTATEMENT_SOURCES,
    SPLIT_SOURCES,
    SplitRatioRule,
    is_market_split,
    judge_calendar_split,
    recognised_split_ratio,
    scale_step,
)
from src.intelligence.bars.daily_rule import (  # noqa: E402
    FALLBACK_PAIR,
    PRIMARY_PAIR,
    RAW_DAILY_SESSION_ZONE,
    RESCALABLE_SERIES,
    VENDOR_ALPACA,
    VENDOR_IBKR,
    rescale_routes,
)
from src.intelligence.bars.split_record_gap import (
    APR_PREFIX,  # noqa: E402
    GapParams,  # noqa: E402
    classify_step,  # noqa: E402
    params_from_apr,  # noqa: E402
    within_residual,  # noqa: E402
)
from src.intelligence.bars.split_rescale import (  # noqa: E402
    SplitFactor,
    scales_for_sessions,
    split_row_routes,
)
from src.intelligence.bars.vendor_kind import VENDOR_MASSIVE  # noqa: E402
from src.providers.yahoo import fetch_daily_close_and_splits, is_permanent_no_data  # noqa: E402

REL_TOL_KEY = "threshold.split_continuity.rel_tol"
ROUTE_SESSIONS_KEY = "threshold.split_calendar.route_sessions"
# Operator-maintained spin-offs a calendar writes as clean split ratios (todo 587 Decision point
# 2): never a split row; they belong to the dividend/total-return layer.
SPIN_OFF_EXCLUSIONS = project_root / "config" / "corporate_actions" / "spin_off_exclusions.csv"
# Share-count splits the level witness cannot carry alone (an odd ratio, or a step off the ratio)
# that the Yahoo split calendar witnesses (todo 781). The date is the execution date.
WITNESSED_SPLITS = project_root / "scripts" / "ops" / "bars" / "split_gap_witnessed.csv"
# Operator-listed bad bars (todo 587 point 6; the planned operator_bad_bar quarantine): a calendar
# conflict whose step bracket holds one is that bar, not an unconfirmed split.
OPERATOR_BAD_BARS = project_root / "config" / "corporate_actions" / "operator_bad_bars.csv"
_WRITER_ROLE = "bar_derivation_writer"
# "Across the date" means sessions this close to the calendar date; a split with no session
# nearby (a hole, a listing that starts after it) is unmeasured. Definitional, not tunables.
_MAX_DAYS_AFTER = 5
_MAX_DAYS_BEFORE = 7
# Any row of the name within this many days, current, superseded or void, means the event is
# already decided (an overlap or seam row a session apart, an operator's void): never a second row.
SAME_EVENT_DAYS = 7
# A read-only audit's patience with Yahoo's rate limit; a name still failing is a fetch_error line.
_FETCH_ATTEMPTS = 3
_FETCH_RETRY_S = 5.0

_CANONICAL_SQL = """
SELECT ("timestamp" AT TIME ZONE 'UTC')::date, close, vendor, kind FROM market_data_ohlcv_tradeable
WHERE symbol = %s AND timeframe = '1d' AND close > 0 ORDER BY timestamp
"""
# The rescalable raw series as the daily read reads them (bar_derivation._SELECT_DAILY_RAW_SQL):
# session-dated in each series' zone, test callers' requests left out.
_RAW_SQL = """
SELECT r.vendor, r.kind, (r."timestamp" AT TIME ZONE s.zone)::date AS bar_date, r.close
FROM ohlcv_raw r
JOIN unnest(%s::text[], %s::text[], %s::text[]) AS s(vendor, kind, zone)
  ON s.vendor = r.vendor AND s.kind = r.kind
LEFT JOIN ohlcv_request q ON q.request_id = r.request_id
WHERE r.symbol = %s AND r.timeframe = '1d' AND r.close > 0
  AND (q.caller IS NULL OR q.caller NOT LIKE 'test-%%')
ORDER BY bar_date
"""
_RESCALABLE = sorted(RESCALABLE_SERIES)
# The raw series each canonical (vendor, kind) is served from (canonical_bar_lineage's mapping).
# A Massive-served canonical bar (massive, sip_flat_adj) has no entry: its remedy is never an
# operator rescale row (corporate_actions.is_market_split: such a row never rescales Massive)
# but a market split row from ops_massive_split_audit, so the sweep reports its breaks.
_RAW_SERIES_OF = {
    PRIMARY_PAIR[VENDOR_IBKR]: (VENDOR_IBKR, "smart_trades"),
    FALLBACK_PAIR: (VENDOR_IBKR, "smart_trades"),
    PRIMARY_PAIR[VENDOR_ALPACA]: (VENDOR_ALPACA, "sip_rth"),
}
_ACTIVE_SQL = "SELECT symbol FROM instruments WHERE is_active ORDER BY symbol"
# The sweep gate's scope (todo 646, lead ruling): the active names and the members of the
# universe membership (inactive ones included), permanently. Read apart so each count can fail.
_MEMBERS_SQL = "SELECT DISTINCT symbol FROM universe_membership"
_EXISTING_SQL = """
SELECT action_type, effective_date, factor, inferred_by, detail ? 'rows_file', action_id::text,
       detail -> 'unadjusted_routes'
FROM corporate_action
WHERE symbol = %s AND effective_date BETWEEN %s::date - %s AND %s::date + %s
"""
# The row a redate replaces must still be current (neither superseded nor void).
_CURRENT_SQL = """
SELECT symbol, action_type, effective_date, factor, inferred_by FROM corporate_action_current
WHERE action_id = %s::uuid
"""
_INSERT_SQL = """
INSERT INTO corporate_action
    (symbol, action_type, effective_date, factor, inferred_by, evidence_request_ids, detail)
VALUES (%s, %s, %s, %s, 'calendar_audit', '{}'::uuid[], %s::jsonb)
"""


# A calendar_market row (todo 630): a market split Massive's reference omits, recorded from the calendar audit's evidence.
_INSERT_MARKET_SQL = """
INSERT INTO corporate_action
    (symbol, action_type, effective_date, factor, inferred_by, evidence_request_ids, detail)
VALUES (%s, %s, %s, %s, 'calendar_market', '{}'::uuid[], %s::jsonb)
"""
# The canonical 1d closes either side of the break, read when the row is built (its evidence).
_CANONICAL_CLOSES_SQL = """
SELECT ("timestamp" AT TIME ZONE 'UTC')::date, close FROM market_data_ohlcv
WHERE symbol = %s AND timeframe = '1d' AND volume > 0
  AND ("timestamp" AT TIME ZONE 'UTC')::date IN (%s::date, %s::date)
ORDER BY "timestamp"
"""
# The audit rounds its steps to six decimals; the recorded step must match the stored closes' own.
_CLOSE_STEP_TOL = 2e-6


# A Massive-reference row (todo 600): recorded_at is the capture's serve time, never now().
_INSERT_MASSIVE_SQL = """
INSERT INTO corporate_action
    (symbol, action_type, effective_date, factor, inferred_by, evidence_request_ids, detail,
     recorded_at, supersedes)
VALUES (%s, %s, %s, %s, 'massive_reference', '{}'::uuid[], %s::jsonb, %s::timestamptz, %s::uuid)
"""
_REFERENCE_SERVED_SQL = """
SELECT reference_raw_id::text, served_at FROM reference_raw
WHERE vendor = 'massive' AND endpoint = ANY(%s) AND reference_raw_id = ANY(%s::uuid[])
"""
_REVERSE_RESIDUAL_KEY = APR_PREFIX + "reverse_residual_ratio"
# Yahoo serves a ratio to three decimals; the row records the vendor factor.
_WITNESS_FACTOR_TOL = 0.01
# The splits families a massive_reference row may cite (reference_raw.endpoint).
MASSIVE_SPLITS_ENDPOINTS = ("/v3/reference/splits", "splits")
# The consumers of corporate_action_current must know massive_reference before a row lands
# (before d2-v6 the daily rule read every split that was not calendar_audit as a stale-scale
# split and would have quarantined the incumbents' pre-split history). They read one table of
# meanings, corporate_actions.SPLIT_SOURCES (the daily read and selection raise on a code outside
# it), so the writer derives its gate from the same table instead of a hand-flipped switch.
MASSIVE_REFERENCE_CONSUMERS_READY = MASSIVE_REFERENCE_SOURCE in SPLIT_SOURCES
CALENDAR_MARKET_CONSUMERS_READY = CALENDAR_MARKET_SOURCE in SPLIT_SOURCES


# Raw Massive day bars, session-dated in New York (window_start is midnight New York), the load's
# test callers left out (the lineage view's rule, migration 588).
_MASSIVE_RAW_SQL = """
SELECT (r."timestamp" AT TIME ZONE 'America/New_York')::date AS d, r.close
FROM ohlcv_raw r
JOIN ohlcv_load l ON l.load_id = r.load_id
WHERE r.symbol = %s AND r.timeframe = '1d' AND r.vendor = 'massive' AND r.kind = 'sip_flat'
  AND r.close > 0 AND l.caller NOT LIKE 'test-%%'
ORDER BY 1
"""


# One raw series of a name: (session date, close) in date order.
RawSeries = Sequence[tuple[date, float]]


def series_key(series: tuple[str, str]) -> str:
    return f"{series[0]}/{series[1]}"


@dataclass(frozen=True)
class CalendarEvent:
    """One calendar split event judged against canonical (one line of the audit CSV)."""

    symbol: str
    calendar_date: date
    calendar_factor: float
    # judge_calendar_split's verdict, "unmeasured", or for a confirmed price step: route_conflict
    # (a series conflicts or cannot be measured) or excluded_spin_off (the operator's list)
    verdict: str
    ratio: float | None = None
    effective_date: date | None = None  # canonical's last session on the old scale
    canonical_step: float | None = None
    calendar_adjusted_step: float | None = None
    canonical_vendor: str | None = None  # the canonical bar before the step
    canonical_kind: str | None = None
    # Confirmed and adjusted events only. JSON {"vendor/kind": log step of the series' close over
    # Yahoo's across the date, or null when the series has observations before the date but
    # cannot be measured}
    route_steps: str | None = None
    # ";"-joined vendor/kind of the series measured unadjusted (what a row's detail records; on
    # an adjusted event, a series still unadjusted for a split canonical is adjusted for)
    unadjusted_routes: str | None = None


def _bracket(days: Sequence[date], on: date) -> tuple[int, int] | None:
    """Indices (last session before `on`, first on or after it), or None when not measurable."""
    after = bisect_left(days, on)
    if after == 0 or after == len(days):
        return None
    if (days[after] - on).days > _MAX_DAYS_AFTER or (on - days[after - 1]).days > _MAX_DAYS_BEFORE:
        return None
    return after - 1, after


# Steps are recorded to six decimals and judged as recorded, so --apply re-judges the same numbers.
def _route_step(
    series: RawSeries,
    calendar_close: Mapping[date, float],
    day: date,
    effective: date,
    span: tuple[date, date],
    n: int,
) -> float | None:
    """log(close / calendar close) after the date minus before it, medians over the series' n
    sessions nearest the date on each side inside span (between the neighbouring calendar events,
    so no other event's factor enters). None when a side is empty, or when the series has a bar
    after effective_date and before the date (the rule rescales on or before effective_date only,
    so that bar would keep the old scale)."""
    lo, hi = span
    if any(effective < d < day for d, _ in series):
        return None
    before = [c / calendar_close[d] for d, c in series if lo <= d < day and d in calendar_close]
    after = [c / calendar_close[d] for d, c in series if day <= d < hi and d in calendar_close]
    if not before or not after:
        return None
    return round(math.log(statistics.median(after[:n]) / statistics.median(before[-n:])), 6)


def _unadjusted(
    route_steps: Mapping[str, float | None], ratio: float, rel_tol: float
) -> list[str] | None:
    """The series measured unadjusted, or None when any series is unmeasured or conflicts."""
    readings = {
        key: None if step is None else scale_step(step, ratio, rel_tol)
        for key, step in route_steps.items()
    }
    if any(r is None or r == "conflict" for r in readings.values()):
        return None
    return sorted(key for key, r in readings.items() if r == "unadjusted")


def _final_verdict(
    symbol: str,
    calendar_date: date,
    canonical_series: str,
    route_steps: Mapping[str, float | None],
    ratio: float,
    rel_tol: float,
    excluded: Collection[tuple[str, date]],
) -> tuple[str, list[str] | None]:
    """A price-confirmed split's final verdict and its unadjusted series: an operator-listed
    spin-off is excluded; otherwise every series must read unadjusted or adjusted, canonical's own
    unadjusted. Pure; confirmed_rows re-runs it on the recorded numbers."""
    unadjusted = _unadjusted(route_steps, ratio, rel_tol)
    if (symbol, calendar_date) in excluded:
        return "excluded_spin_off", unadjusted
    if unadjusted is None or canonical_series not in unadjusted:
        return "route_conflict", unadjusted
    return "confirmed", unadjusted


def market_unadjusted(
    canonical_vendor: str | None,
    route_steps: Mapping[str, float | None],
    ratio: float,
    rel_tol: float,
) -> bool:
    """Todo 630's three-witness rule for a split the calendar lists, canonical (Massive, served
    unadjusted) steps by in full, and Massive's reference omits: at least one incumbent series is
    measured and every measured one reads adjusted by the same ratio (an unmeasured, unadjusted or
    conflicting incumbent keeps it a report). Pure; market_rows re-runs it on the recorded numbers.
    """
    if canonical_vendor != VENDOR_MASSIVE or not route_steps:
        return False
    return all(
        step is not None and scale_step(step, ratio, rel_tol) == "adjusted"
        for step in route_steps.values()
    )


def judge_events(
    symbol: str,
    canonical: Sequence[tuple[date, float, str, str]],
    calendar: Sequence[tuple[date, float, float]],
    raw: Mapping[tuple[str, str], RawSeries],
    rule: SplitRatioRule,
    rel_tol: float,
    route_sessions: int,
    excluded: Collection[tuple[str, date]] = (),
) -> list[CalendarEvent]:
    """Every calendar split event of one name, judged. Pure. excluded is the operator's spin-off
    list as (symbol, calendar date)."""
    c_days = [row[0] for row in canonical]
    # yfinance can emit an action row with no price: steps use priced rows only.
    priced = [row for row in calendar if math.isfinite(row[1]) and row[1] > 0]
    y_days = [row[0] for row in priced]
    y_close = {row[0]: row[1] for row in priced}
    event_days = sorted(day for day, _c, f in calendar if math.isfinite(f) and f not in (0.0, 1.0))
    events: list[CalendarEvent] = []
    for day, _close, factor in calendar:
        if not math.isfinite(factor) or factor in (0.0, 1.0):
            continue
        c, y = _bracket(c_days, day), _bracket(y_days, day)
        if c is None or y is None:
            events.append(CalendarEvent(symbol, day, factor, "unmeasured"))
            continue
        c_step = math.log(canonical[c[1]][1] / canonical[c[0]][1])
        y_step = math.log(priced[y[1]][1] / priced[y[0]][1])
        verdict, ratio = judge_calendar_split(factor, c_step, y_step, rule, rel_tol)
        effective, _, vendor, kind = canonical[c[0]]
        route_steps: dict[str, float | None] | None = None
        unadjusted: list[str] | None = None
        if verdict in ("confirmed", "adjusted"):
            assert ratio is not None
            i = bisect_left(event_days, day)
            span = (
                event_days[i - 1] if i else date.min,
                event_days[i + 1] if i + 1 < len(event_days) else date.max,
            )
            route_steps = {
                series_key(series): _route_step(rows, y_close, day, effective, span, route_sessions)
                for series, rows in sorted(raw.items())
                if rows and rows[0][0] < day
            }
            if verdict == "confirmed":
                own = _RAW_SERIES_OF.get((vendor, kind))
                verdict, unadjusted = _final_verdict(
                    symbol,
                    day,
                    series_key(own) if own else "",
                    route_steps,
                    ratio,
                    rel_tol,
                    excluded,
                )
                if (
                    verdict == "route_conflict"
                    and market_unadjusted(vendor, route_steps, ratio, rel_tol)
                    and canonical[c[1]][0] == day  # the break day is the calendar's day
                ):
                    verdict, unadjusted = "market_unadjusted", []
            else:
                unadjusted = _unadjusted(route_steps, ratio, rel_tol)
        events.append(
            CalendarEvent(
                symbol,
                day,
                factor,
                verdict,
                ratio,
                effective,
                round(c_step, 6),
                round(y_step, 6),
                vendor,
                kind,
                None if route_steps is None else json.dumps(route_steps, sort_keys=True),
                None if unadjusted is None else ";".join(unadjusted),
            )
        )
    return events


def _operator_rows(path: Path) -> Iterator[tuple[tuple[str, date], dict[str, str]]]:
    """The validated lines of an operator list: ((symbol, date), line). Every line needs a reason
    and its evidence; a malformed or duplicated line raises."""
    seen: set[tuple[str, date]] = set()
    with path.open() as fh:
        for line in csv.DictReader(fh):
            key = (line["symbol"], date.fromisoformat(line["date"]))
            if (
                not (line["reason"] or "").strip()
                or not (line["evidence"] or "").strip()
                or key in seen
            ):
                raise ValueError(f"{path.name} {key}: needs one line with reason and evidence")
            seen.add(key)
            yield key, line


def operator_list(path: Path) -> dict[tuple[str, date], str]:
    """An operator list (the spin-off exclusions, the bad bars): (symbol, date) -> reason."""
    return {key: line["reason"] for key, line in _operator_rows(path)}


def witnessed_splits(path: Path) -> dict[tuple[str, date], float]:
    """(symbol, execution date) -> the witnessed factor."""
    return {key: float(line["factor"]) for key, line in _operator_rows(path)}


ISSUER_DECLARATION = "issuer_declaration"


def issuer_declarations(path: Path) -> dict[tuple[str, date], str]:
    """(symbol, execution date) -> the evidence of the witnessed lines the issuer itself declared
    (reason `issuer_declaration`; lead ruling 2026-12-26). Such a split needs no tape step: a
    stock dividend of a few percent is under what two closes can show."""
    return {
        key: line["evidence"].strip()
        for key, line in _operator_rows(path)
        if line["reason"].strip() == ISSUER_DECLARATION
    }


DISPOSITION_CLASSES = ("real_move", "identity")


def sweep_dispositions(path: Path) -> dict[tuple[str, date], str]:
    """A sweep disposition file: (symbol, date) -> class, from the optional `class` column:
    `real_move` (the default, a column or a blank cell absent) or `identity` (todo 624: the break
    is a cross-issuer or cross-security seam that stays in canonical until the identity map cuts
    it, so the line records the seam and must leave once the break is gone). Any other value
    raises; the lines are validated as `operator_list` validates them."""
    out: dict[tuple[str, date], str] = {}
    for key, line in _operator_rows(path):
        kind = (line.get("class") or "").strip() or "real_move"
        if kind not in DISPOSITION_CLASSES:
            raise ValueError(f"{path.name} {key}: unknown class {kind!r}")
        out[key] = kind
    return out


@dataclass(frozen=True)
class AuditParams:
    """The audit's APR (raises KeyError on a missing key: migrations 461, 567 and 571 seed them)."""

    rule: SplitRatioRule
    rel_tol: float
    route_sessions: int

    @classmethod
    def from_apr(cls, values: Mapping[str, Any]) -> AuditParams:
        return cls(
            split_rule_from_apr(values),
            float(values[REL_TOL_KEY]),
            int(values[ROUTE_SESSIONS_KEY]),
        )


def _apr(conn: Any) -> AuditParams:
    with conn.cursor() as cur:
        return AuditParams.from_apr(
            read_apr(cur, [*SPLIT_RULE_KEYS, REL_TOL_KEY, ROUTE_SESSIONS_KEY])
        )


def _raw_series(conn: Any, symbol: str) -> dict[tuple[str, str], list[tuple[date, float]]]:
    vendors, kinds = zip(*_RESCALABLE, strict=True)
    zones = [RAW_DAILY_SESSION_ZONE[series] for series in _RESCALABLE]
    raw: dict[tuple[str, str], list[tuple[date, float]]] = {}
    for vendor, kind, day, close in conn.execute(
        _RAW_SQL, (list(vendors), list(kinds), zones, symbol)
    ):
        raw.setdefault((vendor, kind), []).append((day, float(close)))
    return raw


def massive_witness(
    closes: Sequence[tuple[date, float]], splits: Sequence[SplitFactor]
) -> list[tuple[date, float, float]]:
    """Massive's route as a continuity witness in the Yahoo calendar's shape: (session date,
    close on today's scale, the factor of a market split whose new scale starts that session,
    else 0). Prices divide by split_rescale.scales_for_sessions, selection's arithmetic over the
    market splits (corporate_actions.is_market_split), so the witness is the series canonical
    serves from Massive. Pure."""
    days = [d for d, _c in closes]
    scales = scales_for_sessions(days, splits)
    first_new: dict[date, float] = {}
    for split in splits:
        i = bisect_right(days, split.effective_date)
        # A split whose old scale ends before the first Massive bar has no event in the series.
        if 0 < i < len(days):
            first_new[days[i]] = first_new.get(days[i], 1.0) * split.factor
    return [(d, c / scales[d], first_new.get(d, 0.0)) for d, c in closes]


def _massive_calendar(conn: Any, symbol: str) -> tuple[list[tuple[date, float, float]], str | None]:
    """The Massive route of one name from raw (massive, sip_flat) and its market splits."""
    closes = [(d, float(c)) for d, c in conn.execute(_MASSIVE_RAW_SQL, (symbol,))]
    if not closes:
        return [], "no Massive day bars in ohlcv_raw"
    with conn.cursor() as cur:
        rows = read_split_rows(cur, symbol)
    splits = [SplitFactor(r.effective_date, r.factor) for r in rows if r.market_fact]
    return massive_witness(closes, splits), None


def _fetch_calendar(symbol: str) -> tuple[list[tuple[date, float, float]], str | None]:
    """Yahoo's daily closes and split events, retried against its rate limit; (calendar, error).
    A permanent no-data answer (a delisted name) returns at once: asking again changes nothing."""
    for attempt in range(_FETCH_ATTEMPTS):
        calendar, error = asyncio.run(fetch_daily_close_and_splits(symbol))
        if error is None:
            return calendar, None
        if is_permanent_no_data(error):
            return calendar, error
        time.sleep(_FETCH_RETRY_S * (attempt + 1))
    return calendar, error


def audit(settings: Settings, symbols: Sequence[str] | None, out: Path) -> dict[str, int]:
    """Read-only: every calendar event of every name into `out`; returns counts per verdict."""
    counts: dict[str, int] = {}
    excluded = operator_list(SPIN_OFF_EXCLUSIONS)
    with psycopg.connect(settings.database_url) as conn, out.open("w", newline="") as fh:
        params = _apr(conn)
        names = list(symbols) if symbols else [r[0] for r in conn.execute(_ACTIVE_SQL)]
        writer = csv.DictWriter(fh, fieldnames=[*CalendarEvent.__dataclass_fields__, "error"])
        writer.writeheader()
        for symbol in names:
            calendar, error = _fetch_calendar(symbol)
            if error is not None:
                writer.writerow({"symbol": symbol, "verdict": "fetch_error", "error": error})
                counts["fetch_error"] = counts.get("fetch_error", 0) + 1
                continue
            canonical = [
                (d, float(c), v, k) for d, c, v, k in conn.execute(_CANONICAL_SQL, (symbol,))
            ]
            for event in judge_events(
                symbol,
                canonical,
                calendar,
                _raw_series(conn, symbol),
                params.rule,
                params.rel_tol,
                params.route_sessions,
                excluded,
            ):
                writer.writerow({**asdict(event), "error": ""})
                counts[event.verdict] = counts.get(event.verdict, 0) + 1
    return counts


def _route(key: str) -> dict[str, str]:
    vendor, kind = key.split("/")
    return {"vendor": vendor, "kind": kind}


# The operator rows file's columns (todo 592): every column required, every line its own evidence.
OPERATOR_ROWS_COLUMNS = (
    "symbol",
    "effective_date",
    "factor",
    "unadjusted_routes",
    "calendar_adjusted_step",
    "reason",
    "evidence",
)
# Optional: Yahoo's calendar factor when the event is combined (a reverse split times a
# distribution); recorded as evidence, never applied.
OPERATOR_ROWS_OPTIONAL = ("calendar_factor",)
MASSIVE_ROUTE = f"{VENDOR_MASSIVE}/sip_flat"


# The factor plausibility bound (corporate_actions._MAX_SPLIT_TERMS's interface bound): a
# recorded factor outside it is a hand-edit typo, not a measured vendor scale.
_OPERATOR_ROWS_MAX_FACTOR = 50.0


def operator_rows(path: Path) -> list[dict[str, Any]]:
    """The operator rows file as corporate_action rows (todo 592): the rows the calendar cannot
    confirm, measured by hand per the audit's per-series method and decided by the lead.

    factor is the recorded old-scale/new-scale price the daily rule divides by, so a vendor whose
    series sits at half the correct level records 0.5 (the rule doubles it) and an unadjusted
    2:1 records 2.0; a measured factor need be no clean ratio (PATK's 2.5 is the vendor's exact
    scale), so the only bound is the split-ratio interface bound. effective_date is the last day
    on the old scale of the recorded series (migration 400). unadjusted_routes is the
    ';'-joined rescalable series the rule rescales on or before it (RESCALABLE_SERIES; at least
    one, each named once, the rule raises without). calendar_adjusted_step is the day's real
    move at the effective date (Yahoo's adjusted close, or the witnessing series' own continuous
    step), what D7 judges the date against. detail carries all of it, the reason, the evidence,
    and the file's sha256. The symbol is stripped; every rejection names its line.

    A line whose only route is massive/sip_flat is a market split (todo 633): a calendar_market
    row, the same meaning as massive_reference, for a Massive-served series no incumbent route
    writer can record. Its factor is the filing's split ratio alone (a recognised ratio,
    re-judged against the stored canonical step at apply time); a combined event's calendar_factor
    column is evidence only, and the distribution part stays a real move (its own disposition)."""
    digest = file_sha256(path)
    rows: list[dict[str, Any]] = []
    decided: set[tuple[str, date]] = set()
    with path.open() as fh:
        for line in csv.DictReader(fh):
            empty = [c for c in OPERATOR_ROWS_COLUMNS if not (line.get(c) or "").strip()]
            if empty:
                raise ValueError(f"{path.name}: {empty} missing on a line")
            symbol, day = line["symbol"].strip(), date.fromisoformat(line["effective_date"])
            where = f"{symbol} {day}"
            factor = float(line["factor"])
            if not (
                math.isfinite(factor)
                and 1.0 / _OPERATOR_ROWS_MAX_FACTOR <= factor <= _OPERATOR_ROWS_MAX_FACTOR
                and factor != 1
            ):
                raise ValueError(f"{where}: unusable factor {factor!r}")
            step = float(line["calendar_adjusted_step"])
            if not math.isfinite(step):
                raise ValueError(f"{where}: unusable calendar_adjusted_step {step!r}")
            named = [key.strip() for key in line["unadjusted_routes"].split(";")]
            massive = MASSIVE_ROUTE in named
            if massive and named != [MASSIVE_ROUTE]:
                # A market split and an incumbent route correction are different facts.
                raise ValueError(f"{where}: {MASSIVE_ROUTE} must be the only route on its line")
            routes = []
            for key in () if massive else named:
                try:
                    route = _route(key)
                except ValueError:
                    raise ValueError(f"{where}: malformed route {key!r}") from None
                # Raises on a series the rule cannot rescale.
                rescale_routes(route["vendor"], route["kind"])
                if route in routes:
                    raise ValueError(f"{where}: {key} named twice")
                routes.append(route)
            if (symbol, day) in decided:
                raise ValueError(f"{where}: decided twice in {path.name}")
            decided.add((symbol, day))
            detail: dict[str, Any] = {
                "calendar_adjusted_step": step,
                "reason": line["reason"].strip(),
                "evidence": line["evidence"].strip(),
                "rows_file": path.name,
                "rows_sha256": digest,
                "todo": 592,
            }
            row: dict[str, Any] = {
                "symbol": symbol,
                "action_type": "split" if factor > 1 else "reverse_split",
                "effective_date": day,
                "factor": factor,
                "detail": detail,
            }
            if massive:
                # A market split the vendor serves unadjusted (todo 633): factor is the filing's
                # split alone; a combined calendar factor is evidence, never the applied factor.
                row["inferred_by"] = CALENDAR_MARKET_SOURCE
                detail["canonical_route"] = _route(MASSIVE_ROUTE)
                detail["todo"] = 633
                combined = (line.get("calendar_factor") or "").strip()
                if combined:
                    detail["calendar_factor"] = float(combined)
                    detail["residual_factor"] = float(combined) / factor
            else:
                detail["unadjusted_routes"] = routes
            rows.append(row)
    return rows


def confirmed_rows(
    path: Path, params: AuditParams, excluded: Collection[tuple[str, date]] | None = None
) -> list[dict[str, Any]]:
    """The audit CSV's confirmed lines as corporate_action rows (factor = old/new-scale price).

    Each line is re-judged from its recorded steps under the current APR and the current spin-off
    list, every series' scale included (a hand-edited file, or one from another tolerance, cannot
    write what the current rule would not confirm), so the parameters in detail are the ones that confirmed it,
    beside the file's sha256. detail.unadjusted_routes is the list the daily rule rescales."""
    digest = file_sha256(path)
    if excluded is None:
        excluded = operator_list(SPIN_OFF_EXCLUSIONS)
    rows = []
    with path.open() as fh:
        for line in csv.DictReader(fh):
            if line["verdict"] != "confirmed":
                continue
            where = f"{line['symbol']} {line['calendar_date']}"
            verdict, ratio = judge_calendar_split(
                float(line["calendar_factor"]),
                float(line["canonical_step"]),
                float(line["calendar_adjusted_step"]),
                params.rule,
                params.rel_tol,
            )
            if verdict != "confirmed" or not math.isclose(ratio or 0.0, float(line["ratio"])):
                raise ValueError(f"{where}: {verdict} under the current APR")
            assert ratio is not None
            route_steps = json.loads(line["route_steps"])
            own = _RAW_SERIES_OF.get((line["canonical_vendor"], line["canonical_kind"]))
            verdict, unadjusted = _final_verdict(
                line["symbol"],
                date.fromisoformat(line["calendar_date"]),
                series_key(own) if own else "",
                route_steps,
                ratio,
                params.rel_tol,
                excluded,
            )
            if verdict != "confirmed" or ";".join(unadjusted or ()) != line["unadjusted_routes"]:
                raise ValueError(f"{where}: {verdict} ({unadjusted}) under the current APR")
            rows.append(
                {
                    "symbol": line["symbol"],
                    "action_type": "split" if ratio > 1 else "reverse_split",
                    "effective_date": date.fromisoformat(line["effective_date"]),
                    "factor": ratio,
                    "detail": {
                        "calendar": "yahoo",
                        "calendar_date": line["calendar_date"],
                        "calendar_factor": float(line["calendar_factor"]),
                        "canonical_step": float(line["canonical_step"]),
                        "calendar_adjusted_step": float(line["calendar_adjusted_step"]),
                        "canonical_route": {
                            "vendor": line["canonical_vendor"],
                            "kind": line["canonical_kind"],
                        },
                        "route_steps": route_steps,
                        "unadjusted_routes": [_route(key) for key in unadjusted or ()],
                        "audit_file": path.name,
                        "audit_sha256": digest,
                        "rule": asdict(params.rule),
                        "rel_tol": params.rel_tol,
                        "route_sessions": params.route_sessions,
                        "todo": 587,
                    },
                }
            )
    return rows


def market_rows(
    path: Path, params: AuditParams, excluded: Collection[tuple[str, date]] | None = None
) -> list[dict[str, Any]]:
    """The audit CSV's market_unadjusted lines as calendar_market rows (todo 630; factor =
    old/new-scale price). Each line is re-judged from its recorded numbers under the current APR
    and the current spin-off list: the calendar price-confirms the split, no series conflicts, the
    canonical vendor is Massive, every measured incumbent reads adjusted by the same ratio, and
    the last old-scale session is the one just before the calendar day. detail carries the
    evidence beside the file's sha256."""
    digest = file_sha256(path)
    if excluded is None:
        excluded = operator_list(SPIN_OFF_EXCLUSIONS)
    rows = []
    with path.open() as fh:
        for line in csv.DictReader(fh):
            if line["verdict"] != "market_unadjusted":
                continue
            where = f"{line['symbol']} {line['calendar_date']}"
            verdict, ratio = judge_calendar_split(
                float(line["calendar_factor"]),
                float(line["canonical_step"]),
                float(line["calendar_adjusted_step"]),
                params.rule,
                params.rel_tol,
            )
            if verdict != "confirmed" or not math.isclose(ratio or 0.0, float(line["ratio"])):
                raise ValueError(f"{where}: {verdict} under the current APR")
            assert ratio is not None
            route_steps = json.loads(line["route_steps"])
            calendar_date = date.fromisoformat(line["calendar_date"])
            effective = date.fromisoformat(line["effective_date"])
            if not 0 < (calendar_date - effective).days <= 4:
                raise ValueError(f"{where}: last old-scale session {effective} is not adjacent")
            if (line["symbol"], calendar_date) in excluded:
                raise ValueError(f"{where}: an operator-listed spin-off, never a split row")
            if not market_unadjusted(line["canonical_vendor"], route_steps, ratio, params.rel_tol):
                raise ValueError(f"{where}: not three-witness evidence under the current APR")
            rows.append(
                {
                    "symbol": line["symbol"],
                    "action_type": "split" if ratio > 1 else "reverse_split",
                    "effective_date": effective,
                    "factor": ratio,
                    "detail": {
                        "calendar": "yahoo",
                        "calendar_date": line["calendar_date"],
                        "calendar_factor": float(line["calendar_factor"]),
                        "canonical_step": float(line["canonical_step"]),
                        "calendar_adjusted_step": float(line["calendar_adjusted_step"]),
                        "canonical_route": {
                            "vendor": line["canonical_vendor"],
                            "kind": line["canonical_kind"],
                        },
                        "route_steps": route_steps,
                        "audit_file": path.name,
                        "audit_sha256": digest,
                        "rule": asdict(params.rule),
                        "rel_tol": params.rel_tol,
                        "route_sessions": params.route_sessions,
                        "todo": 630,
                    },
                }
            )
    return rows


def _with_canonical_closes(conn: Any, rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Each row's detail gains the canonical closes of the last old-scale session and the
    calendar day (read on the writing connection), so the recorded evidence holds the prices it
    judged. Exactly two closes must exist, the first dated the row's effective_date and the second
    the calendar date, and their log step must be the recorded canonical_step: a row dated a
    session off, or a canonical already rescaled, is refused."""
    out = []
    for row in rows:
        where = f"{row['symbol']} {row['effective_date']}"
        calendar_date = date.fromisoformat(row["detail"]["calendar_date"])
        cur = conn.cursor()
        cur.execute(_CANONICAL_CLOSES_SQL, (row["symbol"], row["effective_date"], calendar_date))
        found = [(day, float(close)) for day, close in cur.fetchall()]
        if [day for day, _ in found] != [row["effective_date"], calendar_date]:
            days = [str(day) for day, _ in found]
            raise ValueError(
                f"{where}: canonical closes on {days}, not the effective date and {calendar_date}"
            )
        step = math.log(found[1][1] / found[0][1])
        if abs(step - row["detail"]["canonical_step"]) > _CLOSE_STEP_TOL:
            raise ValueError(
                f"{where}: stored step {step:.6f} is not the recorded {row['detail']['canonical_step']}"
            )
        closes = {str(day): close for day, close in found}
        out.append({**row, "detail": {**row["detail"], "canonical_closes": closes}})
    return out


def check_redate(row: Mapping[str, Any], current: Sequence[Any] | None) -> None:
    """Refuse a redate unless the row it replaces is a current restatement-source split of the
    same symbol, factor and event: a recorded date that is off by sessions (todo 608 item 7) is
    corrected by superseding that row, never by a second row beside it, and a reference row, a
    route correction or a void is not the replaced kind. `current` is its corporate_action_current
    line (symbol, action_type, effective_date, factor, inferred_by) or None when it is not current.
    """
    where = f"{row['symbol']} {row['effective_date']}: superseded {row['supersedes']}"
    if current is None:
        raise ValueError(f"{where} is not a current corporate_action row")
    symbol, kind, effective, factor, inferred_by = current
    if symbol != row["symbol"] or kind != row["action_type"]:
        raise ValueError(f"{where} is a {kind} of {symbol}")
    if inferred_by not in RESTATEMENT_SOURCES:
        raise ValueError(f"{where} was written by {inferred_by}, which a redate never replaces")
    if not math.isclose(factor, row["factor"], rel_tol=1e-9):
        raise ValueError(f"{where} has factor {factor}, not {row['factor']}")
    if abs((effective - row["effective_date"]).days) > SAME_EVENT_DAYS:
        raise ValueError(f"{where} is dated {effective}, outside the same event")


def _decides(
    existing: Sequence[Any],
    named: frozenset[tuple[str, str]],
    route_scoped: bool,
    market_only: bool,
) -> bool:
    """Whether an _EXISTING_SQL row blocks the insert: a route-scoped row is blocked by a row
    naming one of its routes (a row naming none, or others, decides nothing about them); else
    by any row, or by a market split only when market_only."""
    if route_scoped:
        return bool(named & split_row_routes(existing[6]))
    return not market_only or is_market_split(existing[3], operator_rows_file=existing[4])


def _apply_decided(
    settings: Settings,
    build_rows: Callable[[Any], Sequence[dict[str, Any]]],
    *,
    commit: bool,
    insert_sql: str = _INSERT_SQL,
    market_splits_only: bool = False,
    route_scoped: bool = False,
    enrich: Callable[[Any, dict[str, Any], AuditParams], dict[str, Any]] | None = None,
) -> int:
    """One connection, one transaction: build_rows reads what it needs on the same connection,
    every decided row whose event is undecided is inserted, and the transaction rolls back
    unless commit. A row carrying recorded_at passes it as the insert's last parameter.

    market_splits_only (the massive_reference path, lead ruling 2026-11-11): an existing row
    that is no market split (corporate_actions.is_market_split: a todo 592 operator row that
    corrects one incumbent route) decides nothing about the market's split, so it never blocks
    one; any other row, current, superseded or void, still does. A row naming inferred_by
    calendar_market takes that insert and that guard whatever the caller's default. enrich runs
    on a row only after the existing-row guard passed (a re-apply skips before it re-judges).

    route_scoped (--apply-rows, todo 624): a row that corrects named routes decides only those
    routes, so it is blocked only by an existing row naming one of the same routes (current,
    superseded or void), never by an unrelated market split nearby. A calendar_market row keeps
    its own guard."""
    with psycopg.connect(settings.database_url) as conn:
        rows = build_rows(conn)
        # The writer role cannot select config_schema (read_apr joins it), so the parameters an
        # enrich needs are read before the role is set.
        params = _apr(conn) if enrich else None
        cur = conn.cursor()
        cur.execute(f"SET LOCAL ROLE {_WRITER_ROLE}")
        written = 0
        for row in rows:
            day, window = row["effective_date"], SAME_EVENT_DAYS
            cur.execute(_EXISTING_SQL, (row["symbol"], day, window, day, window))
            nearby = cur.fetchall()
            replaced = row.get("supersedes")
            if replaced:
                # Only the massive_reference insert carries a supersedes column.
                if "recorded_at" not in row:
                    raise ValueError(f"{row['symbol']} {day}: supersedes needs a recorded_at row")
                cur.execute(_CURRENT_SQL, (replaced,))
                check_redate(row, cur.fetchone())
            market_row = row.get("inferred_by") == CALENDAR_MARKET_SOURCE
            named = split_row_routes(row["detail"].get("unadjusted_routes"))
            existing = [
                e
                for e in nearby
                if not (replaced and e[5] == replaced)
                and _decides(
                    e, named, route_scoped and not market_row, market_splits_only or market_row
                )
            ]
            if existing:
                print(f"skipped {row['symbol']} {day} x{row['factor']}: decided by {existing}")
                continue
            if enrich and params is not None:
                row = enrich(conn, row, params)
            cur.execute(
                _INSERT_MARKET_SQL if market_row else insert_sql,
                (
                    row["symbol"],
                    row["action_type"],
                    day,
                    row["factor"],
                    json.dumps(row["detail"], sort_keys=True),
                    *((row["recorded_at"], replaced) if "recorded_at" in row else ()),
                ),
            )
            written += 1
        if commit:
            conn.commit()
        else:
            conn.rollback()
    print(f"{'wrote' if commit else 'dry run, would write'} {written} of {len(rows)} decided rows")
    return 0


def apply(settings: Settings, path: Path, *, commit: bool) -> int:
    """One transaction: every confirmed row whose event is undecided; rolled back unless commit."""
    return _apply_decided(settings, lambda conn: confirmed_rows(path, _apr(conn)), commit=commit)


def apply_market(settings: Settings, path: Path, *, commit: bool) -> int:
    """One transaction: every market_unadjusted line whose event is undecided, as calendar_market
    rows (todo 630); an operator route correction nearby never blocks it (market_splits_only).
    Rolled back unless commit; --commit is refused unless the consumers know the code."""
    if commit and not CALENDAR_MARKET_CONSUMERS_READY:
        raise SystemExit(
            "--apply-market --commit is refused: calendar_market is not in SPLIT_SOURCES"
        )
    return _apply_decided(
        settings,
        lambda conn: _with_canonical_closes(conn, market_rows(path, _apr(conn))),
        commit=commit,
        insert_sql=_INSERT_MARKET_SQL,
        market_splits_only=True,
    )


# Unlike --apply's re-judgment, nothing in the file itself proves the named series really carries
# the span: a route named at the wrong vendor (or a date before either vendor's first bar) would
# land cleanly and rescale nothing. Every recorded route must have raw observations on or before
# the effective date, in the series' own session zone.
_ROUTE_SERVED_SQL = """
SELECT EXISTS (
  SELECT 1 FROM ohlcv_raw
  WHERE symbol = %s AND vendor = %s AND kind = %s AND timeframe = '1d'
    AND ("timestamp" AT TIME ZONE %s)::date <= %s
)
"""


def _routes_served(conn: Any, rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """rows, after refusing any recorded route with no raw observations on or before its row's
    effective date (a silent no-op row would leave the span unadjusted)."""
    with conn.cursor() as cur:
        for row in rows:
            for route in row["detail"].get("unadjusted_routes", ()):
                cur.execute(
                    _ROUTE_SERVED_SQL,
                    (
                        row["symbol"],
                        route["vendor"],
                        route["kind"],
                        RAW_DAILY_SESSION_ZONE[(route["vendor"], route["kind"])],
                        row["effective_date"],
                    ),
                )
                if cur.fetchone() != (True,):
                    raise ValueError(
                        f"{row['symbol']} {row['effective_date']}: no raw 1d observations of "
                        f"{route['vendor']}/{route['kind']} on or before it"
                    )
    return rows


_NEXT_CANONICAL_SQL = """
SELECT ("timestamp" AT TIME ZONE 'UTC')::date, close FROM market_data_ohlcv
WHERE symbol = %s AND timeframe = '1d' AND volume > 0
  AND ("timestamp" AT TIME ZONE 'UTC')::date BETWEEN %s::date AND %s::date + 4
ORDER BY "timestamp" LIMIT 2
"""


def _judge_massive_row(conn: Any, row: dict[str, Any], params: AuditParams) -> dict[str, Any]:
    """A Massive-route operator row (todo 633), re-judged on the writing connection: its factor
    is a recognised split ratio (a combined factor never is), Massive served the span, and
    canonical's stored step across the date, less the recorded real move, is the unadjusted
    -log(ratio). A canonical already rescaled, or a wrong factor, fails the last check, so the
    row never double scales."""
    where = f"{row['symbol']} {row['effective_date']}"
    ratio = recognised_split_ratio(row["factor"], params.rule)
    if ratio is None or not math.isclose(ratio, row["factor"], rel_tol=1e-6):
        raise ValueError(f"{where}: factor {row['factor']} is not a recognised split ratio")
    day = row["effective_date"]
    with conn.cursor() as cur:
        zone = RAW_DAILY_SESSION_ZONE[(VENDOR_MASSIVE, "sip_flat")]
        cur.execute(_ROUTE_SERVED_SQL, (row["symbol"], VENDOR_MASSIVE, "sip_flat", zone, day))
        if cur.fetchone() != (True,):
            raise ValueError(f"{where}: no raw 1d observations of {MASSIVE_ROUTE} on or before it")
        cur.execute(_NEXT_CANONICAL_SQL, (row["symbol"], day, day))
        found = [(d, float(close)) for d, close in cur.fetchall()]
    if len(found) != 2 or found[0][0] != day:
        raise ValueError(f"{where}: canonical 1d closes {found} do not start on the effective date")
    step = math.log(found[1][1] / found[0][1])
    excess = step - row["detail"]["calendar_adjusted_step"]
    reading = scale_step(excess, ratio, params.rel_tol)
    if reading != "unadjusted":
        raise ValueError(
            f"{where}: canonical step {step:.6f} less the real move leaves {excess:.6f}, "
            f"which reads {reading} against ratio {ratio}"
        )
    detail = {
        **row["detail"],
        "canonical_step": step,
        "canonical_closes": {str(d): close for d, close in found},
        "rule": asdict(params.rule),
        "rel_tol": params.rel_tol,
    }
    return {**row, "factor": ratio, "detail": detail}


def _enrich_operator_row(conn: Any, row: dict[str, Any], params: AuditParams) -> dict[str, Any]:
    return (
        _judge_massive_row(conn, row, params)
        if row.get("inferred_by") == CALENDAR_MARKET_SOURCE
        else row
    )


def apply_rows(settings: Settings, path: Path, *, commit: bool) -> int:
    """One transaction: the operator rows file's rows whose event is undecided (todo 592),
    every recorded route checked to carry the span; rolled back unless commit. Massive-route
    lines are calendar_market rows (todo 633), re-judged after the existing-row guard."""

    def build(conn: Any) -> list[dict[str, Any]]:
        rows = operator_rows(path)
        market = any(r.get("inferred_by") == CALENDAR_MARKET_SOURCE for r in rows)
        if commit and market and not CALENDAR_MARKET_CONSUMERS_READY:
            raise SystemExit(
                "--apply-rows --commit is refused: calendar_market is not in SPLIT_SOURCES"
            )
        return _routes_served(conn, rows)

    return _apply_decided(
        settings, build, commit=commit, route_scoped=True, enrich=_enrich_operator_row
    )


# The proposed rows file's columns (todo 600), owned here so the audit that writes the file and
# this writer that reads it never drift; the optional ones may be empty (a v3-only event has no
# bulk ticker or adjustment type, and guard_skip is informational).
PROPOSED_COLUMNS = (
    "symbol",
    "action_type",
    "effective_date",
    "factor",
    "recorded_at",
    "event_id",
    "execution_date",
    "bulk_ticker",
    "v3_ticker",
    "adjustment_type",
    "families",
    "attribution",
    "reference_raw_ids",
    "tape",
    "tape_level_step",
    "status",
    "guard_skip",
)
_PROPOSED_OPTIONAL = frozenset({"bulk_ticker", "v3_ticker", "adjustment_type", "guard_skip"})
MASSIVE_ROWS_COLUMNS = tuple(c for c in PROPOSED_COLUMNS if c not in _PROPOSED_OPTIONAL)


def massive_rows(
    path: Path,
    rule: SplitRatioRule,
    excluded: Collection[tuple[str, date]] | None = None,
    witnessed: Mapping[tuple[str, date], float] | None = None,
    reverse_residual_ratio: float | None = None,
    issuer: Mapping[tuple[str, date], str] | None = None,
    min_ratio: float | None = None,
) -> list[dict[str, Any]]:
    """The proposed rows file of ops_massive_split_audit.py as corporate_action rows (todo 600).

    Each line is re-judged: status proposed and the tape reading tape_step (the audit's gate), a
    factor that is a recognised split ratio under the current APR (a spin-off adjustment or a
    stock dividend the vendor serves as a split never lands), the action type its orientation,
    the effective date before the execution date, a timezone-aware recorded_at, and at least one
    cited reference page, and no operator-listed spin-off within SAME_EVENT_DAYS of the execution
    date (the vendor serves SNX's 2020-12-01 Concentrix spin-off as a 2:1 split; a spin-off is a
    distribution, never a split row). A `yahoo_witness` line (ops_split_record_gap, todo 781) may
    carry any ratio, but only one the witnessed list names for that symbol and execution date. A
    `tape_vendor` line is a reverse split (no distribution raises a price) whose step, after the
    factor, is within `reverse_residual_ratio`.
    One row per (symbol, effective date). detail carries the
    event, its witnesses, and the file's sha256. Every rejection names its line."""
    digest = file_sha256(path)
    if excluded is None:
        excluded = operator_list(SPIN_OFF_EXCLUSIONS)
    if witnessed is None:
        witnessed = witnessed_splits(WITNESSED_SPLITS)
    if issuer is None:
        issuer = issuer_declarations(WITNESSED_SPLITS)
    rows: list[dict[str, Any]] = []
    decided: set[tuple[str, date]] = set()
    with path.open() as fh:
        for line in csv.DictReader(fh):
            declared = (line.get("tape") or "") == "issuer_witness"  # reads no close
            empty = [
                c
                for c in MASSIVE_ROWS_COLUMNS
                if not (line.get(c) or "").strip() and not (declared and c == "tape_level_step")
            ]
            if empty:
                raise ValueError(f"{path.name}: {empty} missing on a line")
            symbol, day = line["symbol"].strip(), date.fromisoformat(line["effective_date"])
            where = f"{symbol} {day}"
            # tape_step: the audit's level-over-spans reading; level_step: the step at the
            # execution date itself (ops_split_record_gap, todo 781).
            if line["status"] != "proposed" or line["tape"] not in (
                "tape_step",
                "level_step",
                "yahoo_witness",
                "issuer_witness",
                "tape_vendor",
            ):
                raise ValueError(f"{where}: {line['status']}/{line['tape']} is not a proposed row")
            factor = float(line["factor"])
            execution = date.fromisoformat(line["execution_date"])
            if declared:
                if (symbol, execution) not in issuer:
                    raise ValueError(f"{where}: no issuer declaration on the witnessed list")
                if min_ratio is None or max(factor, 1.0 / factor) >= min_ratio:
                    raise ValueError(f"{where}: the tape can see x{factor}, read it instead")
                if day != split_gap.last_session_before(execution):
                    raise ValueError(f"{where}: {day} is not the session before {execution}")
            if line["tape"] in ("yahoo_witness", "issuer_witness"):
                seen = witnessed.get((symbol, execution))
                if seen is None or not math.isclose(seen, factor, rel_tol=_WITNESS_FACTOR_TOL):
                    raise ValueError(f"{where}: factor {factor!r} is not witnessed ({seen!r})")
                ratio = factor
            elif line["tape"] == "tape_vendor":
                residual = float(line["tape_level_step"]) + math.log(factor) if factor > 0 else 0.0
                if not (
                    reverse_residual_ratio is not None
                    and 0 < factor < 1
                    and within_residual(residual, reverse_residual_ratio)
                ):
                    raise ValueError(f"{where}: factor {factor!r} residual {residual:.3f} is not")
                ratio = factor
            else:
                ratio = recognised_split_ratio(factor, rule) if math.isfinite(factor) else None
                if ratio is None or not math.isclose(ratio, factor, rel_tol=1e-9):
                    raise ValueError(f"{where}: factor {factor!r} is no recognised split ratio")
            kind = "split" if factor > 1 else "reverse_split"
            if line["action_type"] != kind:
                raise ValueError(f"{where}: {line['action_type']} for factor {factor}")
            if not day < execution:
                raise ValueError(f"{where}: effective date not before execution {execution}")
            if listed_spin_off(symbol, execution, excluded):
                raise ValueError(f"{where}: an operator-listed spin-off, never a split row")
            replaced = (line.get("supersedes") or "").strip() or None
            if replaced is not None:
                try:
                    UUID(replaced)
                except ValueError:
                    raise ValueError(f"{where}: supersedes {replaced!r} is badly formed") from None
            recorded_at = datetime.fromisoformat(line["recorded_at"])
            if recorded_at.tzinfo is None:
                raise ValueError(f"{where}: recorded_at {line['recorded_at']!r} has no zone")
            if (symbol, day) in decided:
                raise ValueError(f"{where}: proposed twice in {path.name}")
            decided.add((symbol, day))
            rows.append(
                {
                    "symbol": symbol,
                    "action_type": kind,
                    "effective_date": day,
                    "factor": ratio,
                    "recorded_at": recorded_at,
                    "supersedes": replaced,
                    "detail": {
                        "event_id": line["event_id"],
                        "execution_date": execution.isoformat(),
                        "attribution": line["attribution"],
                        "bulk_ticker": line.get("bulk_ticker") or None,
                        "v3_ticker": line.get("v3_ticker") or None,
                        "adjustment_type": line.get("adjustment_type") or None,
                        "families": line["families"].split(","),
                        "reference_raw_ids": line["reference_raw_ids"].split(";"),
                        "tape": line["tape"],
                        "tape_level_step": (None if declared else float(line["tape_level_step"])),
                        **({"witness_evidence": issuer[symbol, execution]} if declared else {}),
                        # Not rows_file: that key marks a todo 592 operator row.
                        "proposed_file": path.name,
                        "proposed_sha256": digest,
                        "todo": 600,
                    },
                }
            )
    return rows


def listed_spin_off(symbol: str, day: date, excluded: Collection[tuple[str, date]]) -> bool:
    """Whether the operator's spin-off list names the symbol within SAME_EVENT_DAYS of the day."""
    return any(
        s == symbol and abs((listed - day).days) <= SAME_EVENT_DAYS for s, listed in excluded
    )


def _references_served(conn: Any, rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """rows, after refusing any row whose cited Massive splits pages are not all stored, or whose
    recorded_at is not the latest serve time among them (lineage: the row traces to its pages)."""
    cited = sorted({i for row in rows for i in row["detail"]["reference_raw_ids"]})
    with conn.cursor() as cur:
        cur.execute(_REFERENCE_SERVED_SQL, (list(MASSIVE_SPLITS_ENDPOINTS), cited))
        served = dict(cur.fetchall())
    for row in rows:
        ids = row["detail"]["reference_raw_ids"]
        missing = [i for i in ids if i not in served]
        if missing:
            raise ValueError(f"{row['symbol']} {row['effective_date']}: pages {missing} not stored")
        if max(served[i] for i in ids) != row["recorded_at"]:
            raise ValueError(
                f"{row['symbol']} {row['effective_date']}: recorded_at {row['recorded_at']} is "
                "not the cited pages' serve time"
            )
    return rows


def _residual_ratio(conn: Any) -> float | None:
    """None before migration 680: massive_rows then refuses every tape_vendor line."""
    with conn.cursor() as cur:
        value = read_apr(cur, patterns=[_REVERSE_RESIDUAL_KEY]).get(_REVERSE_RESIDUAL_KEY)
    return None if value is None else float(value)


def _min_level_ratio(conn: Any) -> float | None:
    """None before migration 680: massive_rows then refuses every issuer_witness line."""
    key = APR_PREFIX + "min_ratio"
    with conn.cursor() as cur:
        value = read_apr(cur, patterns=[key]).get(key)
    return None if value is None else float(value)


def apply_massive(settings: Settings, path: Path, *, commit: bool) -> int:
    """One transaction: the proposed Massive rows whose event is undecided (todo 600), each
    re-judged and its pages checked; rolled back unless commit, and commit refused until the
    consumers read massive_reference (MASSIVE_REFERENCE_CONSUMERS_READY)."""
    if commit and not MASSIVE_REFERENCE_CONSUMERS_READY:
        raise SystemExit(
            "--apply-massive --commit is refused: massive_reference is not in "
            "corporate_actions.SPLIT_SOURCES, so its consumers would not read it; dry run only"
        )
    return _apply_decided(
        settings,
        lambda conn: _references_served(
            conn,
            massive_rows(
                path,
                _apr(conn).rule,
                reverse_residual_ratio=_residual_ratio(conn),
                min_ratio=_min_level_ratio(conn),
            ),
        ),
        commit=commit,
        insert_sql=_INSERT_MASSIVE_SQL,
        market_splits_only=True,
    )


# --correct-massive (todo 646): a wrongly dated or sized market split row is replaced, never beside
# a second row. The replacement supersedes the old row (the current view hides it; the unique
# supersedes index allows one superseder, so a separate void row cannot also name it) and keeps
# the old row's source and recorded_at, so a derivation horizon between the two sees one row.
CORRECTABLE_SOURCES = frozenset({MASSIVE_REFERENCE_SOURCE, CALENDAR_MARKET_SOURCE})
MAX_CORRECTIONS = 50
CORRECTIONS_COLUMNS = ("old_action_id", "new_effective_date", "new_factor", "reason")
EVIDENCE_COLUMNS = (
    "symbol",
    "old_action_id",
    "old_effective_date",
    "old_factor",
    "new_effective_date",
    "new_factor",
    "new_action_id",
    "reason",
)
YAHOO_WITNESS_CSV = project_root / "logs/split_audit_646/2026-11-10/yahoo_witness_3026.csv"
CORRECTIONS_EVIDENCE_CSV = project_root / "logs/split_audit_646/2026-11-10/corrections_batch.csv"
_OLD_ROW_SQL = """
SELECT action_id::text, symbol, effective_date, factor, inferred_by, recorded_at,
       detail ? 'unadjusted_routes', detail ? 'rows_file', detail::text
FROM corporate_action_current WHERE action_id = %s::uuid
"""
_NEIGHBOUR_SQL = """
SELECT action_id::text, action_type, effective_date, factor FROM corporate_action
WHERE symbol = %s AND action_id <> %s::uuid AND effective_date BETWEEN %s::date - %s AND %s::date + %s
"""
# A redate's neighbours: the current market rows only. A route correction is another fact and stays.
_REDATE_NEIGHBOUR_SQL = """
SELECT action_id::text, action_type, effective_date, factor FROM corporate_action_current
WHERE symbol = %s AND action_id <> %s::uuid AND effective_date BETWEEN %s::date - %s AND %s::date + %s
  AND NOT (detail ? 'unadjusted_routes' OR (inferred_by = 'calendar_audit' AND detail ? 'rows_file'))
"""
_INSERT_CORRECTION_SQL = """
INSERT INTO corporate_action
    (symbol, action_type, effective_date, factor, inferred_by, evidence_request_ids, detail,
     recorded_at, supersedes)
VALUES (%s, %s, %s, %s, %s, '{}'::uuid[], %s::jsonb, %s, %s::uuid)
RETURNING action_id::text
"""


def correction_lines(path: Path, rule: SplitRatioRule) -> list[dict[str, Any]]:
    """The corrections file's lines, validated: every column filled, a well-formed old id named
    once, a recognised new factor, at most MAX_CORRECTIONS lines. Every rejection names its line."""
    with path.open() as fh:
        lines = list(csv.DictReader(fh))
    if len(lines) > MAX_CORRECTIONS:
        raise ValueError(f"{path.name}: {len(lines)} lines, over the {MAX_CORRECTIONS} cap")
    out: list[dict[str, Any]] = []
    for number, line in enumerate(lines, start=2):
        empty = [c for c in CORRECTIONS_COLUMNS if not (line.get(c) or "").strip()]
        if empty:
            raise ValueError(f"{path.name} line {number}: {empty} missing")
        old_id = line["old_action_id"].strip()
        try:
            UUID(old_id)
        except ValueError:
            raise ValueError(f"{path.name} line {number}: old_action_id {old_id!r}") from None
        if any(o["old_action_id"] == old_id for o in out):
            raise ValueError(f"{path.name} line {number}: {old_id} corrected twice")
        factor = float(line["new_factor"])
        ratio = recognised_split_ratio(factor, rule) if math.isfinite(factor) else None
        if ratio is None or not math.isclose(ratio, factor, rel_tol=1e-9):
            raise ValueError(f"{path.name} line {number}: factor {factor!r} is no recognised ratio")
        out.append(
            {
                "old_action_id": old_id,
                "new_effective_date": date.fromisoformat(line["new_effective_date"]),
                "new_factor": ratio,
                "reason": line["reason"].strip(),
                "vendor_ex_date": (
                    date.fromisoformat(line["vendor_ex_date"].strip())
                    if (line.get("vendor_ex_date") or "").strip()
                    else None
                ),
            }
        )
    return out


def yahoo_witness_lines(path: Path) -> dict[tuple[str, date], dict[str, str]]:
    """The Yahoo witness CSV by (symbol, recorded effective date)."""
    out: dict[tuple[str, date], dict[str, str]] = {}
    with path.open() as fh:
        for r in csv.DictReader(fh):
            key = (r["symbol"], date.fromisoformat(r["effective_date"]))
            if key in out:
                raise ValueError(f"{path.name}: {key} listed twice")
            out[key] = r
    return out


def judge_correction(
    old: Mapping[str, Any],
    new_day: date,
    new_factor: float,
    witness: Mapping[tuple[str, date], Mapping[str, str]],
    tape: Sequence[tuple[date, float]],
    params: AuditParams,
) -> dict[str, Any]:
    """The evidence of one correction, or ValueError naming the refusal (no override).

    Yahoo: the witness line of the old row reads a split whose ratio matches new_factor (the
    split-ratio tolerance) and whose ex-date is the first Massive session after new_day (the
    effective date is the last day on the old scale). Tape: Massive's raw 1d (not canonical)
    steps across new_day by -log(new_factor) within threshold.split_continuity.rel_tol, and fits
    that ratio strictly better than the old row fits its own date and factor on the same tape,
    so the loose tolerance cannot pass a row no better than the one it replaces. Pure."""
    where = f"{old['symbol']} {old['effective_date']} x{old['factor']}"
    if (new_day, new_factor) == (old["effective_date"], old["factor"]):
        raise ValueError(f"{where}: the correction changes nothing")
    if abs((new_day - old["effective_date"]).days) > SAME_EVENT_DAYS:
        raise ValueError(f"{where}: {new_day} is outside the same event")
    line = witness.get((old["symbol"], old["effective_date"]))
    if line is None or not math.isclose(float(line["factor"]), old["factor"], rel_tol=1e-9):
        raise ValueError(f"{where}: no Yahoo witness line of this row")
    if not line.get("yahoo_ratio") or not line.get("yahoo_date"):
        raise ValueError(f"{where}: the witness line carries no Yahoo split ({line['verdict']})")
    yahoo_ratio, yahoo_day = float(line["yahoo_ratio"]), date.fromisoformat(line["yahoo_date"])
    if not math.isclose(yahoo_ratio, new_factor, rel_tol=params.rule.rel_tol):
        raise ValueError(f"{where}: Yahoo ratio {yahoo_ratio} is not the new factor {new_factor}")
    days = [d for d, _c in tape]

    def step_at(day: date) -> tuple[float, date] | None:
        bracket = _bracket(days, day + timedelta(days=1))
        if bracket is None:
            return None
        before, after = bracket
        return math.log(tape[after][1] / tape[before][1]), days[after]

    measured = step_at(new_day)
    if measured is None:
        raise ValueError(f"{where}: Massive raw 1d does not bracket {new_day}")
    step, first_new = measured
    if yahoo_day != first_new:
        raise ValueError(f"{where}: Yahoo ex-date {yahoo_day} is not the tape's {first_new}")
    if scale_step(step, new_factor, params.rel_tol) != "unadjusted":
        raise ValueError(f"{where}: tape step {step:.6f} does not read an unadjusted {new_factor}")
    new_misfit = abs(step + math.log(new_factor))
    old_read = step_at(old["effective_date"])
    old_misfit = None if old_read is None else abs(old_read[0] + math.log(old["factor"]))
    if old_misfit is None:
        raise ValueError(f"{where}: Massive raw 1d does not bracket the old date, no comparison")
    if new_misfit >= old_misfit:
        raise ValueError(
            f"{where}: misfit {new_misfit:.4f} is no better than the old row's {old_misfit:.4f}"
        )
    return {
        "yahoo_ratio": yahoo_ratio,
        "yahoo_ex_date": yahoo_day.isoformat(),
        "tape_step": step,
        "tape_first_new_session": first_new.isoformat(),
        "tape_misfit": new_misfit,
        "old_row_tape_misfit": old_misfit,
    }


def judge_redate(
    old: Mapping[str, Any],
    new_day: date,
    new_factor: float,
    ex_date: date,
    listed: Collection[tuple[date, float]],
    tape: Sequence[tuple[date, float]],
    gap: GapParams,
) -> dict[str, Any]:
    """The evidence of a redate that carries the superseded row's witness (lead ruling
    2026-12-26), or ValueError. The factor is unchanged and only the date moves; the vendor lists
    (ex_date, factor) for the name; new_day is the session before ex_date; and Massive's raw 1d
    steps across new_day by the factor, where the level test can see so small a ratio. Pure."""
    where = f"{old['symbol']} {old['effective_date']} x{old['factor']}"
    if not math.isclose(new_factor, old["factor"], rel_tol=1e-9):
        raise ValueError(f"{where}: a redate keeps the factor, {new_factor} is another")
    if new_day == old["effective_date"]:
        raise ValueError(f"{where}: the correction changes nothing")
    if abs((new_day - old["effective_date"]).days) > SAME_EVENT_DAYS:
        raise ValueError(f"{where}: {new_day} is outside the same event")
    if not any(day == ex_date and math.isclose(f, new_factor, rel_tol=1e-6) for day, f in listed):
        raise ValueError(f"{where}: the splits list does not list x{new_factor} on {ex_date}")
    if new_day != split_gap.last_session_before(ex_date):
        raise ValueError(f"{where}: {new_day} is not the session before {ex_date}")
    bracket = _bracket([d for d, _c in tape], new_day + timedelta(days=1))
    sides = (None, None) if bracket is None else (tape[bracket[0]], tape[bracket[1]])
    verdict = classify_step(new_factor, *sides, gap)
    if verdict == "no_bar":
        raise ValueError(f"{where}: Massive raw 1d does not bracket {new_day}")
    if verdict == "no_step":
        raise ValueError(f"{where}: the tape does not read an unadjusted {new_factor}")
    return {"vendor_ex_date": ex_date.isoformat(), "tape_level_test": verdict}


def _correct_one(
    conn: Any,
    line: Mapping[str, Any],
    witness: Mapping[tuple[str, date], Mapping[str, str]],
    params: AuditParams,
    provenance: Mapping[str, Any],
    listed: Mapping[str, Collection[tuple[date, float]]],
    gap: GapParams | None,
    *,
    commit: bool,
) -> dict[str, Any]:
    """One row's transaction: judge, then insert the superseding row; rolled back unless commit."""
    with conn.transaction(force_rollback=not commit):
        cur = conn.cursor()
        cur.execute(_OLD_ROW_SQL, (line["old_action_id"],))
        found = cur.fetchone()
        if found is None:
            raise ValueError(f"{line['old_action_id']}: not a current corporate_action row")
        (
            action_id,
            symbol,
            old_day,
            old_factor,
            source,
            recorded_at,
            routes,
            rows_file,
            old_detail,
        ) = found
        if source not in CORRECTABLE_SOURCES:
            raise ValueError(f"{symbol} {action_id}: {source} rows are never corrected here")
        # A redate takes a market row written from a rows file too (VIXM, SNDK, SITM were).
        scoped = routes or (
            not is_market_split(source, operator_rows_file=rows_file)
            if line["vendor_ex_date"]
            else rows_file
        )
        if scoped:
            raise ValueError(f"{symbol} {action_id}: a route-scoped row is never corrected here")
        old = {"symbol": symbol, "effective_date": old_day, "factor": old_factor}
        new_day, factor = line["new_effective_date"], line["new_factor"]
        tape = [(d, float(c)) for d, c in conn.execute(_MASSIVE_RAW_SQL, (symbol,))]
        ex_date = line["vendor_ex_date"]
        if ex_date is None:
            evidence = judge_correction(old, new_day, factor, witness, tape, params)
        else:
            evidence = judge_redate(
                old, new_day, factor, ex_date, listed.get(symbol, ()), tape, gap
            )
            evidence["carried_witness"] = json.loads(old_detail)
        cur.execute(
            _NEIGHBOUR_SQL if ex_date is None else _REDATE_NEIGHBOUR_SQL,
            (symbol, action_id, new_day, SAME_EVENT_DAYS, new_day, SAME_EVENT_DAYS),
        )
        if neighbours := cur.fetchall():
            raise ValueError(
                f"{symbol} {new_day}: another row of the event or its neighbours: {neighbours}"
            )
        cur.execute(f"SET LOCAL ROLE {_WRITER_ROLE}")
        detail = {
            **evidence,
            **provenance,
            "reason": line["reason"],
            "corrects": {
                "action_id": action_id,
                "effective_date": str(old_day),
                "factor": old_factor,
            },
            "recorded_at_note": "kept from the corrected row, so a derivation horizon sees one row",
            "todo": 646,
        }
        cur.execute(
            _INSERT_CORRECTION_SQL,
            (
                symbol,
                "split" if factor > 1 else "reverse_split",
                new_day,
                factor,
                source,
                json.dumps(detail, sort_keys=True),
                recorded_at,
                action_id,
            ),
        )
        (new_id,) = cur.fetchone()
    return {
        "symbol": symbol,
        "old_action_id": action_id,
        "old_effective_date": old_day,
        "old_factor": old_factor,
        "new_effective_date": new_day,
        "new_factor": factor,
        "new_action_id": new_id,
        "reason": line["reason"],
    }


def correct_massive(
    settings: Settings,
    path: Path,
    *,
    commit: bool,
    witness_path: Path = YAHOO_WITNESS_CSV,
    evidence_path: Path = CORRECTIONS_EVIDENCE_CSV,
) -> int:
    """Replace wrongly dated or sized massive_reference and calendar_market rows (todo 646), one
    transaction per row, each judged against the Yahoo witness and Massive's raw tape. A refused
    line prints its refusal and the exit code is 1; the others still land. The evidence CSV is
    written when a row landed. Dry run (rolled back) unless commit."""
    if commit and not (MASSIVE_REFERENCE_CONSUMERS_READY and CALENDAR_MARKET_CONSUMERS_READY):
        raise SystemExit(
            "--correct-massive --commit is refused: the consumers do not read both sources"
        )
    provenance = {"corrections_file": path.name, "corrections_sha256": file_sha256(path)}
    landed: list[dict[str, Any]] = []
    refused = 0
    with psycopg.connect(settings.database_url) as conn:
        params = _apr(conn)
        lines = correction_lines(path, params.rule)
        gap = None
        if any(line["vendor_ex_date"] for line in lines):
            keys = [APR_PREFIX + f.name for f in fields(GapParams)]
            with conn.cursor() as cur:
                gap = params_from_apr(read_apr(cur, keys))
        conn.commit()
        # Autocommit, so each row's conn.transaction() is a real transaction (not a savepoint
        # inside one open since the APR read) and SET LOCAL ROLE ends with it.
        conn.autocommit = True
        witness: dict[tuple[str, date], dict[str, str]] = {}
        if any(line["vendor_ex_date"] is None for line in lines):
            witness = yahoo_witness_lines(witness_path)
            provenance |= {
                "witness_file": witness_path.name,
                "witness_sha256": file_sha256(witness_path),
            }
        listed: dict[str, set[tuple[date, float]]] = {}
        if any(line["vendor_ex_date"] for line in lines):
            root = project_root / "data" / "massive" / "reference"
            since = min(line["new_effective_date"] for line in lines)
            for row in split_gap.captured_splits(root, since):  # tickers of the names redated
                factor = float(row["split_to"]) / float(row["split_from"])
                day = date.fromisoformat(row["execution_date"])
                listed.setdefault(row["ticker"], set()).add((day, factor))
        for line in lines:
            try:
                done = _correct_one(
                    conn, line, witness, params, provenance, listed, gap, commit=commit
                )
            except ValueError as error:
                refused += 1
                print(f"refused {line['old_action_id']}: {error}")
                continue
            landed.append(done)
            print(
                f"{'wrote' if commit else 'dry run, would write'} {done['symbol']} "
                f"{done['old_effective_date']} x{done['old_factor']} -> "
                f"{done['new_effective_date']} x{done['new_factor']}"
            )
    if commit and landed:
        with evidence_path.open("w", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=EVIDENCE_COLUMNS)
            writer.writeheader()
            writer.writerows(landed)
    print(f"{len(landed)} corrected, {refused} refused")
    return 1 if refused else 0


# The loud flag of every calendar split left unconfirmed (lead ruling 2026-11-04): its first
# new-scale canonical bar is quarantined (the rule is in threshold.bar_scrub.quarantine_rules,
# migration 571), so no one-day fabricated return reaches research. Multi-day returns and rolling
# kernels still span the break: open item on todo 587's review list.
UNCONFIRMED_RULE = "unconfirmed_split"
# The operator's listed bad bars (operator_bad_bars.csv) are quarantined in the same step.
BAD_BAR_RULE = "operator_bad_bar"
UNCONFIRMED_RULE_VERSION = "split-calendar-audit"
_UNCONFIRMED_VERDICTS = frozenset(
    {"excluded_spin_off", "route_conflict", "conflict", "market_unadjusted"}
)
_UNCONFIRMED_FIELDS = ("open", "high", "low", "close")
_FIRST_NEW_SCALE_SQL = """
SELECT min("timestamp") FROM market_data_ohlcv
WHERE symbol = $1 AND timeframe = '1d' AND volume > 0
  AND "timestamp" >= (($2::date + 1)::timestamp AT TIME ZONE 'UTC')
  AND "timestamp" < (($3::date + $4::int + 1)::timestamp AT TIME ZONE 'UTC')
"""
# A market split already recorded near a candidate decides it (the quarantine is the stopgap for the
# undecided): corporate_actions.is_market_split reads the row's meaning.
_RECORDED_MARKET_SPLIT_SQL = """
SELECT inferred_by, detail ? 'rows_file' AS rows_file FROM corporate_action_current
WHERE symbol = $1 AND action_type IN ('split', 'reverse_split')
  AND effective_date BETWEEN $2::date - $3::int AND $2::date + $3::int
"""
_FLAGGED_SQL = "SELECT DISTINCT symbol FROM bar_quality_flag WHERE timeframe = '1d' AND rule = $1"
# A listed bar canonical no longer holds (the step 7 rebuild selects Massive from 2003-09-10, so an
# IBKR-only bar of a name Massive starts later is absent) is moot, not mistyped, when raw has the date
# and the day precedes the name's first canonical bar; a date inside a canonical gap still raises.
_RAW_BAR_SQL = """
SELECT 1 FROM ohlcv_raw
WHERE symbol = $1 AND timeframe = '1d'
  AND ("timestamp" = ($2::date::timestamp AT TIME ZONE 'UTC')
       OR ("timestamp" AT TIME ZONE 'America/New_York')::date = $2::date)
LIMIT 1
"""
_FIRST_CANONICAL_SQL = """
SELECT min("timestamp") FROM market_data_ohlcv WHERE symbol = $1 AND timeframe = '1d'
"""
_BAR_SQL = """
SELECT "timestamp" FROM market_data_ohlcv
WHERE symbol = $1 AND timeframe = '1d' AND "timestamp" = ($2::date::timestamp AT TIME ZONE 'UTC')
"""


def unconfirmed_candidates(
    path: Path, bad_bars: Collection[tuple[str, date]] | None = None
) -> list[dict[str, Any]]:
    """The audit CSV's measured split candidates left without a row (the review list): an
    excluded spin-off, a series conflict, or a price step at a different ratio. A conflict whose
    step bracket (effective_date to the calendar date) holds an operator-listed bad bar is that
    bar, not an unconfirmed split, and is left out. Each carries what the flag records."""
    digest = file_sha256(path)
    if bad_bars is None:
        bad_bars = operator_list(OPERATOR_BAD_BARS)

    def is_bad_bar(line: dict[str, str]) -> bool:
        lo, hi = (date.fromisoformat(line[k]) for k in ("effective_date", "calendar_date"))
        return line["verdict"] == "conflict" and any(
            symbol == line["symbol"] and lo <= day <= hi for symbol, day in bad_bars
        )

    with path.open() as fh:
        return [
            {
                "symbol": line["symbol"],
                "effective_date": date.fromisoformat(line["effective_date"]),
                "detail": {
                    "calendar_date": line["calendar_date"],
                    "calendar_factor": float(line["calendar_factor"]),
                    "verdict": line["verdict"],
                    "canonical_step": float(line["canonical_step"]),
                    "audit_file": path.name,
                    "audit_sha256": digest,
                    "todo": 587,
                },
            }
            for line in csv.DictReader(fh)
            if line["verdict"] in _UNCONFIRMED_VERDICTS and not is_bad_bar(line)
        ]


MOOT_ABSENT = "in neither canonical nor raw"
MOOT_RAW_ONLY = "raw only before the canonical series"
MOOT_COLUMNS = ("symbol", "date", "reason")


async def quarantine_unconfirmed(
    conn: Any, path: Path, *, commit: bool, moot_out: Path | None = None
) -> int:
    """One transaction, one scrub batch, through bar_scrub.write_flags; rolled back unless commit:
    - unconfirmed_split on the first traded canonical bar after each unconfirmed candidate's
      effective_date (the raw table, so a re-run finds the same bar once it is quarantined);
    - operator_bad_bar on every bar of operator_bad_bars.csv.
    Each rule is this tool's alone, so it is replaced globally (a name flagged today but absent
    from the files is cleared) and a re-run writes the same rows. Refuses unless both rules
    quarantine (APR list). A listed bad bar with no canonical bar is moot, never flagged and never
    silent: each such line is printed with its reason and written to `moot_out` (a typo in a new
    line shows up there). Moot is "in neither canonical nor raw" (a reused ticker's old history)
    or "raw only before the canonical series"; a bar raw holds inside the canonical series with
    no canonical bar conflicts with what is stored and raises. A candidate with no canonical bar
    within SAME_EVENT_DAYS of its calendar date is counted as moot."""
    from services.bar_derivation_batch import close_batch, open_batch
    from services.bar_scrub import FlagRow, write_flags

    rules = await read_apr_value_async(conn, "threshold.bar_scrub.quarantine_rules", [])
    for rule in (UNCONFIRMED_RULE, BAD_BAR_RULE):
        if rule not in rules:
            raise ValueError(f"{rule!r} is not in threshold.bar_scrub.quarantine_rules")
    tx = conn.transaction()
    await tx.start()
    try:
        flags: dict[tuple[str, str], list[FlagRow]] = {}
        for rule in (UNCONFIRMED_RULE, BAD_BAR_RULE):
            for r in await conn.fetch(_FLAGGED_SQL, rule):
                flags[(rule, r["symbol"])] = []

        def add(rule: str, symbol: str, stamp: Any, detail: dict[str, Any]) -> None:
            flags.setdefault((rule, symbol), []).append(
                FlagRow(stamp, rule, UNCONFIRMED_RULE_VERSION, _UNCONFIRMED_FIELDS, True, detail)
            )

        moot_candidates = 0
        for c in unconfirmed_candidates(path):
            recorded = await conn.fetch(
                _RECORDED_MARKET_SPLIT_SQL, c["symbol"], c["effective_date"], SAME_EVENT_DAYS
            )
            if any(
                is_market_split(r["inferred_by"], operator_rows_file=r["rows_file"])
                for r in recorded
            ):
                continue  # a recorded market split decides the event
            stamp = await conn.fetchval(
                _FIRST_NEW_SCALE_SQL,
                c["symbol"],
                c["effective_date"],
                date.fromisoformat(c["detail"]["calendar_date"]),
                SAME_EVENT_DAYS,
            )
            if stamp is None:
                moot_candidates += 1  # series starts after the event's window
                continue
            add(UNCONFIRMED_RULE, c["symbol"], stamp, c["detail"])
        moot: list[tuple[str, date, str]] = []
        for (symbol, day), reason in sorted(operator_list(OPERATOR_BAD_BARS).items()):
            stamp = await conn.fetchval(_BAR_SQL, symbol, day)
            if stamp is not None:
                add(BAD_BAR_RULE, symbol, stamp, {"reason": reason, "list": OPERATOR_BAD_BARS.name})
            elif await conn.fetchval(_RAW_BAR_SQL, symbol, day) is None:
                moot.append((symbol, day, MOOT_ABSENT))
            else:
                first = await conn.fetchval(_FIRST_CANONICAL_SQL, symbol)
                if first is not None and day >= first.date():
                    raise ValueError(
                        f"listed bad bar {symbol} {day} is not a stored 1d bar, but raw holds it "
                        "inside the canonical series"
                    )
                moot.append((symbol, day, MOOT_RAW_ONLY))
        batch_id = await open_batch(
            conn,
            stage="scrub",
            rule_version=UNCONFIRMED_RULE_VERSION,
            apr_snapshot={"threshold.bar_scrub.quarantine_rules": [UNCONFIRMED_RULE, BAD_BAR_RULE]},
            n_symbols=len({symbol for _, symbol in flags}),
            detail={"source": "ops_split_calendar_audit --quarantine-unconfirmed", "todo": 587},
        )
        written = 0
        for (rule, symbol), rows in sorted(flags.items()):
            written += await write_flags(
                conn,
                tf="1d",
                symbol=symbol,
                rules_evaluated=frozenset({rule}),
                flags=rows,
                start=None,
                end=None,
                batch_id=batch_id,
            )
        await close_batch(conn, batch_id, status="completed", detail={"quarantined": written})
    except BaseException:
        await tx.rollback()
        raise
    if commit:
        await tx.commit()
    else:
        await tx.rollback()
    print(f"{'quarantined' if commit else 'dry run, would quarantine'} {written} bars")
    for symbol, day, why in moot:
        print(f"moot listed bar {symbol} {day}: {why}")
    print(f"{len(moot)} listed bars are moot (nothing to quarantine)")
    if moot_out is not None:
        with moot_out.open("w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(MOOT_COLUMNS)
            writer.writerows(moot)
    print(f"{moot_candidates} unconfirmed candidates have no canonical bar in their window: moot")
    return written


async def _quarantine(settings: Settings, path: Path, *, commit: bool) -> int:
    import asyncpg

    dsn = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    conn = await asyncpg.connect(dsn)
    try:
        await quarantine_unconfirmed(
            conn, path, commit=commit, moot_out=path.with_name(f"{path.stem}_moot_bad_bars.csv")
        )
    finally:
        await conn.close()
    return 0


# ---------------- The lone-break sweep (todo 592: the class emerged) ----------------
#
# Definitional cut, measured in the todo's triage: a lone break is a step beyond this size on a
# day when at most this many names step - crash days move the whole market, scale errors move
# one name. A break is a scale event when it exceeds Yahoo's adjusted move by the scale
# tolerance (Yahoo adjusted carries real moves and never split rescales), and a calendar event
# this close to the break still explains an in-series adjustment switch (FBIZ: vendor anchored
# 2015-08-31's 2:1 twelve days early). Not tunables; changing one changes the classified
# corpus, so the sweep CSV records them.
_SWEEP_BREAK_STEP = 0.4
_SWEEP_MAX_LONE_NAMES = 20
_SWEEP_SCALE_TOL = 0.1
_SWEEP_CALENDAR_WINDOW = 30

# One pass over tradeable 1d: every step with its serving routes, then the days few names step.
_SWEEP_STEPS_CTE = """
WITH steps AS (
    SELECT symbol, ("timestamp" AT TIME ZONE 'UTC')::date AS d, close, vendor, kind,
           ln(close / lag(close) OVER (PARTITION BY symbol ORDER BY "timestamp")) AS step,
           lag(vendor) OVER (PARTITION BY symbol ORDER BY "timestamp") AS pv,
           lag(kind) OVER (PARTITION BY symbol ORDER BY "timestamp") AS pk
    FROM market_data_ohlcv_tradeable
    WHERE timeframe = '1d' AND close > 0
),
big AS (
    SELECT * FROM steps WHERE step IS NOT NULL AND abs(step) > %s
)
"""
_SWEEP_STEPS_SQL = (
    _SWEEP_STEPS_CTE + """SELECT symbol, d, round(step::numeric, 6), pv, pk, vendor, kind FROM big
WHERE d IN (SELECT d FROM big GROUP BY d HAVING count(DISTINCT symbol) <= %s)
ORDER BY symbol, d
"""
)
# The days the sweep cannot see: more than _SWEEP_MAX_LONE_NAMES names step at once, so no break
# of the day is lone. --strict fails on any such day that is not on _MARKET_WIDE_DATES.
_SWEEP_CROWDED_SQL = _SWEEP_STEPS_CTE + """SELECT d, count(DISTINCT symbol) FROM big GROUP BY d
HAVING count(DISTINCT symbol) > %s ORDER BY d
"""
# Crowded days ruled market-wide, frozen before the first gate run
# (docs/operations/split-sweep-gate.md): 2020-03-09 (22 names beyond the break size on the day of the March 2020 crash,
# measured on canonical 2026-11-16, the only crowded day). A day is added only by a dated
# amendment to that file, never to make a run pass.
_MARKET_WIDE_DATES = frozenset({date(2020, 3, 9)})

# Verdicts that carry a rescale row (junction_rescale, inseries_rescale, unrecorded_split).
_SWEEP_ROW_VERDICTS = frozenset({"junction_rescale", "inseries_rescale", "unrecorded_split"})


@dataclass(frozen=True)
class SweepBreak:
    """One lone canonical break, classified (one line of the sweep CSV)."""

    symbol: str
    break_date: date
    step: float
    verdict: str
    next_step: float | None = None
    witness_step: float | None = None
    series_switch: bool = False
    route_before: str | None = None
    route_after: str | None = None
    factor: float | None = None
    effective_date: date | None = None
    unadjusted_route: str | None = None
    nearest_calendar: str | None = None
    # JSON {"vendor/kind": [median close before, median close after, ln step]}, every rescalable
    # series with an observation inside the break's span
    route_steps: str | None = None
    # JSON {"vendor/kind": [series/Yahoo median before, series/Yahoo median after]} for the
    # routes on each side of the break
    k_levels: str | None = None
    evidence: str | None = None


def _median(values: Sequence[float]) -> float | None:
    return statistics.median(values) if values else None


def _series_sides(
    series: RawSeries, y_close: Mapping[date, float], span: tuple[date, date], day: date, n: int
) -> tuple[tuple[float | None, float | None], tuple[float | None, float | None]]:
    """((median own close before, median own/Yahoo before), (after, after)): the series' n
    sessions nearest the break on each side inside span. A None level marks an empty side."""
    lo, hi = span
    own_b, k_b, own_a, k_a = [], [], [], []
    for d, close in series:
        if lo <= d < day:
            own_b.append(close)
            if d in y_close:
                k_b.append(close / y_close[d])
        elif day <= d < hi:
            own_a.append(close)
            if d in y_close:
                k_a.append(close / y_close[d])
    return (
        (_median(own_b[-n:]), _median(k_b[-n:])),
        (_median(own_a[:n]), _median(k_a[:n])),
    )


def _nearest_calendar(
    calendar: Sequence[tuple[date, float, float]], day: date
) -> tuple[date, float] | None:
    """The nearest split event of Yahoo's calendar within the sweep's window, or None."""
    best: tuple[date, float] | None = None
    for d, _close, factor in calendar:
        if (
            math.isfinite(factor)
            and factor not in (0.0, 1.0)
            and abs((d - day).days) <= _SWEEP_CALENDAR_WINDOW
        ):
            if best is None or abs(d - day) < abs(best[0] - day):
                best = (d, factor)
    return best


def classify_breaks(
    symbol: str,
    canonical: Sequence[tuple[date, float, str, str]],
    calendar: Sequence[tuple[date, float, float]],
    raw: Mapping[tuple[str, str], RawSeries],
    breaks: Sequence[tuple[date, float, str, str, str, str]],
    route_sessions: int,
    witness: str = "Yahoo",
) -> list[SweepBreak]:
    """Every lone break of one name, classified by the per-series method. Pure.

    breaks rows are (date, step, prev vendor, prev kind, vendor, kind) as the corpus pass
    reads them; the span around each break is bounded by the name's neighbouring breaks so a
    second scale event never enters a median. No fix is decided without a witness: everything
    the evidence leaves ambiguous is reported. calendar is the continuity witness's split-adjusted
    closes and split events (Yahoo's, or Massive's own route, massive_witness); witness names it
    in the evidence."""
    days = [row[0] for row in canonical]
    closes = {row[0]: row[1] for row in canonical}
    priced = [row for row in calendar if math.isfinite(row[1]) and row[1] > 0]
    y_close = {row[0]: row[1] for row in priced}
    y_days = [row[0] for row in priced]
    break_days = [row[0] for row in breaks]
    out: list[SweepBreak] = []
    for i, (day, step, pv, pk, vendor, kind) in enumerate(breaks):
        idx = bisect_left(days, day)
        next_step = (
            None
            if idx + 1 >= len(days)
            else round(math.log(closes[days[idx + 1]] / closes[day]), 6)
        )
        base = dict(next_step=next_step, route_before=f"{pv}/{pk}", route_after=f"{vendor}/{kind}")
        # (1) The MVBF/UHAL class: the next session reverses the step, so the break bar is a
        # one-bar scale error whose quarantine is operator_bad_bars.csv.
        if next_step is not None and abs(step + next_step) <= _SWEEP_SCALE_TOL:
            out.append(
                SweepBreak(
                    symbol,
                    day,
                    step,
                    "single_bar_reversal",
                    evidence=f"canonical steps {step:+.3f} then {next_step:+.3f} the next session "
                    f"({days[idx + 1]}): a one-bar scale error, the break bar quarantines",
                    **base,
                )
            )
            continue
        # (2) Yahoo's adjusted close is the continuity witness.
        y = _bracket(y_days, day)
        witness_step = None if y is None else round(math.log(priced[y[1]][1] / priced[y[0]][1]), 6)
        base["witness_step"] = witness_step
        if witness_step is None:
            out.append(
                SweepBreak(
                    symbol,
                    day,
                    step,
                    "reported",
                    evidence=f"{witness}'s adjusted close cannot be bracketed across the break",
                    **base,
                )
            )
            continue
        scale = step - witness_step
        span = (
            break_days[i - 1] if i else date.min,
            break_days[i + 1] if i + 1 < len(break_days) else date.max,
        )
        measured: dict[str, list[float | None]] = {}
        k_levels: dict[str, list[float | None]] = {}
        lo, hi = span
        for (rv, rk), rows in sorted(raw.items()):
            if not any(lo <= d < hi for d, _c in rows):
                continue
            (own_b, k_b), (own_a, k_a) = _series_sides(rows, y_close, span, day, route_sessions)
            step_own = None if own_b is None or own_a is None else round(math.log(own_a / own_b), 6)
            measured[series_key((rv, rk))] = [own_b, own_a, step_own]
            k_levels[series_key((rv, rk))] = [k_b, k_a]
        base["route_steps"] = json.dumps(measured, sort_keys=True)
        base["k_levels"] = json.dumps(k_levels, sort_keys=True)
        routes_json = "; ".join(f"{k}: {v[0]}/{v[1]} step {v[2]}" for k, v in measured.items())
        nearest = _nearest_calendar(calendar, day)
        base["nearest_calendar"] = None if nearest is None else f"{nearest[0]} x{nearest[1]}"
        # (3) Yahoo adjusted carries the step: a real move, left alone.
        if abs(scale) <= _SWEEP_SCALE_TOL:
            out.append(
                SweepBreak(
                    symbol,
                    day,
                    step,
                    "real_move",
                    evidence=f"{witness} adjusted steps {witness_step:+.3f} against canonical "
                    f"{step:+.3f}: a real move; {routes_json}",
                    **base,
                )
            )
            continue
        # (4) A scale event. Which series serves each side decides the class.
        own_before = _RAW_SERIES_OF.get((pv, pk))
        own_after = _RAW_SERIES_OF.get((vendor, kind))
        base["series_switch"] = own_before != own_after
        if own_before != own_after:
            # A junction: the two serving series' levels against Yahoo decide which side is off.
            k_b = (
                None
                if own_before is None
                else k_levels.get(series_key(own_before), [None, None])[0]
            )
            k_a = (
                None if own_after is None else k_levels.get(series_key(own_after), [None, None])[1]
            )
            if k_b is None or k_a is None or k_b <= 0 or k_a <= 0:
                out.append(
                    _reported(
                        symbol,
                        day,
                        step,
                        f"a serving series has no measured level against {witness} at the junction",
                        base,
                    )
                )
                continue
            pre_off, post_ok = (
                abs(math.log(k_b) + scale) <= _SWEEP_SCALE_TOL,
                abs(math.log(k_a)) <= _SWEEP_SCALE_TOL,
            )
            post_off, pre_ok = (
                abs(math.log(k_a) - scale) <= _SWEEP_SCALE_TOL,
                abs(math.log(k_b)) <= _SWEEP_SCALE_TOL,
            )
            if pre_off and post_ok and own_before is not None:
                out.append(
                    SweepBreak(
                        symbol,
                        day,
                        step,
                        "junction_rescale",
                        unadjusted_route=series_key(own_before),
                        factor=round(k_b, 6),
                        effective_date=days[idx - 1] if idx else None,
                        evidence=f"canonical switches {series_key(own_before) if own_before else 'unrouted'} -> "
                        f"{series_key(own_after) if own_after else 'unrouted'} at the break; the pre series sits at "
                        f"{k_b:.4g} of {witness}-adjusted (post {k_a:.4g}); {witness} steps {witness_step:+.3f}; {routes_json}",
                        **base,
                    )
                )
            elif post_off and pre_ok:
                out.append(
                    _reported(
                        symbol,
                        day,
                        step,
                        "the POST side of the junction is off "
                        f"scale (pre {k_b:.4g}, post {k_a:.4g} of {witness}): a prefix rescale cannot "
                        "express it",
                        base,
                    )
                )
            else:
                out.append(
                    _reported(
                        symbol,
                        day,
                        step,
                        f"junction levels do not decide "
                        f"(pre {k_b:.4g}, post {k_a:.4g} of {witness})",
                        base,
                    )
                )
            continue
        if own_after is None:
            out.append(
                _reported(
                    symbol, day, step, "the serving route is not a rescalable " "series", base
                )
            )
            continue
        # (5) No switch: the serving tape itself. It either switches scale at the break (the
        # FBIZ in-series class with a calendar event nearby, else an unrecorded split - the
        # jump side is dominated by unrecorded reverse splits) or it does not carry the step.
        step_own = measured.get(series_key(own_after), [None, None, None])[2]
        if step_own is None:
            out.append(
                _reported(
                    symbol,
                    day,
                    step,
                    "the serving series has no measured level " "on both sides of the break",
                    base,
                )
            )
            continue
        if abs(step_own - scale) <= _SWEEP_SCALE_TOL:
            verdict = "inseries_rescale" if nearest is not None else "unrecorded_split"
            out.append(
                SweepBreak(
                    symbol,
                    day,
                    step,
                    verdict,
                    unadjusted_route=series_key(own_after),
                    factor=round(math.exp(-step_own), 6),
                    effective_date=days[idx - 1] if idx else None,
                    evidence=f"the serving tape {series_key(own_after)} steps {step_own:+.3f} at the "
                    f"break while {witness} adjusted moves {witness_step:+.3f}"
                    + (
                        f"; calendar event {nearest[0]} x{nearest[1]} nearby"
                        if nearest
                        else "; no calendar event within the window"
                    )
                    + f"; factor {math.exp(-step_own):.6g}; {routes_json}",
                    **base,
                )
            )
            continue
        out.append(
            _reported(
                symbol,
                day,
                step,
                f"the serving tape steps {step_own:+.3f} against the canonical scale {scale:+.3f} "
                "(neither flat nor the break: a witness the method cannot decide)",
                base,
            )
        )
    return out


def _reported(symbol: str, day: date, step: float, why: str, base: Mapping[str, Any]) -> SweepBreak:
    return SweepBreak(symbol, day, step, "reported", evidence=why, **base)


# The continuity witnesses: option name -> the label the evidence carries.
WITNESSES = {"yahoo": "Yahoo", "massive": "Massive"}


_RECORDED_SQL = "SELECT symbol, effective_date, factor FROM corporate_action_current"

# What the strict gate reads: the rescale verdicts, every break the sweep could not decide, and
# the one-bar scale errors (a bad bar the quarantine has not taken out of the tradeable view).
_GATED_VERDICTS = _SWEEP_ROW_VERDICTS | {"reported", "single_bar_reversal"}
# The verdicts each disposition class rules. An `identity` line records a seam the witness cannot
# adjust through (a cross-issuer or cross-security join), which reads as an undecided break: a
# witness-confirmed rescale or a one-bar reversal on the same day is a different finding and
# stays unresolved.
DISPOSITION_RULES = {"real_move": _GATED_VERDICTS, "identity": frozenset({"reported"})}
assert set(DISPOSITION_RULES) == set(DISPOSITION_CLASSES)
# A recorded row, or a listed bad bar, does not resolve a break the sweep still reads: the sweep
# steps over what canonical serves, so the break is still there. These classes name that state;
# only an operator disposition rules them.
RECORDED_UNAPPLIED = "recorded_unapplied"  # D7 "unadjusted": canonical steps -log f
RECORDED_DOUBLE_ADJUSTED = "recorded_double_adjusted"  # D7 "double_adjusted": it steps +log f
UNRESOLVED_COLUMNS = ("symbol", "break_date", "verdict", "step")
GATE_COUNTS = (
    "unresolved",
    "recorded_unapplied",
    "recorded_double_adjusted",
    "witness_error",
    "breaks_read",
    "active_names",
    "member_names",
    "crowded_days",
    "unused_dispositions",
    "identity_dispositions",
    "unused_identity_dispositions",
)


def _recorded_class(event: SweepBreak, recorded: Iterable[tuple[date, float]]) -> str | None:
    """The D7 state of a recorded row of the break's own size inside the sweep's calendar window
    (|ln factor -/+ step| inside the sweep's scale tolerance; a split drops the close by 1/factor,
    a reverse split lifts it), or None when no such row exists."""
    window = timedelta(days=_SWEEP_CALENDAR_WINDOW)
    for effective, factor in recorded:
        if abs(effective - event.break_date) > window or not (math.isfinite(factor) and factor > 0):
            continue
        if abs(math.log(factor) + event.step) <= _SWEEP_SCALE_TOL:
            return RECORDED_UNAPPLIED
        if abs(math.log(factor) - event.step) <= _SWEEP_SCALE_TOL:
            return RECORDED_DOUBLE_ADJUSTED
    return None


def unresolved_breaks(
    events: Iterable[SweepBreak],
    recorded: Mapping[str, Sequence[tuple[date, float]]],
    ruled: Mapping[tuple[str, date], str],
    scope: Collection[str],
    bad_bars: Collection[tuple[str, date]] = (),
) -> list[SweepBreak]:
    """The breaks nothing rules (todo 622 scope 3), on the gate `scope` only (the active names and
    the universe members): a gated verdict with no
    operator disposition (`ruled`: (symbol, date) -> class; a class rules only the
    verdicts of `DISPOSITION_RULES`). The sweep reads canonical, so a break it finds is still in canonical:
    a recorded row of its size (or a listed bad bar) means the record was not applied (reselect,
    quarantine), and the break is relabelled `recorded_unapplied` or `recorded_double_adjusted`
    but never resolved. Same window and tolerance as the classifier; no new tunable."""
    left = []
    for event in events:
        key = (event.symbol, event.break_date)
        if event.symbol not in scope or event.verdict not in _GATED_VERDICTS:
            continue
        if key in ruled and event.verdict in DISPOSITION_RULES[ruled[key]]:
            continue
        label = _recorded_class(event, recorded.get(event.symbol, ()))
        if event.verdict == "single_bar_reversal" and key in bad_bars:
            label = RECORDED_UNAPPLIED
        left.append(replace(event, verdict=label) if label else event)
    return left


def unused_dispositions(
    events: Iterable[SweepBreak], ruled: Mapping[tuple[str, date], str]
) -> list[tuple[str, date]]:
    """Disposition lines that match no break of this sweep (a typo or a stale line)."""
    seen = {(event.symbol, event.break_date) for event in events}
    return sorted(key for key in ruled if key not in seen)


def strict_failure(counts: Mapping[str, int]) -> list[str]:
    """Why --strict fails, empty when it passes. Every count is indexed directly: a missing one
    raises, never reads as zero. An empty read never passes: no active name, no universe member or no lone break
    at all means the sweep saw nothing, not that nothing is wrong."""
    reasons = []
    if not counts["active_names"]:
        reasons.append("no active names read")
    if not counts["member_names"]:
        reasons.append("no universe members read")
    if not counts["breaks_read"]:
        reasons.append("no lone breaks read (an empty sweep cannot pass)")
    if counts["witness_error"]:
        reasons.append(f"{counts['witness_error']} breaks the witness could not read")
    if counts["unresolved"]:
        reasons.append(
            f"{counts['unresolved']} unresolved breaks ({counts['recorded_unapplied']} recorded "
            f"but still stepping in canonical, {counts['recorded_double_adjusted']} recorded and "
            "double adjusted)"
        )
    if counts["unused_identity_dispositions"]:
        reasons.append(
            f"{counts['unused_identity_dispositions']} identity dispositions whose break is gone "
            "(remove the line)"
        )
    if counts["crowded_days"]:
        reasons.append(
            f"{counts['crowded_days']} days too crowded to see, not on the market-wide list"
        )
    return reasons


def unresolved_path(out: Path) -> Path:
    return out.with_name(f"{out.stem}_unresolved.csv")


def write_unresolved(path: Path, events: Sequence[SweepBreak]) -> None:
    with path.open("w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(UNRESOLVED_COLUMNS)
        for event in events:
            writer.writerow([event.symbol, event.break_date, event.verdict, event.step])


def sweep(
    settings: Settings,
    out: Path,
    rows_out: Path | None,
    symbols: Sequence[str] | None,
    witness: str = "yahoo",
    dispositions: Path | None = None,
) -> dict[str, int]:
    """Read-only: every lone break classified into --out, the rescale rows of the row verdicts
    into --rows-out. Returns verdict counts. witness picks the continuity witness: Yahoo's
    adjusted close, or Massive's route (todo 600: raw Massive day bars on today's scale, which
    cover what ohlcv_raw holds). Every rescalable raw series and the Massive route are measured
    on their own either way. "unresolved" counts the gated breaks on active names that no
    --dispositions line rules (`unresolved_breaks`, written to the CSV beside --out; a recorded row
    of a break's size only relabels it); "witness_error" counts the breaks the witness could not
    read (always `reported`); "breaks_read" and "active_names" size what the sweep saw;
    "crowded_days" counts the days with more than _SWEEP_MAX_LONE_NAMES stepping names (unseen)
    that are not on _MARKET_WIDE_DATES; "unused_dispositions" counts disposition lines that match
    no break; "identity_dispositions" counts the lines of class `identity` (`sweep_dispositions`)
    and "unused_identity_dispositions" those of them with no break, which fail --strict (a stale
    seam line must leave). `strict_failure` reads these."""
    if witness not in WITNESSES:
        raise ValueError(f"unknown witness {witness!r}")
    label = WITNESSES[witness]
    ruled = sweep_dispositions(dispositions) if dispositions else {}  # validated before the work
    bad_bars = set(operator_list(OPERATOR_BAD_BARS))
    counts: dict[str, int] = dict.fromkeys(GATE_COUNTS, 0)
    events: list[SweepBreak] = []
    with psycopg.connect(settings.database_url) as conn:
        params = _apr(conn)
        lone: dict[str, list[tuple[date, float, str, str, str, str]]] = {}
        for symbol, day, step, pv, pk, vendor, kind in conn.execute(
            _SWEEP_STEPS_SQL, (_SWEEP_BREAK_STEP, _SWEEP_MAX_LONE_NAMES)
        ):
            lone.setdefault(symbol, []).append((day, float(step), pv, pk, vendor, kind))
        crowded = {
            day: int(n)
            for day, n in conn.execute(
                _SWEEP_CROWDED_SQL, (_SWEEP_BREAK_STEP, _SWEEP_MAX_LONE_NAMES)
            )
        }
        names = list(symbols) if symbols is not None else sorted(lone)
        with (
            out.open("w", newline="") as fh,
            (
                rows_out.open("w", newline="") if rows_out else open("/dev/null", "w", newline="")
            ) as rfh,
        ):
            writer = csv.DictWriter(fh, fieldnames=[*SweepBreak.__dataclass_fields__])
            writer.writeheader()
            rows_writer = csv.DictWriter(rfh, fieldnames=OPERATOR_ROWS_COLUMNS)
            rows_writer.writeheader()
            for symbol in names:
                if symbol not in lone:
                    continue
                calendar, error = (
                    _massive_calendar(conn, symbol)
                    if witness == "massive"
                    else _fetch_calendar(symbol)
                )
                if error is not None:
                    for day, step, pv, pk, vendor, kind in lone.get(symbol, ()):
                        event = SweepBreak(
                            symbol, day, step, "reported", evidence=f"{label} witness: {error}"
                        )
                        writer.writerow(asdict(event))
                        events.append(event)
                        counts["reported"] = counts.get("reported", 0) + 1
                        counts["witness_error"] = counts.get("witness_error", 0) + 1
                    continue
                canonical = [
                    (d, float(c), v, k) for d, c, v, k in conn.execute(_CANONICAL_SQL, (symbol,))
                ]
                for event in classify_breaks(
                    symbol,
                    canonical,
                    calendar,
                    _raw_series(conn, symbol),
                    lone[symbol],
                    params.route_sessions,
                    witness=label,
                ):
                    writer.writerow(asdict(event))
                    events.append(event)
                    counts[event.verdict] = counts.get(event.verdict, 0) + 1
                    if event.verdict in _SWEEP_ROW_VERDICTS:
                        rows_writer.writerow(
                            {
                                "symbol": event.symbol,
                                "effective_date": event.effective_date,
                                "factor": event.factor,
                                "unadjusted_routes": event.unadjusted_route,
                                "calendar_adjusted_step": event.witness_step,
                                "reason": f"{event.verdict} (todo 592 sweep; break "
                                f"{event.break_date} step {event.step:+.3f})",
                                "evidence": event.evidence,
                            }
                        )
        active = {symbol for (symbol,) in conn.execute(_ACTIVE_SQL)}
        members = {symbol for (symbol,) in conn.execute(_MEMBERS_SQL)}
        recorded: dict[str, list[tuple[date, float]]] = {}
        for symbol, effective, factor in conn.execute(_RECORDED_SQL):
            recorded.setdefault(symbol, []).append((effective, float(factor)))
    unresolved = unresolved_breaks(events, recorded, ruled, active | members, bad_bars)
    write_unresolved(unresolved_path(out), unresolved)
    unused = unused_dispositions(events, ruled)
    for symbol, day in unused:
        print(f"unused disposition: {symbol} {day} matches no break of this sweep", file=sys.stderr)
    unseen = {day: n for day, n in crowded.items() if day not in _MARKET_WIDE_DATES}
    for day, n in crowded.items():
        listed = "market-wide list" if day in _MARKET_WIDE_DATES else "NOT on the market-wide list"
        print(
            f"crowded day {day}: {n} names stepped, none of them swept ({listed})", file=sys.stderr
        )
    counts.update(
        unresolved=len(unresolved),
        recorded_unapplied=sum(e.verdict == RECORDED_UNAPPLIED for e in unresolved),
        recorded_double_adjusted=sum(e.verdict == RECORDED_DOUBLE_ADJUSTED for e in unresolved),
        breaks_read=len(events),
        active_names=len(active),
        member_names=len(members),
        crowded_days=len(unseen),
        unused_dispositions=len(unused),
        identity_dispositions=sum(kind == "identity" for kind in ruled.values()),
        unused_identity_dispositions=sum(ruled[key] == "identity" for key in unused),
    )
    return counts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--audit", action="store_true", help="judge the calendar into --out")
    mode.add_argument(
        "--sweep",
        action="store_true",
        help="classify every lone canonical break into --out (todo 592); "
        "--rows-out writes the rescale rows of the row verdicts",
    )
    mode.add_argument("--apply", type=Path, metavar="CSV", help="write an audit's confirmed rows")
    mode.add_argument(
        "--apply-rows",
        type=Path,
        metavar="CSV",
        help="write the operator rows file (todo 592) as calendar_audit rows",
    )
    mode.add_argument(
        "--apply-massive",
        type=Path,
        metavar="CSV",
        help="write ops_massive_split_audit's proposed rows as massive_reference rows (todo 600)",
    )
    mode.add_argument(
        "--correct-massive",
        type=Path,
        metavar="CSV",
        help="replace wrong massive_reference/calendar_market rows (todo 646): old_action_id, "
        "new_effective_date, new_factor, reason; judged on the Yahoo witness and Massive's raw tape",
    )
    mode.add_argument(
        "--apply-market",
        type=Path,
        metavar="CSV",
        help="write an audit's market_unadjusted lines as calendar_market rows (todo 630)",
    )
    mode.add_argument(
        "--quarantine-unconfirmed",
        type=Path,
        metavar="CSV",
        help="quarantine every unconfirmed candidate's first new-scale bar (unconfirmed_split) "
        "and every listed bad bar (operator_bad_bar)",
    )
    parser.add_argument("--out", type=Path, help="--audit/--sweep: the CSV to write")
    parser.add_argument(
        "--rows-out",
        type=Path,
        help="--sweep: the operator-rows CSV the row verdicts write (optional)",
    )
    parser.add_argument("--symbols", nargs="*", default=None)
    parser.add_argument(
        "--yahoo-witness-csv",
        type=Path,
        default=YAHOO_WITNESS_CSV,
        help="--correct-massive: the Yahoo witness CSV a correction is judged against",
    )
    parser.add_argument(
        "--evidence-out",
        type=Path,
        default=CORRECTIONS_EVIDENCE_CSV,
        help="--correct-massive: the evidence CSV written when rows land",
    )
    parser.add_argument(
        "--witness",
        choices=sorted(WITNESSES),
        default="yahoo",
        help="--sweep: the continuity witness, Yahoo's adjusted close or Massive's route",
    )
    parser.add_argument(
        "--dispositions",
        type=Path,
        help="--sweep: operator list (symbol, date, reason, evidence, optional class) of breaks ruled "
        "not splits; class is real_move (default) or identity (a seam kept until the identity map "
        "cuts it, rules only an undecided break, and fails --strict once its break is gone)",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="--sweep: exit 3 unless every break on an active name is ruled: a rescale verdict, "
        "an undecided (reported) break, a single-bar reversal, or a recorded row not yet applied "
        "(recorded_unapplied, recorded_double_adjusted) with no --dispositions line; a break the "
        "witness could not read; an identity disposition whose break is gone; a crowded day not on the market-wide list; or an empty read (no "
        "active names, no breaks). Needs the whole universe (no --symbols) and the Yahoo witness "
        "(todo 622: an unrecorded level break must reach a gate)",
    )
    add_write_mode_args(
        parser,
        dry_run="--apply/--apply-rows/--apply-massive/--quarantine-unconfirmed: report what "
        "would be written (default)",
        commit="--apply/--apply-rows/--apply-massive/--correct-massive/--quarantine-unconfirmed: write",
    )
    args = parser.parse_args(argv)
    if (args.strict or args.dispositions) and not args.sweep:
        parser.error("--strict and --dispositions apply to --sweep only")
    if args.strict and args.symbols is not None:
        parser.error("--strict gates the whole universe: drop --symbols")
    if args.strict and args.witness != "yahoo":
        parser.error(
            "--strict needs --witness yahoo: the Massive witness is the series canonical serves, "
            "so it cannot witness a break on a Massive-served bar against itself"
        )
    settings = Settings()
    if args.audit or args.sweep:
        if args.out is None:
            raise SystemExit("--audit/--sweep need --out")
        if args.sweep:
            counts = sweep(
                settings, args.out, args.rows_out, args.symbols, args.witness, args.dispositions
            )
            print(counts)
            print(
                f"universe: {counts['active_names']} active names, {counts['member_names']} universe "
                "members (some are active), "
                f"{counts['breaks_read']} lone breaks read"
            )
            reasons = strict_failure(counts) if args.strict else []
            if reasons:
                print("strict: " + "; ".join(reasons))
                listed = unresolved_path(args.out)
                print(
                    listed.read_text() if listed.exists() else f"{listed} was not written", end=""
                )
            return 3 if reasons else 0
        else:
            print(audit(settings, args.symbols, args.out))
        return 0
    if args.apply_rows:
        return apply_rows(settings, args.apply_rows, commit=args.commit)
    if args.apply_massive:
        return apply_massive(settings, args.apply_massive, commit=args.commit)
    if args.correct_massive:
        return correct_massive(
            settings,
            args.correct_massive,
            commit=args.commit,
            witness_path=args.yahoo_witness_csv,
            evidence_path=args.evidence_out,
        )
    if args.apply_market:
        return apply_market(settings, args.apply_market, commit=args.commit)
    if args.quarantine_unconfirmed:
        return asyncio.run(_quarantine(settings, args.quarantine_unconfirmed, commit=args.commit))
    return apply(settings, args.apply, commit=args.commit)


if __name__ == "__main__":
    sys.exit(main())

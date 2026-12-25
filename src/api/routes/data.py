"""Data page: where the bar data is, by vendor and timeframe, and whether it is clean.

Each section is an `Envelope` read from the table its writer owns: the coverage ledger
(`ohlcv_coverage`, the fetcher, live vendors only), the source policy
(`bar_source_policy_current`), integrity checks (`integrity_monitor`, the bar integrity and
reconciliation audits), restatement flags (`ohlcv_restatement_flag`, the raw capture), listing
ends (`listing_end`) and dividend coverage (`dividend_event_coverage`). Integrity is reported as
each check's current state: every subject's newest result within `ui.dashboard.integrity_window_hours`
of the check's own newest row (a run commits per row, so it spans many timestamps; a check that
last ran weeks ago with its whole monitor still shows its last run). A check whose newest row trails
its monitor's by more than `ui.dashboard.integrity_retired_days` was deleted, and is dropped: its last
result would otherwise show for ever. The page reads one cached summary of all seven
sections per refresh interval.
"""

from typing import Any

from fastapi import APIRouter, Depends

from ...core.database_manager import DatabaseManager
from ..apr import (
    integrity_retired_days,
    integrity_window_hours,
    passport_refresh_seconds,
    refresh_seconds,
)
from ..cache import cached
from ..dependencies import get_config_service, get_db_manager
from ..envelope import Envelope, all_ok, envelope, gather_sections, newest
from ..utils import LIVE_PROVIDERS_SQL
from .pipeline import judged_ingest

router = APIRouter()


async def failing(db: DatabaseManager) -> Envelope:
    """Names whose last fetches failed, worst first."""
    rows = await db.execute_query(
        "SELECT symbol, timeframe, provider, consecutive_failures, last_fetch_status, "
        f"last_fetched_at FROM ohlcv_coverage WHERE consecutive_failures > 0 "
        f"AND provider IN {LIVE_PROVIDERS_SQL} "
        "ORDER BY consecutive_failures DESC, last_fetched_at DESC, symbol, timeframe"
    )
    return envelope("ohlcv_coverage", rows, newest(rows, "last_fetched_at"))


_INTEGRITY_SQL = """
WITH latest AS (
    SELECT monitor_type, metric_name, evaluated_at
    FROM (
        SELECT monitor_type, metric_name, max(evaluated_at) AS evaluated_at,
               max(max(evaluated_at)) OVER (PARTITION BY monitor_type) AS monitor_latest
        FROM integrity_monitor GROUP BY monitor_type, metric_name
    ) per_check
    WHERE evaluated_at >= monitor_latest - make_interval(days => $2)
), current AS (
    SELECT DISTINCT ON (m.monitor_type, m.metric_name, m.subject)
           m.monitor_type, m.metric_name, m.passed
    FROM integrity_monitor m JOIN latest l USING (monitor_type, metric_name)
    WHERE m.evaluated_at > l.evaluated_at - make_interval(hours => $1)
    ORDER BY m.monitor_type, m.metric_name, m.subject, m.evaluated_at DESC
)
SELECT c.monitor_type, c.metric_name, count(*) FILTER (WHERE NOT c.passed) AS failed,
       count(*) AS evaluated, l.evaluated_at
FROM current c JOIN latest l USING (monitor_type, metric_name)
GROUP BY c.monitor_type, c.metric_name, l.evaluated_at
ORDER BY failed DESC, c.monitor_type, c.metric_name
"""


async def integrity(db: DatabaseManager, config: Any) -> Envelope:
    """Each (monitor, metric) check's current state: subjects failing of subjects evaluated.
    A check its monitor stopped writing is not listed."""
    hours = await integrity_window_hours(config)
    rows = await db.execute_query(_INTEGRITY_SQL, hours, await integrity_retired_days(config))
    return envelope("integrity_monitor", rows, newest(rows, "evaluated_at"), window_hours=hours)


async def _integrity_cached(db: DatabaseManager, config: Any) -> Envelope:
    """The integrity checks change a few times a day and the query scans the whole monitor table
    (about 10 s of parallel workers), so it has its own cache at the longer passport interval
    instead of running at every summary refresh; a failed section is not stored."""
    return await cached(
        "data:integrity",
        lambda: passport_refresh_seconds(config),
        lambda: integrity(db, config),
        keep=lambda env: "error" not in env["meta"],
    )


async def restatements(db: DatabaseManager) -> Envelope:
    """Vendor restatements flagged by the raw capture and not yet reviewed, newest first."""
    rows = await db.execute_query(
        "SELECT symbol, timeframe, vendor, kind, n_stored, n_changed, share, flagged_at "
        "FROM ohlcv_restatement_flag WHERE reviewed_at IS NULL ORDER BY flagged_at DESC"
    )
    return envelope("ohlcv_restatement_flag", rows, newest(rows, "flagged_at"))


async def listing_ends(db: DatabaseManager) -> Envelope:
    """Names whose listing ended, newest record first."""
    rows = await db.execute_query(
        "SELECT symbol, last_session, reason, recorded_at FROM listing_end "
        "ORDER BY recorded_at DESC"
    )
    return envelope("listing_end", rows, newest(rows, "recorded_at"))


async def sources(db: DatabaseManager) -> Envelope:
    """The canonical source per timeframe from the source policy: who supplies which span."""
    rows = await db.execute_query(
        "SELECT timeframe, primary_source AS source, ingress_mode AS mode, "
        "coalesce(min(valid_from) FILTER (WHERE symbol IS NULL), min(valid_from)) AS valid_from, "
        "CASE WHEN bool_or(valid_to IS NULL) THEN NULL ELSE max(valid_to) END AS valid_to, "
        "count(*) AS rules, "
        "count(symbol) AS name_rules "
        "FROM bar_source_policy_current GROUP BY timeframe, primary_source, ingress_mode "
        "ORDER BY timeframe, min(valid_from), primary_source"
    )
    return envelope("bar_source_policy_current", rows, None)


async def dividends(db: DatabaseManager) -> Envelope:
    """Dividend coverage per source: names covered, the span, and the newest check."""
    rows = await db.execute_query(
        "SELECT source, count(*) AS symbols, min(covered_from) AS covered_from, "
        "max(covered_to) AS covered_to, max(checked_at) AS checked_at "
        "FROM dividend_event_coverage GROUP BY source ORDER BY source"
    )
    return envelope("dividend_event_coverage", rows, newest(rows, "checked_at"))


_SECTIONS = {
    "sources": sources,
    "failing": failing,
    "restatements": restatements,
    "listing_ends": listing_ends,
    "dividends": dividends,
}


async def _compute(db: DatabaseManager, config: Any) -> dict[str, Any]:
    return await gather_sections(
        {
            "feeds": judged_ingest(db, config),
            "integrity": _integrity_cached(db, config),
            **{name: fn(db) for name, fn in _SECTIONS.items()},
        }
    )


@router.get("/summary")
async def summary(
    db: DatabaseManager = Depends(get_db_manager),
    config: Any = Depends(get_config_service),
) -> dict[str, Any]:
    """All seven Data sections in one cached response; a failing section reports meta.error."""
    page: dict[str, Any] = await cached(
        "data", lambda: refresh_seconds(config), lambda: _compute(db, config), keep=all_ok
    )
    return page

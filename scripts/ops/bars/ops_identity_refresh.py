"""The massive nightly's identity step (todo 857): keep the ticker map current before a load.

In order: load the newest ``tickers_active`` capture into ``reference_raw``; end the spans of delisted
and renamed names (``ops_span_end_plan``); place the tickers no span holds (``build_increment_map``,
installed through ``--pit-install``'s own class). Ends go first, so a renamed name keeps its
instrument instead of its new ticker looking like a new security. Each part commits by itself and plans from
the live tables, so a night that stopped part way goes on from there.

Anything unusual raises ``InstallRefused`` and the night loads nothing: the month stays open, so no bar is
lost, and a person applies the plan with the same tools. ``late_names`` lists the names placed after
a month was loaded, which need a hand load. It reads the tables, so a name stays listed until it has bars.
"""

from __future__ import annotations

import argparse
import asyncio
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import asyncpg
import psycopg
import structlog

from scripts.infrastructure.massive import massive_reference_capture as rc
from scripts.ops.bars import ops_massive_identity_check as identity
from scripts.ops.bars import ops_massive_load as loader
from scripts.ops.bars import ops_span_end_plan as span_ends
from services import ticker_entity_map_writer as writer
from services.reference_raw_writer import CaptureFiles, ReferenceRawWriter
from src.config.settings import get_settings
from src.core.database_manager import create_pool
from src.intelligence.bars.massive_reference import ReferenceCaptureError

# About 6 names a session end and 6 start (2026-11-10 to 12-31). Ten times either is a broken list
# or weeks of missed nights: a person looks first. Each part has its own limit: the ends commit
# first, so a limit on the sum would pass the new names the next night with nobody having looked.
MAX_PER_PART = 60
_LOCK_TIMEOUT_MS = "300000"

log = structlog.get_logger("ops_identity_refresh")


@dataclass(frozen=True)
class Refreshed:
    ended: int
    renamed: int
    placed: int
    review: int  # open spans the active listing does not hold, left for a person
    # (ticker, why): listed and traded on days no span covers; a name placed from a later day is in it
    unplaced: tuple[tuple[str, str], ...]


def require_plausible(count: int, what: str) -> None:
    if count > MAX_PER_PART:
        raise writer.InstallRefused(
            f"{count} {what} in one night, more than {MAX_PER_PART}: check the captures, then apply "
            "by hand (todo 857)"
        )


_OLDEST_LOAD_SQL = """
SELECT min(month)::timestamp AT TIME ZONE 'UTC' FROM ohlcv_feed_load_current
 WHERE vendor = 'massive' AND timeframe = %(tf)s
"""
# ``oldest`` is a constant so the planner skips the chunks before it: the bounds from the joined row
# alone read the whole 5m history.
_LATE_SQL = """
SELECT s.symbol, s.ticker, to_char(l.month, 'YYYY-MM'), ARRAY(
         SELECT d FROM unnest(l.file_days) AS d
          WHERE d >= s.valid_from AND (s.valid_to IS NULL OR d < s.valid_to))
  FROM ohlcv_feed_load_current l
  JOIN ticker_event_current s
    ON s.vendor = l.vendor AND s.recorded_at > l.recorded_at
   AND s.valid_from < l.month + interval '1 month'
   AND (s.valid_to IS NULL OR s.valid_to > l.month)
 WHERE l.vendor = 'massive' AND l.timeframe = %(tf)s
   AND (%(tf)s = '1d' OR s.symbol IN (SELECT symbol FROM universe_membership WHERE tier_5m))
   AND NOT EXISTS (
       SELECT 1 FROM ohlcv_raw r
        WHERE r.vendor = l.vendor AND r.timeframe = l.timeframe AND r.symbol = s.symbol
          AND r."timestamp" >= %(oldest)s
          AND r."timestamp" >= greatest(s.valid_from, l.month)::timestamp AT TIME ZONE 'UTC'
          AND r."timestamp" < least(s.valid_to, (l.month + interval '1 month')::date)::timestamp
                              AT TIME ZONE 'UTC')
 ORDER BY 1, 2, 3
"""


def late_names(data_root: Path) -> list[dict[str, str]]:
    """Per timeframe, the names whose span was recorded after the month's newest whole load, that
    traded on a day it read and have no Massive bar there. 5m: names with a ``tier_5m`` row, as the
    nightly loads. A name that traded only outside the regular session has no 5m bar to load, so it
    stays listed until the month is loaded whole again."""
    with psycopg.connect(get_settings().database_url, autocommit=True) as conn:
        found = {}
        for tf in ("1d", "5m"):
            oldest = conn.execute(_OLDEST_LOAD_SQL, {"tf": tf}).fetchone()[0]
            found[tf] = conn.execute(_LATE_SQL, {"tf": tf, "oldest": oldest}).fetchall()
    days = [day for rows in found.values() for row in rows for day in row[3]]
    if not days:
        return []
    traded = identity.read_day_closes(data_root / "files", min(days))
    return [
        {"timeframe": tf, "symbol": symbol, "ticker": ticker, "month": month}
        for tf, rows in found.items()
        for symbol, ticker, month, file_days in rows
        if any(ticker in traded.get(day, ()) for day in file_days)
    ]


async def _load_capture(pool: asyncpg.Pool, dsn: str, reference: Path) -> None:
    """Load the newest active list, which must be whole."""
    newest = rc.newest_list_capture(reference, "tickers_active")
    capture = CaptureFiles(reference / "manifest" / f"{newest.name}.jsonl", frozenset(newest.pages))
    await ReferenceRawWriter(dsn, [reference], True, None, named=True, capture=capture).execute(
        pool
    )


async def _place(pool: asyncpg.Pool, dsn: str, data_root: Path, build: writer.PitBuild) -> None:
    """Install ``build`` through the installer, which plans again under its locks and refuses a
    difference."""
    with tempfile.TemporaryDirectory() as scratch:
        out = Path(scratch) / build.name
        writer.write_map_files(out, build.files)
        files = writer.read_map_dir(out)
        args = argparse.Namespace(
            pit_install=out,
            install_digest=files.digest,
            install_spans_sha256=files.manifest_sha256,
            data_root=data_root,
            apply=True,
        )
        await writer.TickerEntityMapPitInstaller(dsn, args).execute(pool)


async def _refresh(pool: asyncpg.Pool, dsn: str, data_root: Path) -> Refreshed:
    await _load_capture(pool, dsn, (data_root / "reference").resolve())

    plan = await asyncio.to_thread(span_ends.build_plan, data_root)
    for symbol, why in sorted(plan.review.items()):
        log.info("identity.span_for_review", symbol=symbol, why=why)
    require_plausible(len(plan.ends), "ends")
    if plan.ends:
        rows = [(e.symbol, e.ticker, e.valid_to, e.reason, e.new_ticker) for e in plan.ends]
        async with pool.acquire() as conn, conn.transaction():
            await writer.end_spans_in_transaction(conn, rows)
        for end in plan.ends:
            log.info("identity.span_ended", symbol=end.symbol, ticker=end.ticker,
                     valid_to=str(end.valid_to), reason=end.reason, new_ticker=end.new_ticker)  # fmt: skip

    newest = loader.latest_gap_list(writer._OUT_ROOT)
    async with pool.acquire() as conn:
        build = await writer.build_increment_map(
            conn, data_root, newest.read_bytes(), newest.parent.name,
            f"{datetime.now(UTC):%Y%m%d}", None,
        )  # fmt: skip
    spans = build.plan.spans
    require_plausible(len(spans), "new names")
    if spans:
        await _place(pool, dsn, data_root, build)
        for span in spans:
            log.info("identity.name_placed", symbol=span.symbol, ticker=span.ticker,
                     valid_from=str(span.start))  # fmt: skip
    renamed = sum(bool(e.new_ticker) for e in plan.ends)
    unplaced = sorted((row["ticker"], row["disposition"]) for row in build.plan.accounting)
    log.info("identity.unplaced", **Counter(why for _, why in unplaced))
    return Refreshed(
        len(plan.ends) - renamed, renamed, len(spans), len(plan.review), tuple(unplaced)
    )


def refresh(data_root: Path) -> Refreshed:
    dsn = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://")

    async def run() -> Refreshed:
        pool = await create_pool(
            dsn, pool_name="identity-refresh", min_size=1, max_size=4,
            server_settings={"lock_timeout": _LOCK_TIMEOUT_MS},
        )  # fmt: skip
        try:
            return await _refresh(pool, dsn, data_root)
        except asyncpg.LockNotAvailableError as error:
            raise writer.InstallRefused(f"the identity tables stayed locked: {error}") from error
        except asyncpg.ExclusionViolationError as error:
            raise writer.InstallRefused(f"two names would hold one ticker: {error}") from error
        except (rc.CaptureError, ReferenceCaptureError) as error:
            raise writer.InstallRefused(f"a reference capture is not usable: {error}") from error
        finally:
            await pool.close()

    return asyncio.run(run())

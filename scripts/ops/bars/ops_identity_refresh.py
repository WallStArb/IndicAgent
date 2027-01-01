"""The massive nightly's identity step (todo 857): keep the ticker map current before a load.

In order: load the newest ``tickers_active`` capture into ``reference_raw``; end the spans of delisted
and renamed names (``ops_span_end_plan``); place the tickers no span holds (``build_increment_map``,
installed through ``--pit-install``'s own class). Ends go first, so a renamed name keeps its
instrument instead of its new ticker looking like a new security. Each part commits by itself and plans from
the live tables, so a night that stopped part way goes on from there.

Anything unusual raises ``InstallRefused`` and the night loads nothing: the month stays open, so no bar is
lost, and a person applies the plan with the same tools. A name placed too late for a month the
night still loads is returned, to be loaded by hand.
"""

from __future__ import annotations

import argparse
import asyncio
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import asyncpg
import structlog

from scripts.ops.bars import ops_massive_load as loader
from scripts.ops.bars import ops_span_end_plan as span_ends
from services import ticker_entity_map_writer as writer
from services.reference_raw_writer import ReferenceRawWriter
from src.config.settings import get_settings
from src.core.database_manager import create_pool
from src.intelligence.bars.ticker_entity_map_pit import PitSpan

# About 6 names a session end and 6 start (2026-11-10 to 12-31). Ten times the two together is a
# broken list or weeks of missed nights: a person looks first.
MAX_CHANGES = 120
_LOCK_TIMEOUT_MS = "300000"

log = structlog.get_logger("ops_identity_refresh")


@dataclass(frozen=True)
class Refreshed:
    ended: int
    renamed: int
    placed: int
    review: int  # open spans the active listing does not hold, left for a person
    late: tuple[PitSpan, ...]  # placed with days in a month the night no longer loads


def require_plausible(ends: int, placed: int) -> None:
    if ends + placed > MAX_CHANGES:
        raise writer.InstallRefused(
            f"{ends} ends and {placed} new names in one night, more than {MAX_CHANGES}: check the "
            "captures, then apply by hand (todo 857)"
        )


def starts_before(spans: Sequence[PitSpan], first_loaded: date) -> tuple[PitSpan, ...]:
    return tuple(s for s in spans if s.start < first_loaded)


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


async def _refresh(pool: asyncpg.Pool, dsn: str, data_root: Path, first_loaded: date) -> Refreshed:
    reference = (data_root / "reference").resolve()
    await ReferenceRawWriter(
        dsn, [reference], True, None, named=True, endpoints=["tickers_active"]
    ).execute(pool)

    plan = await asyncio.to_thread(span_ends.build_plan, data_root)
    for symbol, why in sorted(plan.review.items()):
        log.info("identity.span_for_review", symbol=symbol, why=why)
    require_plausible(len(plan.ends), 0)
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
    require_plausible(len(plan.ends), len(spans))
    if spans:
        await _place(pool, dsn, data_root, build)
        for span in spans:
            log.info("identity.name_placed", symbol=span.symbol, ticker=span.ticker,
                     valid_from=str(span.start))  # fmt: skip
    renamed = sum(bool(e.new_ticker) for e in plan.ends)
    return Refreshed(
        len(plan.ends) - renamed, renamed, len(spans), len(plan.review),
        starts_before(spans, first_loaded),
    )  # fmt: skip


def refresh(data_root: Path, first_loaded: date) -> Refreshed:
    """Run the step; ``first_loaded`` is the first day of the oldest month the night will load."""
    dsn = get_settings().database_url.replace("postgresql+asyncpg://", "postgresql://")

    async def run() -> Refreshed:
        pool = await create_pool(
            dsn, pool_name="identity-refresh", min_size=1, max_size=4,
            server_settings={"lock_timeout": _LOCK_TIMEOUT_MS},
        )  # fmt: skip
        try:
            return await _refresh(pool, dsn, data_root, first_loaded)
        except asyncpg.LockNotAvailableError as error:
            raise writer.InstallRefused(f"the identity tables stayed locked: {error}") from error
        finally:
            await pool.close()

    return asyncio.run(run())

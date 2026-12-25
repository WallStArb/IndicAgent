"""What an ended span leaves selectable, against a real schema (bar_hold, todo 650 F4)."""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, date, datetime

import asyncpg
import pytest

from services import bar_hold as bh
from tests.integration.db import TEST_DB_NAME, TEST_DB_URL

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

ENDED = date(2026, 12, 1)
RECORDED = datetime(2026, 12, 10, tzinfo=UTC)


async def _bars(conn, symbol: str, vendor: str, day: date, served: datetime) -> None:
    await conn.execute(
        'INSERT INTO ohlcv_raw ("timestamp", symbol, timeframe, vendor, kind, open, high, low, '
        "close, volume, served_at) VALUES ($1, $2, '1d', $3, 'k', 10, 11, 9, 10, 1, $4)",
        datetime(day.year, day.month, day.day, 5, tzinfo=UTC),
        symbol,
        vendor,
        served,
    )


async def _policy(conn, symbol: str | None, primary: str, fallback: str | None = None) -> None:
    await conn.execute(
        "INSERT INTO bar_source_policy (timeframe, symbol, valid_from, ingress_mode, "
        "primary_source, fallback_source, reason) VALUES ('1d', $1, $2, 'observed', $3, $4, 't')",
        symbol,
        ENDED,
        primary,
        fallback,
    )


async def _scenario() -> None:
    conn = await asyncpg.connect(TEST_DB_URL)
    assert await conn.fetchval("SELECT current_database()") == TEST_DB_NAME
    transaction = conn.transaction()
    await transaction.start()
    try:
        # no instrument, identifier or capture rows behind the fixtures
        await conn.execute("SET LOCAL session_replication_role = replica")
        await conn.execute(
            "DELETE FROM bar_source_policy WHERE timeframe = '1d' AND symbol IS NULL"
        )
        await _policy(conn, None, "alpaca")
        symbol = f"ZZ{uuid.uuid4().hex[:6].upper()}"

        async def left() -> tuple[int, str | None]:
            row = await conn.fetchrow(bh._SELECTABLE_RAW_SQL, symbol, "1d", ENDED)
            return row["bars"], row["vendors"]

        await _bars(conn, symbol, "alpaca", date(2026, 11, 30), RECORDED)  # before the end
        await _bars(conn, symbol, "massive", date(2026, 12, 2), RECORDED)  # no policy names it
        assert await left() == (0, None)
        await _bars(conn, symbol, "alpaca", date(2026, 12, 3), RECORDED)  # the default selects it
        assert await left() == (1, "alpaca")
        await _bars(conn, symbol, "ibkr", date(2026, 12, 4), RECORDED)
        await _policy(conn, symbol, "ibkr", "alpaca")  # the symbol row beats the default
        assert await left() == (2, "alpaca, ibkr")
        await conn.execute("DELETE FROM bar_source_policy WHERE symbol = $1", symbol)
        # a later ticker of the name: its own rows are those served after its span was recorded
        await conn.execute(
            "INSERT INTO ticker_event (security_identifier_id, symbol, vendor, ticker, "
            "valid_from, reference_raw_id, evidence, recorded_at) VALUES "
            "(gen_random_uuid(), $1, 'massive', $1, $2, gen_random_uuid(), '{\"a\": 1}', $3)",
            symbol,
            date(2026, 12, 3),
            datetime(2026, 12, 5, tzinfo=UTC),
        )
        assert await left() == (0, None)
        await _bars(conn, symbol, "alpaca", date(2026, 12, 7), datetime(2026, 12, 1, tzinfo=UTC))
        assert await left() == (1, "alpaca")
    finally:
        await transaction.rollback()
        await conn.close()


def test_selectable_raw_follows_the_policy_in_force_for_every_vendor():
    asyncio.run(_scenario())

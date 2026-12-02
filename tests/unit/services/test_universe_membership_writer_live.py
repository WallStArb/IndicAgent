"""The membership writer's capture-gap query (todo 650) on a live database.

The unit tests mock `_CAPTURE_GAP_SQL`; this runs it against the real tables so the policy lookup,
the span join, the file-day and ask evidence and the hold flag are exercised. It reads recorded
history only (the 2026-11 sessions around the Massive archive end and the Alpaca seam) and skips
when no database is reachable or a recorded fact is not present (the CI database holds none).
"""

from __future__ import annotations

from datetime import UTC, date, datetime, time, timedelta

import pytest

from services import universe_membership_writer as w
from src.intelligence.bars.daily_rule import RAW_DAILY_SERIES
from src.intelligence.bars.sessions import nyse_sessions

pytestmark = pytest.mark.requires_db  # CI's DB tests job runs these (todo 676)

asyncpg = pytest.importorskip("asyncpg")

_LIVE_DB_DSN = "postgresql://postgres:postgres@localhost:5432/indicagent"
# Recorded facts (2026-11-28): AAPL holds canonical bars every session; AACO, an eligible
# candidate, has no bar on 2026-11-10 to 13, when Massive day files answered the whole market;
# BIPC's complete Alpaca SIP asks answered no bar after 2026-11-20; CTVA holds Alpaca raw bars
# under an open 1d hold, so canonical has none. These are facts about the data, not invariants:
# when CTVA's hold is released or BIPC is asked again, update the names rather than the guard.
_NAMES = ["AAPL", "AACO", "BIPC", "CTVA"]


async def _gaps(first: date, last: date) -> dict[str, tuple]:
    try:
        conn = await asyncpg.connect(_LIVE_DB_DSN, timeout=3)
    except (OSError, asyncpg.PostgresError):
        pytest.skip("no live database")
    try:
        days = list(nyse_sessions(first, last))
        start = datetime.combine(days[0], time.min, tzinfo=UTC)
        stop = datetime.combine(days[-1] + timedelta(days=1), time.min, tzinfo=UTC)
        series_vendors, series_kinds = zip(*RAW_DAILY_SERIES, strict=True)
        ask_vendors, ask_routes = zip(*w._DAILY_ASK_ROUTES, strict=True)
        rows = await conn.fetch(
            w._CAPTURE_GAP_SQL,
            _NAMES,
            days,
            start,
            stop,
            list(series_vendors),
            list(series_kinds),
            list(ask_vendors),
            list(ask_routes),
            list(w._DAILY_FILE_VENDORS),
        )
        known = await conn.fetchval(
            "SELECT count(DISTINCT symbol) FROM ohlcv_raw WHERE timeframe = '1d' "
            'AND symbol = ANY($1) AND "timestamp" >= $2 AND "timestamp" < $3',
            _NAMES,
            start,
            stop,
        )
    finally:
        await conn.close()
    if not known:
        pytest.skip("the recorded 2026-11 bars are not in this database")
    return {row[0]: tuple(row[1:]) for row in rows}


async def test_a_massive_file_day_answers_a_name_without_a_bar():
    gaps = await _gaps(date(2026, 11, 10), date(2026, 11, 13))
    assert "AAPL" not in gaps  # canonical on every session
    assert "AACO" not in gaps  # no bar, but the day file answered the whole market


async def test_an_answered_empty_ask_passes_and_a_held_name_is_flagged():
    gaps = await _gaps(date(2026, 11, 23), date(2026, 11, 27))
    assert "AAPL" not in gaps
    assert "BIPC" not in gaps  # complete SIP asks covering each day answered no bar
    unasked, underived, held = gaps["CTVA"]
    assert (unasked, held) == (0, True) and underived > 0
    assert w.capture_gap_problem(date(2026, 11, 27), [("CTVA", *gaps["CTVA"])]) is None

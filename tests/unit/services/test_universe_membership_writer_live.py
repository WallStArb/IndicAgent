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
from services.bar_hold import (
    REASON_IDENTITY_DOUBT,
    REASON_SPLIT_DOUBT,
    REASON_UNRESOLVED_LOAD,
)
from src.intelligence.bars.daily_rule import RAW_DAILY_SERIES
from src.intelligence.bars.sessions import nyse_sessions

pytestmark = pytest.mark.requires_db  # CI's DB tests job runs these (todo 676)

asyncpg = pytest.importorskip("asyncpg")

_LIVE_DB_DSN = "postgresql://postgres:postgres@localhost:5432/indicagent"
# Recorded facts (2026-11-28): AAPL holds canonical bars every session; AACO, an eligible
# candidate, has no bar on 2026-11-10 to 13, when Massive day files answered the whole
# market (their load's record is given here);
# CTVA holds raw bars under an open 1d hold, so canonical has none. These are facts about the data,
# not invariants: when CTVA's hold is released, update the name rather than the guard.
_NAMES = ["AAPL", "AACO", "CTVA"]


# Every table the query reads, as a CTE of the same name: the query is judged on these rows alone and
# nothing is written. AAA traded on both days; the others lack a raw bar on the second.
_TABLES = {
    "ticker_event": "SELECT 'massive' AS vendor, s AS symbol, '2020-01-01'::date AS valid_from, "
    "NULL::date AS valid_to, NULL::timestamptz AS retired_at "
    "FROM unnest(ARRAY['AAA', 'THIN', 'GONE']) AS s",
    "market_data_ohlcv": "SELECT s AS symbol, '1d' AS timeframe, t AS \"timestamp\" FROM (VALUES "
    "('AAA', '2026-12-01 05:00+00'::timestamptz), ('AAA', '2026-12-02 05:00+00'), "
    "('THIN', '2026-12-01 05:00+00'), ('GONE', '2026-12-01 05:00+00')) AS v (s, t)",
    "ohlcv_raw": "SELECT symbol, 'massive' AS vendor, 'day_agg' AS kind, timeframe, \"timestamp\" "
    "FROM market_data_ohlcv",
    "bar_source_policy_current": "SELECT 'massive' AS primary_source, '1d' AS timeframe, "
    "NULL::text AS symbol, '2020-01-01'::date AS valid_from, NULL::date AS valid_to",
    "ohlcv_ask_current": "SELECT NULL::text AS symbol, NULL::text AS source, NULL::text AS route, "
    "NULL::text AS timeframe, NULL::timestamptz AS ask_start, NULL::timestamptz AS ask_end, "
    "false AS complete, false AS has_partial WHERE false",
    "bar_hold_current": "SELECT NULL::text AS symbol, NULL::text AS timeframe, "
    "NULL::text AS reason, NULL::date AS first_affected_date WHERE false",
    "ohlcv_feed_load_current": "SELECT 'massive' AS vendor, '1d' AS timeframe, "
    "'2026-12-01'::date AS month, ARRAY['2026-12-01', '2026-12-02']::date[] AS file_days, "
    """'{"GONE": "not listed"}'::jsonb AS unresolved""",
}


def _with_tables(sql: str, **changes: str) -> str:
    ctes = ", ".join(f"{name} AS ({body})" for name, body in (_TABLES | changes).items())
    assert sql.lstrip().startswith("WITH ")
    return f"WITH {ctes}, " + sql.lstrip().removeprefix("WITH ")


async def _judge(**changes: str) -> dict[str, w.CaptureGap]:
    """The guard's query over _TABLES, for the sessions 2026-12-01 and 12-02."""
    try:
        conn = await asyncpg.connect(_LIVE_DB_DSN, timeout=3)
    except (OSError, asyncpg.PostgresError):
        pytest.skip("no live database")
    try:
        rows = await conn.fetch(
            _with_tables(w._CAPTURE_GAP_SQL, **changes),
            ["AAA", "THIN", "GONE"],
            [date(2026, 12, 1), date(2026, 12, 2)],
            datetime(2026, 12, 1, tzinfo=UTC),
            datetime(2026, 12, 3, tzinfo=UTC),
            ["massive"],
            ["day_agg"],
            ["alpaca"],
            ["SIP"],
            ["massive"],
            REASON_IDENTITY_DOUBT,
            REASON_UNRESOLVED_LOAD,
            REASON_SPLIT_DOUBT,
        )
    finally:
        await conn.close()
    return {row[0]: w.CaptureGap(*row) for row in rows}


async def test_an_absent_name_did_not_trade_unless_its_load_left_it_unresolved():
    assert await _judge() == {"GONE": w.CaptureGap("GONE", 0, 0, False, 1)}


async def test_raw_rows_of_a_load_that_was_never_recorded_answer_for_no_name():
    # AAA's raw bar on 12-02 shows the load reached that day; nothing says it finished
    record = _TABLES["ohlcv_feed_load_current"]
    unrecorded = {
        "THIN": w.CaptureGap("THIN", 1, 0, False, 0),
        "GONE": w.CaptureGap("GONE", 1, 0, False, 0),
    }
    assert await _judge(ohlcv_feed_load_current=record + " WHERE false") == unrecorded
    one_day = record.replace("ARRAY['2026-12-01', '2026-12-02']", "ARRAY['2026-12-01']")
    assert await _judge(ohlcv_feed_load_current=one_day) == unrecorded


@pytest.mark.parametrize(
    ("reasons", "held"),
    [("'identity_doubt'", False), ("'unclassified_rescale'", True)],
)
async def test_an_identity_hold_never_excuses_a_raw_bar_that_is_not_canonical(reasons, held):
    gaps = await _judge(
        market_data_ohlcv=_TABLES["market_data_ohlcv"] + " WHERE s <> 'THIN'",
        ohlcv_raw="SELECT 'THIN' AS symbol, 'massive' AS vendor, 'day_agg' AS kind, "
        "'1d' AS timeframe, '2026-12-01 05:00+00'::timestamptz AS \"timestamp\"",
        bar_hold_current=f"SELECT 'THIN' AS symbol, '1d' AS timeframe, {reasons} AS reason, "
        "NULL::date AS first_affected_date",
    )
    assert gaps["THIN"] == w.CaptureGap("THIN", 0, 1, held, 0)


@pytest.mark.parametrize(
    ("unresolved", "file_days", "excused"),
    [
        ('{"THIN": "identity: no identifier"}', "'2026-12-01', '2026-12-02'", True),
        ('{"THIN": "identity: no identifier"}', "'2026-12-02'", False),  # an interrupted load
        ('{"THIN": "unrecorded_split 2026-12-01"}', "'2026-12-01', '2026-12-02'", False),
        ('{"THIN": "excluded from the load"}', "'2026-12-01', '2026-12-02'", False),
        ("{}", "'2026-12-01', '2026-12-02'", False),  # a stale hold
    ],
    ids=["unresolved", "interrupted", "split", "excluded", "stale"],
)
async def test_an_unresolved_load_hold_excuses_only_days_such_a_load_covers(
    unresolved, file_days, excused
):
    record = (
        "SELECT 'massive' AS vendor, '1d' AS timeframe, '2026-12-01'::date AS month, "
        f"ARRAY[{file_days}]::date[] AS file_days, '{unresolved}'::jsonb AS unresolved"
    )
    gaps = await _judge(
        market_data_ohlcv=_TABLES["market_data_ohlcv"] + " WHERE s <> 'THIN'",
        ohlcv_raw="SELECT 'THIN' AS symbol, 'massive' AS vendor, 'day_agg' AS kind, "
        "'1d' AS timeframe, '2026-12-01 05:00+00'::timestamptz AS \"timestamp\"",
        bar_hold_current="SELECT 'THIN' AS symbol, '1d' AS timeframe, 'unresolved_load' AS reason, "
        "NULL::date AS first_affected_date",
        ohlcv_feed_load_current=record,
    )
    assert (gaps["THIN"].held, gaps["THIN"].excused_unresolved) == (excused, excused)


_SPLIT_RECORD = '{"THIN": "unrecorded_split 2026-12-01"}'


def _split_case(first: str, *, file_days: str = "'2026-12-01', '2026-12-02'", unresolved=False):
    """THIN holds a raw bar on 12-01 and no canonical bar, under a split_doubt hold from ``first``
    (and an unresolved_load hold, its load record naming its identity, when ``unresolved``)."""
    record = '{"THIN": "identity: no identifier"}' if unresolved else _SPLIT_RECORD
    holds = f"SELECT 'THIN' AS symbol, '1d' AS timeframe, 'split_doubt' AS reason, '{first}'::date AS first_affected_date"
    if unresolved:
        holds += " UNION ALL SELECT 'THIN', '1d', 'unresolved_load', NULL::date"
    return _judge(
        market_data_ohlcv=_TABLES["market_data_ohlcv"] + " WHERE s <> 'THIN'",
        ohlcv_raw="SELECT 'THIN' AS symbol, 'massive' AS vendor, 'day_agg' AS kind, "
        "'1d' AS timeframe, '2026-12-01 05:00+00'::timestamptz AS \"timestamp\"",
        bar_hold_current=holds,
        ohlcv_feed_load_current="SELECT 'massive' AS vendor, '1d' AS timeframe, "
        f"'2026-12-01'::date AS month, ARRAY[{file_days}]::date[] AS file_days, "
        f"'{record}'::jsonb AS unresolved",
    )


@pytest.mark.parametrize(
    ("first", "file_days", "excused"),
    [
        ("2026-12-01", "'2026-12-01', '2026-12-02'", True),
        ("2026-12-02", "'2026-12-01', '2026-12-02'", False),  # a bar from before the hold
        ("2026-12-01", "'2026-12-02'", False),  # a day in no recorded load
    ],
    ids=["covered", "before_the_hold", "not_loaded"],
)
async def test_a_split_doubt_hold_excuses_only_loaded_days_from_its_first_affected_day(
    first, file_days, excused
):
    gap = (await _split_case(first, file_days=file_days))["THIN"]
    assert (gap.held, gap.excused_split, gap.excused_unresolved) == (excused, excused, False)


async def test_a_split_hold_beside_an_unresolved_one_keeps_the_name_in_both_counts():
    gap = (await _split_case("2026-12-01", unresolved=True))["THIN"]
    assert (gap.held, gap.excused_split, gap.excused_unresolved) == (True, True, True)


@pytest.mark.parametrize(
    ("route", "complete", "answered"),
    [("SIP", "true", True), ("IEX", "true", False), ("SIP", "false", False)],
    ids=["answered", "unselected_route", "incomplete"],
)
async def test_an_empty_ask_answers_only_when_complete_on_a_selected_route(
    route, complete, answered
):
    # THIN's policy vendor is asked name by name and returned no bar on 12-02
    gaps = await _judge(
        bar_source_policy_current=_TABLES["bar_source_policy_current"].replace("massive", "alpaca"),
        market_data_ohlcv=_TABLES["market_data_ohlcv"] + " WHERE s = 'THIN'",
        ohlcv_ask_current="SELECT 'THIN' AS symbol, 'alpaca' AS source, "
        f"'{route}' AS route, '1d' AS timeframe, '2026-12-02 00:00+00'::timestamptz AS ask_start, "
        f"'2026-12-03 00:00+00'::timestamptz AS ask_end, {complete} AS complete, "
        "false AS has_partial",
    )
    assert ("THIN" not in gaps) == answered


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
            "WITH ohlcv_feed_load_current AS ("
            "SELECT 'massive' AS vendor, '1d' AS timeframe, '2026-11-01'::date AS month, "
            "ARRAY['2026-11-10', '2026-11-11', '2026-11-12', '2026-11-13']::date[] AS file_days, "
            "'{}'::jsonb AS unresolved), " + w._CAPTURE_GAP_SQL.lstrip().removeprefix("WITH "),
            _NAMES,
            days,
            start,
            stop,
            list(series_vendors),
            list(series_kinds),
            list(ask_vendors),
            list(ask_routes),
            list(w._DAILY_FILE_VENDORS),
            REASON_IDENTITY_DOUBT,
            REASON_UNRESOLVED_LOAD,
            REASON_SPLIT_DOUBT,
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


async def test_a_held_name_is_flagged():
    gaps = await _gaps(date(2026, 11, 23), date(2026, 11, 27))
    assert "AAPL" not in gaps
    unasked, underived, held, *_ = gaps["CTVA"]
    assert (unasked, held) == (0, True) and underived > 0
    assert w.capture_gap_problem(date(2026, 11, 27), [("CTVA", *gaps["CTVA"])]) is None

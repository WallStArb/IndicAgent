"""The capture universe (todo 650): its SQL shape, its row check, and the live answer."""

from __future__ import annotations

import pytest

from services import capture_universe as cu
from services import universe_membership_writer as w
from src.intelligence.security_type import TYPE_RULE_ID
from src.intelligence.universe_membership import LAST_LIST_DATE, RULE

_LIVE_DB_DSN = "postgresql://postgres:postgres@localhost:5432/indicagent"


@pytest.mark.parametrize("timeframe", cu.TIMEFRAMES)
def test_the_sql_takes_no_parameter_so_either_driver_runs_it(timeframe):
    sql = cu.CAPTURE_UNIVERSE_SQL[timeframe]
    assert "$" not in sql and "%s" not in sql
    assert "is_active" in sql  # every active instrument is captured as well


def test_the_1d_set_is_the_writers_closed_list_bound_to_L_and_the_rules_types():
    sql = cu.CAPTURE_UNIVERSE_SQL["1d"]
    assert w.PLACED_AT_L_SQL.replace("$1", f"DATE '{LAST_LIST_DATE.isoformat()}'") in sql
    assert f"'{TYPE_RULE_ID}'" in sql
    assert all(f"'{kind}'" in sql for kind in RULE.eligible_types)


def test_capture_tickers_maps_each_symbol_to_its_ticker():
    rows = [("AAPL", "AAPL"), ("AAAP~230LKZ04", "AAAP"), ("AAPL", "AAPL")]
    assert cu.capture_tickers(rows) == {"AAPL": "AAPL", "AAAP~230LKZ04": "AAAP"}


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([], "empty"),
        ([("AAA~1", "AAA"), ("AAA~1", "AAB")], "two live tickers"),
        ([("AAA~1", "AAA"), ("AAA~2", "AAA")], "1 tickers would ask for two securities"),
    ],
)
def test_capture_tickers_refuses_an_answer_it_cannot_ask_with(rows, message):
    with pytest.raises(RuntimeError, match=message):
        cu.capture_tickers(rows)


@pytest.mark.requires_db
@pytest.mark.live_db
def test_the_live_sets_hold_the_names_the_guard_needs():
    """Recorded facts (2026-11-29): AAPL is active; AACO is an eligible closed-list candidate with
    no bar since 2026-11-13, kept because the guard needs its empty answer; AAAP~230LKZ04 asks as
    AAAP. Skips without a database or without the stage 2 tables' rows."""
    psycopg = pytest.importorskip("psycopg")
    try:
        conn = psycopg.connect(_LIVE_DB_DSN, connect_timeout=3)
    except psycopg.OperationalError:
        pytest.skip("no live database")
    with conn:
        conn.read_only = True
        sets = {tf: conn.execute(sql).fetchall() for tf, sql in cu.CAPTURE_UNIVERSE_SQL.items()}
    if len(sets["1d"]) < 10_000:
        pytest.skip("the stage 2 closed list is not in this database")
    daily, intraday = cu.capture_tickers(sets["1d"]), cu.capture_tickers(sets["5m"])
    assert daily["AAPL"] == "AAPL" and "AACO" in daily
    assert daily["AAAP~230LKZ04"] == "AAAP"
    assert "AAPL" in intraday and len(intraday) < len(daily)

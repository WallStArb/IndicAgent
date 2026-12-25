"""The instrument flags writer against a real schema: refusal, apply, idempotence, rollback (todo 650)."""

from __future__ import annotations

import csv
import json
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import pytest

from scripts.ops.bars import ops_massive_split_gap as split_gap
from services import instrument_flags_writer as writer
from src.config.apr_read import read_apr_value
from src.intelligence.bars.archive_end import read_archive_end_pin
from src.intelligence.bars.verdict_gate import MONITOR_TYPE, REQUIRED_CHECKS
from src.intelligence.instrument_flags import (
    ActivationSet,
    FlagState,
    last_completed_month_end,
    sessions_since,
)
from src.intelligence.security_type import TYPE_RULE_ID
from src.intelligence.universe_membership import rule_id_for
from tests.integration.db import TEST_DB_NAME, TEST_DB_URL

pytestmark = [pytest.mark.integration, pytest.mark.requires_db]

NOW = datetime.now(UTC)
OFF, DAILY, FULL = (
    FlagState(False, False, False),
    FlagState(True, False, True),
    FlagState(True, True, True),
)


def _bars(conn, symbol: str, day) -> None:
    for tf, hour in (("1d", 0), ("5m", 15), ("15m", 15), ("1h", 15)):
        conn.execute(
            "INSERT INTO market_data_ohlcv (timestamp, symbol, timeframe, open, high, low, close, "
            "volume, vendor, kind) VALUES (%s, %s, %s, 10, 11, 9, 10, 1000, 'massive', 'sip_flat')",
            (datetime(day.year, day.month, day.day, hour, tzinfo=UTC), symbol, tf),
        )


def _gap_file(path: Path, *splits, since=None, generated_at=NOW, unmapped=0) -> None:
    rows = [
        dict.fromkeys(split_gap.FIELDS)
        | {"symbol": s, "execution_date": d, "status": split_gap.UNRECORDED}
        for s, d in splits
    ]
    since = since or read_archive_end_pin().archive_end
    split_gap.write_gap(path, rows, since=since, generated_at=generated_at, unmapped=unmapped)


def _verdicts(conn, symbol: str, failing: tuple[str, ...] = ()) -> None:
    for tf, checks in REQUIRED_CHECKS.items():
        for check in checks:
            conn.execute(
                "INSERT INTO integrity_monitor (evaluated_at, monitor_type, subject, metric_name, "
                "metric_value, passed) VALUES (%s, %s, %s, %s, 0, %s)",
                (
                    NOW - timedelta(hours=1),
                    MONITOR_TYPE,
                    f"{symbol}|{tf}",
                    check,
                    check not in failing,
                ),
            )


def _typed(conn, symbol: str) -> None:
    conn.execute(
        "INSERT INTO security_type (symbol, rule_id, security_type, class_conflict, evidence, "
        "source) VALUES (%s, %s, 'CS', false, '{}'::jsonb, 'test')",
        (symbol, TYPE_RULE_ID),
    )


@pytest.fixture()
def world(tmp_path: Path):
    """TIER and LOW are current, judged members (TIER in the 5m tier); GONE is active and left.
    The whole fixture lives in one transaction that is rolled back."""
    conn = psycopg.connect(TEST_DB_URL)
    assert conn.execute("SELECT current_database()").fetchone()[0] == TEST_DB_NAME
    tag = uuid.uuid4().hex[:6].upper()
    names = {role: f"ZZ{role}{tag}" for role in ("TIER", "LOW", "GONE")}
    for role, symbol in names.items():
        on = role == "GONE"
        conn.execute(
            "INSERT INTO instruments (symbol, base, is_active, compute_eligible, compute_eligible_1d, "
            'contract_details) VALUES (%s, %s, %s, %s, %s, \'{"asset_class": "equity"}\'::jsonb)',
            (symbol, symbol, on, on, on),
        )
        _typed(conn, symbol)
    as_of = last_completed_month_end(NOW)
    conn.execute(
        "INSERT INTO universe_membership_build (as_of, rule_id, n_members) VALUES (%s, %s, 2)",
        (as_of, rule_id_for(as_of)),
    )
    for role in ("TIER", "LOW"):
        conn.execute(
            "INSERT INTO universe_membership (as_of, symbol, security_type, median_dollar_volume, "
            "close, sessions, entered, tier_5m) VALUES (%s, %s, 'CS', 1e8, 10, 60, true, %s)",
            (as_of, names[role], role == "TIER"),
        )
        for day in [as_of, *sessions_since(as_of, NOW)]:
            _bars(conn, names[role], day)
        _verdicts(conn, names[role])
    conn.execute(
        "INSERT INTO instruments (symbol, base, is_active, contract_details) "
        'SELECT x, x, false, \'{"asset_class": "equity"}\'::jsonb FROM config_state, '
        "jsonb_array_elements_text(config_value::jsonb) AS x WHERE config_key = %s "
        "ON CONFLICT DO NOTHING",
        (writer.EXCLUDED_NAMES_KEY,),
    )
    gap = tmp_path / "gap.csv"
    _gap_file(gap)
    try:
        yield conn, names, gap
    finally:
        conn.rollback()
        conn.close()


def _flags(conn, names) -> dict[str, FlagState]:
    current = writer.load_current(conn)
    return {role: current[symbol] for role, symbol in names.items()}


def _changes(plan, names) -> dict[str, tuple[FlagState, FlagState]]:
    return {r: plan.changes[s] for r, s in names.items() if s in plan.changes}


def test_apply_moves_the_flags_records_the_prior_values_and_rolls_back(world):
    conn, names, gap = world
    plan = writer.build_plan(conn, NOW, gap)
    assert plan.refusals == []
    assert plan.activation_set is ActivationSet.TIER_5M  # the seeded APR value
    run_id = writer.write_changes(conn, plan.changes, plan.as_of, plan.activation_set)
    after = _flags(conn, names)
    assert after == {"TIER": FULL, "LOW": OFF, "GONE": FlagState(True, False, False)}

    assert _changes(writer.build_plan(conn, NOW, gap), names) == {}  # idempotent

    undo = writer.rollback_changes(conn, run_id)
    writer.write_changes(conn, undo, plan.as_of, writer.rollback_reason(run_id))
    assert _flags(conn, names) == {"TIER": OFF, "LOW": OFF, "GONE": FULL}


def test_a_non_member_the_build_could_not_judge_keeps_its_flags(world):
    conn, names, gap = world
    untyped = f"ZZUNT{uuid.uuid4().hex[:6].upper()}"
    conn.execute(
        "INSERT INTO instruments (symbol, base, is_active, compute_eligible, compute_eligible_1d, "
        'contract_details) VALUES (%s, %s, true, true, true, \'{"asset_class": "equity"}\'::jsonb)',
        (untyped, untyped),
    )
    plan = writer.build_plan(conn, NOW, gap)
    assert untyped not in plan.changes and untyped in plan.unjudged_kept
    assert names["GONE"] in plan.changes  # a typed name that left is still cleared


def test_a_restarted_identity_span_does_not_read_as_leaving(world):
    conn, names, gap = world
    symbol = names["GONE"]
    as_of = last_completed_month_end(NOW)
    raw, identifier = uuid.uuid4(), uuid.uuid4()
    conn.execute(
        "INSERT INTO reference_raw (reference_raw_id, vendor, endpoint, request_key, page, "
        "http_status, body, served_at, manifest_path, manifest_line, file_path, file_sha256, url) "
        "VALUES (%s, 'massive', 'events', %s, 1, 200, '{}'::jsonb, now(), 'test', 1, 'test', %s, 'https://test')",
        (raw, symbol, "0" * 64),
    )
    conn.execute(
        "INSERT INTO security_identifier (security_identifier_id, symbol, scheme, value, "
        "valid_from, reference_raw_id) VALUES (%s, %s, 'cik_ticker', %s, %s, %s)",
        (identifier, symbol, f"0000000001:{symbol}", as_of - timedelta(days=30), raw),
    )
    conn.execute(
        "INSERT INTO ticker_event (security_identifier_id, symbol, vendor, ticker, valid_from, "
        "reference_raw_id, evidence) VALUES (%s, %s, 'massive', %s, %s, %s, '{\"a\": 1}'::jsonb)",
        (identifier, symbol, symbol, as_of - timedelta(days=30), raw),
    )
    assert symbol in writer.build_plan(conn, NOW, gap).changes  # no earlier bar: a new listing
    _bars(conn, symbol, as_of - timedelta(days=60))
    plan = writer.build_plan(conn, NOW, gap)
    assert symbol not in plan.changes and symbol in plan.unjudged_kept


def test_more_clears_than_the_limit_refuse(world):
    # the key comes from migration 705: an absent row would leave the default and fail here
    conn, _, gap = world
    conn.execute(
        "UPDATE config_state SET config_value = '0' WHERE config_key = %s",
        (writer.MAX_CLEARED_KEY,),
    )
    assert any("would lose a flag" in r for r in writer.build_plan(conn, NOW, gap).refusals)


def test_the_members_choice_activates_the_low_member_for_daily_only(world):
    conn, names, gap = world
    plan = writer.build_plan(conn, NOW, gap, ActivationSet.MEMBERS)
    assert _changes(plan, names)["LOW"] == (OFF, DAILY)


def _exclude(conn, value: str) -> None:
    conn.execute(
        "UPDATE config_state SET config_value = %s WHERE config_key = %s",
        (value, writer.EXCLUDED_NAMES_KEY),
    )


def test_an_excluded_name_is_granted_nothing_and_keeps_is_active(world):
    conn, names, gap = world
    conn.execute("UPDATE instruments SET is_active = true WHERE symbol = %s", (names["TIER"],))
    assert _changes(writer.build_plan(conn, NOW, gap), names)["TIER"][1] == FULL
    _exclude(conn, json.dumps([names["TIER"]]))
    plan = writer.build_plan(conn, NOW, gap)
    assert names["TIER"] not in plan.changes
    assert plan.gated.held[names["TIER"]] == ["1d:excluded until the owner rules"]


def test_an_excluded_name_without_an_instruments_row_raises(world):
    conn, _, gap = world
    _exclude(conn, '["ZZNOSUCHNAME"]')
    with pytest.raises(ValueError, match="ZZNOSUCHNAME"):
        writer.build_plan(conn, NOW, gap)


def test_without_the_exclusion_list_no_active_name_is_granted_and_the_run_refuses(world):
    conn, names, gap = world
    conn.execute("UPDATE instruments SET is_active = true WHERE symbol = %s", (names["TIER"],))
    conn.execute("DELETE FROM config_state WHERE config_key = %s", (writer.EXCLUDED_NAMES_KEY,))
    plan = writer.build_plan(conn, NOW, gap)
    assert names["TIER"] not in plan.changes
    assert any(writer.EXCLUDED_NAMES_KEY in r for r in plan.refusals)


def test_the_migration_seeds_the_27_names_of_the_ledger(world):
    conn, _, _ = world
    with conn.cursor() as cur:
        seeded = read_apr_value(cur, writer.EXCLUDED_NAMES_KEY)
    assert len(set(seeded)) == 27 and {"SNOW", "PINS", "MNA"} <= set(seeded)


def test_an_accepted_month_is_recorded_and_waives_only_the_membership_staleness(world):
    conn, names, gap = world
    accepted = last_completed_month_end(NOW)
    late = NOW + timedelta(days=40)
    refused = writer.build_plan(conn, late, gap).refusals
    kept = writer.build_plan(conn, late, gap, accept_month=accepted).refusals
    assert (
        [r for r in refused if r not in kept]
        == [r for r in refused if r.startswith("stale membership build")]
        != []
    )
    assert any(r.startswith("stale 1d bars") for r in kept)
    plan = writer.build_plan(conn, NOW, gap)
    run_id = writer.write_changes(conn, plan.changes, plan.as_of, "tier_5m", accepted)
    recorded = conn.execute(
        "SELECT DISTINCT accepted_month FROM instrument_flag_change WHERE run_id = %s", (run_id,)
    ).fetchall()
    assert recorded == [(accepted,)]


def test_a_failing_verdict_and_an_unrecorded_split_each_hold_the_name(world):
    conn, names, gap = world
    _gap_file(gap, (names["TIER"], "2026-12-02"))
    held = writer.build_plan(conn, NOW, gap).gated.held[names["TIER"]]
    assert held == ["1d:unrecorded_split 2026-12-02"]
    _gap_file(gap)
    conn.execute(
        "UPDATE integrity_monitor SET passed = false WHERE subject = %s AND metric_name = %s",
        (f"{names['TIER']}|1d", "split_continuity"),
    )
    plan = writer.build_plan(conn, NOW, gap)
    assert plan.gated.held[names["TIER"]] == ["1d:split_continuity failed"]
    assert names["TIER"] not in plan.changes


@pytest.mark.parametrize("timeframe", ["1d", "5m"])
def test_an_identity_hold_withholds_every_grant(world, timeframe):
    conn, names, gap = world
    conn.execute(
        "INSERT INTO bar_hold (symbol, timeframe, reason, detail, recorded_by) "
        "VALUES (%s, %s, 'identity_doubt', '{}'::jsonb, 'test')",
        (names["TIER"], timeframe),
    )
    plan = writer.build_plan(conn, NOW, gap)
    assert names["TIER"] not in plan.changes
    assert "identity_doubt" in plan.gated.held[names["TIER"]]


def test_the_names_file_lists_every_asked_or_held_name_with_its_reasons(world, tmp_path):
    conn, names, gap = world
    _gap_file(gap, (names["TIER"], "2026-12-02"))
    out = tmp_path / "names.csv"
    writer.write_names(writer.build_plan(conn, NOW, gap), out)
    with out.open(newline="") as handle:
        rows = {row["symbol"]: row for row in csv.DictReader(handle)}
    assert names["LOW"] not in rows
    tier, gone = rows[names["TIER"]], rows[names["GONE"]]
    assert (tier["asked"], tier["granted"]) == (
        "+is_active +compute_eligible +compute_eligible_1d",
        "",
    )
    assert tier["held"] == "1d:unrecorded_split 2026-12-02"
    assert gone["granted"] == "-compute_eligible -compute_eligible_1d"


def _gap_refusals(conn, gap) -> list[str]:
    return [r for r in writer.build_plan(conn, NOW, gap).refusals if "split gap" in r]


def test_the_split_gap_file_is_judged_on_what_it_says_not_on_its_mtime(world):
    conn, _, gap = world
    end = read_archive_end_pin().archive_end
    assert _gap_refusals(conn, None)
    _gap_file(gap, since=end)
    assert _gap_refusals(conn, gap) == []
    _gap_file(gap, generated_at=NOW - timedelta(days=9))
    assert "stale" in _gap_refusals(conn, gap)[0]
    _gap_file(gap, generated_at=NOW + timedelta(hours=1))
    assert "future" in _gap_refusals(conn, gap)[0]
    _gap_file(gap, since=end + timedelta(days=1))
    assert "archive end" in _gap_refusals(conn, gap)[0]


def test_a_split_gap_file_without_its_metadata_raises(world):
    conn, _, gap = world
    gap.write_text("symbol,execution_date\n")
    with pytest.raises(ValueError, match="ops_massive_split_gap"):
        writer.build_plan(conn, NOW, gap)


@pytest.mark.parametrize("timeframe", ["1d", "5m"])
def test_a_hole_behind_a_current_last_bar_withholds_the_grant(world, timeframe):
    conn, names, gap = world
    days = sessions_since(last_completed_month_end(NOW), NOW)
    if not days:
        pytest.skip("no completed session since the month-end yet")
    conn.execute(
        "DELETE FROM market_data_ohlcv WHERE symbol = %s AND timeframe = %s "
        "AND timestamp >= %s AND timestamp < %s",
        (names["TIER"], timeframe, days[0], days[0] + timedelta(days=1)),
    )
    plan = writer.build_plan(conn, NOW, gap)
    assert f"{timeframe}:bars_complete" in plan.gated.held[names["TIER"]][0]
    new = plan.changes.get(names["TIER"], (OFF, OFF))[1]
    assert new == (OFF if timeframe == "1d" else DAILY)


def test_verdicts_missing_on_most_names_refuse_the_run(world):
    conn, names, gap = world
    conn.execute("DELETE FROM integrity_monitor WHERE subject = %s", (f"{names['TIER']}|5m",))
    refusals = writer.build_plan(conn, NOW, gap).refusals
    assert [r.split(":")[0] for r in refusals] == ["missing or stale 5m verdicts"]


def test_bars_a_month_old_refuse_the_run(world):
    conn, names, gap = world
    late = NOW + timedelta(days=20)
    problems = writer.build_plan(conn, late, gap).refusals
    assert any(p.startswith("stale 1d bars") for p in problems)
    assert any(p.startswith("stale 5m bars") for p in problems)


def test_an_unset_apr_key_refuses(world):
    conn, _, gap = world
    conn.execute("DELETE FROM config_state WHERE config_key = %s", (writer.MIN_CURRENT_SHARE_KEY,))
    assert any(
        writer.MIN_CURRENT_SHARE_KEY in r for r in writer.build_plan(conn, NOW, gap).refusals
    )


def test_a_rollback_refuses_when_a_flag_moved_since(world):
    conn, names, gap = world
    plan = writer.build_plan(conn, NOW, gap)
    run_id = writer.write_changes(conn, plan.changes, plan.as_of, plan.activation_set)
    conn.execute(
        "UPDATE instruments SET compute_eligible = false WHERE symbol = %s", (names["TIER"],)
    )
    with pytest.raises(RuntimeError, match=names["TIER"]):
        writer.rollback_changes(conn, run_id)
    with pytest.raises(RuntimeError, match="no recorded change"):
        writer.rollback_changes(conn, uuid.uuid4())


def test_a_rollback_run_is_never_rolled_back(world):
    conn, _, gap = world
    plan = writer.build_plan(conn, NOW, gap)
    run_id = writer.write_changes(conn, plan.changes, plan.as_of, plan.activation_set)
    undo = writer.rollback_changes(conn, run_id)
    undo_id = writer.write_changes(conn, undo, plan.as_of, writer.rollback_reason(run_id))
    with pytest.raises(RuntimeError, match="is itself a rollback"):
        writer.rollback_changes(conn, undo_id)

"""The instrument flags derived from current membership, bar freshness and verdicts (todo 650)."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from src.intelligence.instrument_flags import (
    ActivationSet,
    FlagState,
    bar_session,
    changed,
    current_share_problems,
    gate_flags,
    last_completed_month_end,
    membership_problems,
    missing_session_reasons,
    sessions_since,
    stale_reasons,
    target_flags,
    verdict_share_problems,
)
from src.intelligence.universe_membership import RULE_ID

OFF = FlagState(False, False, False)
ACTIVE = FlagState(True, False, False)
DAILY = FlagState(True, False, True)
FULL = FlagState(True, True, True)

# TIER and LOW are members, only TIER is in the 5m tier; GONE left the membership.
MEMBERS = {"TIER": True, "LOW": False}


def _targets(current, activation_set=ActivationSet.TIER_5M):
    return target_flags(current, MEMBERS, activation_set)


def test_the_tier_choice_activates_the_tier_and_leaves_an_inactive_low_member_off():
    assert _targets({"TIER": OFF, "LOW": OFF}) == {"TIER": FULL, "LOW": OFF}


def test_the_members_choice_activates_every_member_and_keeps_compute_to_the_tier():
    assert _targets({"TIER": OFF, "LOW": OFF}, ActivationSet.MEMBERS) == {
        "TIER": FULL,
        "LOW": DAILY,
    }


def test_an_active_low_member_is_daily_only_under_either_choice():
    for choice in ActivationSet:
        assert _targets({"TIER": FULL, "LOW": FULL}, choice)["LOW"] == DAILY


def test_a_name_that_left_the_membership_loses_compute_and_never_is_active():
    assert _targets({"TIER": FULL, "LOW": DAILY, "GONE": FULL})["GONE"] == ACTIVE


def test_an_inactive_name_outside_the_membership_stays_off():
    assert _targets({"TIER": OFF, "LOW": OFF, "DEAD": OFF})["DEAD"] == OFF


def test_a_member_without_an_instruments_row_raises():
    with pytest.raises(ValueError, match="LOW"):
        _targets({"TIER": OFF})


def test_a_name_not_ready_on_1d_is_not_activated_and_gets_nothing():
    plan = gate_flags({"A": OFF}, {"A": FULL}, {"A": ["1d stale"]}, {"A": ["1d stale"]})
    assert plan.desired == {"A": OFF}
    assert plan.held == {"A": ["1d stale"]}


def test_a_name_ready_on_1d_only_is_activated_without_the_intraday_flag():
    plan = gate_flags({"A": OFF}, {"A": FULL}, {}, {"A": ["5m stale"]})
    assert plan.desired == {"A": DAILY}
    assert plan.held == {"A": ["5m stale"]}


def test_a_flag_already_held_survives_a_failing_gate_and_is_reported():
    plan = gate_flags({"A": FULL}, {"A": FULL}, {"A": ["1d stale"]}, {"A": ["5m stale"]})
    assert plan.desired == {"A": FULL}
    assert plan.held == {}
    assert plan.kept_unready == {"A": ["1d stale", "5m stale"]}


def test_an_active_name_failing_the_1d_gate_is_not_granted_compute_1d():
    plan = gate_flags({"A": ACTIVE}, {"A": DAILY}, {"A": ["1d stale"]}, {})
    assert plan.desired == {"A": ACTIVE}


def test_the_gate_never_blocks_a_clear():
    plan = gate_flags({"A": FULL}, {"A": ACTIVE}, {"A": ["1d stale"]}, {"A": ["5m stale"]})
    assert plan.desired == {"A": ACTIVE}
    assert not plan.held and not plan.kept_unready


def test_changed_lists_only_the_rows_that_move():
    assert changed({"A": OFF, "B": FULL}, {"A": DAILY, "B": FULL}) == {"A": (OFF, DAILY)}


def test_a_second_run_after_the_first_changes_nothing():
    current = {"TIER": OFF, "LOW": FULL, "GONE": FULL}
    first = gate_flags(current, _targets(current), {}, {}).desired
    assert changed(first, gate_flags(first, _targets(first), {}, {}).desired) == {}


def test_a_canonical_1d_stamp_is_its_utc_date():
    assert bar_session("1d", datetime(2026, 12, 22, tzinfo=UTC)) == date(2026, 12, 22)


def test_an_intraday_stamp_is_its_new_york_date():
    assert bar_session("5m", datetime(2026, 12, 23, 0, 55, tzinfo=UTC)) == date(2026, 12, 22)


SESSIONS = [date(2026, 12, d) for d in (18, 21, 22, 23, 24)]


def test_stale_reasons_allow_the_lag_and_name_the_timeframe_beyond_it():
    last = {
        ("OK", "1d"): datetime(2026, 12, 22, tzinfo=UTC),
        ("OLD", "1d"): datetime(2026, 12, 21, tzinfo=UTC),
    }
    reasons = stale_reasons(last, ["OK", "OLD", "NONE"], ["1d"], SESSIONS, max_lag=2)
    assert set(reasons) == {"OLD", "NONE"}
    assert "2026-12-21" in reasons["OLD"][0] and reasons["OLD"][0].startswith("1d:bars_current")
    assert "no bar" in reasons["NONE"][0]


def test_stale_reasons_refuse_a_calendar_with_no_session():
    with pytest.raises(ValueError, match="session"):
        stale_reasons({}, ["A"], ["1d"], [], max_lag=2)


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        (datetime(2026, 12, 25, 2, tzinfo=UTC), date(2026, 11, 30)),
        (datetime(2026, 12, 31, 15, tzinfo=UTC), date(2026, 11, 30)),  # before that close
        (datetime(2026, 12, 31, 22, tzinfo=UTC), date(2026, 12, 31)),
        (datetime(2027, 1, 1, 12, tzinfo=UTC), date(2026, 12, 31)),
    ],
)
def test_last_completed_month_end(now, expected):
    assert last_completed_month_end(now) == expected


_LEDGER = [(date(2026, 10, 30), RULE_ID)]


def test_a_current_consistent_build_has_no_problem():
    assert membership_problems(_LEDGER, 2, 2, date(2026, 10, 30)) == []


def test_a_build_one_month_behind_is_refused():
    (problem,) = membership_problems(_LEDGER, 2, 2, date(2026, 11, 30))
    assert "2026-10-30" in problem and "2026-11-30" in problem


def test_an_accepted_month_waives_only_the_staleness_of_that_month():
    october, november = date(2026, 10, 30), date(2026, 11, 30)
    assert membership_problems(_LEDGER, 2, 2, november, accept_month=october) == []
    (partial,) = membership_problems(_LEDGER, 3, 2, november, accept_month=october)
    assert "2 rows" in partial


def test_an_accepted_month_that_is_not_the_latest_build_is_refused():
    problems = membership_problems(
        _LEDGER, 2, 2, date(2026, 11, 30), accept_month=date(2026, 9, 30)
    )
    assert any("accepted month 2026-09-30" in p for p in problems)
    assert any("stale membership build" in p for p in problems)


def test_a_partial_or_empty_build_is_refused():
    assert "2 rows" in membership_problems(_LEDGER, 3, 2, date(2026, 10, 30))[0]
    assert membership_problems(_LEDGER, 0, 0, date(2026, 10, 30))
    assert membership_problems([], 0, 0, date(2026, 10, 30))


def test_a_build_off_its_rule_schedule_is_refused():
    assert "rule" in membership_problems([(date(2026, 10, 30), "x")], 2, 2, date(2026, 10, 30))[0]


def test_the_current_share_refuses_below_the_floor_and_passes_at_it():
    stale = {"A": ["1d:bars_current no bar"]}
    assert current_share_problems({"1d": ["A", "B"]}, stale, 0.5) == []
    (problem,) = current_share_problems({"1d": ["A", "B"]}, stale, 0.51)
    assert "1 of 2" in problem and "1d" in problem


def test_the_current_share_counts_only_that_timeframes_reasons():
    stale = {"A": ["5m:bars_current no bar"]}
    assert current_share_problems({"1d": ["A"]}, stale, 1.0) == []


def test_the_current_share_refuses_an_empty_target():
    assert current_share_problems({"1d": []}, {}, 0.5)


def test_the_current_share_counts_a_name_with_a_hole_as_behind():
    holes = {
        "A": ["1d:bars_complete no bar on 1 of 3 sessions since the month-end, first 2026-12-04"]
    }
    (problem,) = current_share_problems({"1d": ["A", "B"]}, holes, 0.95)
    assert "1 of 2" in problem


def test_sessions_since_reach_past_the_21_day_window_to_the_month_end():
    days = sessions_since(date(2026, 10, 30), datetime(2026, 12, 24, 12, tzinfo=UTC))
    assert (days[0], days[-1], len(days)) == (date(2026, 11, 2), date(2026, 12, 23), 37)


def test_a_hole_inside_the_span_holds_the_name_on_that_timeframe():
    days = [date(2026, 12, d) for d in (1, 2, 3)]
    held = {
        ("WHOLE", "1d"): days,
        ("WHOLE", "5m"): days,
        ("HOLE", "1d"): days,
        ("HOLE", "5m"): [days[0], days[2]],
    }
    reasons = missing_session_reasons(held, ["WHOLE", "HOLE", "NONE"], ["1d", "5m"], days)
    assert reasons["HOLE"] == [
        "5m:bars_complete no bar on 1 of 3 sessions since the month-end, first 2026-12-02"
    ]
    assert len(reasons["NONE"]) == 2 and "WHOLE" not in reasons


@pytest.mark.parametrize("state", ["missing", "stale (verdict 40.0h old, older than 30h)"])
def test_missing_or_stale_verdicts_below_the_share_refuse_their_timeframe(state):
    verdicts = {"A": [f"5m:slot_coverage {state}", f"5m:digest_fresh {state}"]}
    targets = {"1d": ["A", "B"], "5m": ["A", "B"]}
    (problem,) = verdict_share_problems(targets, verdicts, 0.95)
    assert problem.startswith("missing or stale 5m verdicts: 1 of 2")
    assert verdict_share_problems(targets, verdicts, 0.5) == []


def test_a_failed_verdict_is_a_finding_and_never_refuses_the_run():
    assert verdict_share_problems({"1d": ["A"]}, {"A": ["1d:split_continuity failed"]}, 0.95) == []


def test_a_non_member_that_could_not_be_judged_keeps_its_flags():
    flagged = FlagState(True, True, True)
    current = {"UNTYPED": flagged, "LEFT": flagged}
    targets = target_flags(current, {}, ActivationSet.TIER_5M, unjudged={"UNTYPED"})
    assert targets == {"UNTYPED": flagged, "LEFT": FlagState(True, False, False)}

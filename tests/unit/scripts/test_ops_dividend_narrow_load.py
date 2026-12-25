from datetime import date

import pytest

from scripts.ops import ops_dividend_narrow_load as load

U = ("unproven_group",)
CADENCE = ("cadence_gap",)


def d(day: int, month: int = 1) -> date:
    return date(2020, month, day)


def event(amount: float) -> load.Event:
    return load.Event(amount, 10.0, None, ("r",))


def known(claim: load.Claim) -> set[date]:
    first, last, _ = claim
    days = (date.fromordinal(n) for n in range(first.toordinal(), last.toordinal() + 1))
    return {day for day in days if load.knows(claim, day)}


@pytest.mark.parametrize("day", [d(1), d(10), d(12), d(15), d(20), d(28)])
def test_opening_a_day_makes_exactly_that_day_newly_known(day):
    claim = (d(5), d(20), ((d(10), d(15), CADENCE),))
    assert known(load.open_days(claim, [day])) == known(claim) | {day}


def test_days_without_a_claim_are_known_alone():
    assert known(load.open_days(None, [d(3), d(4), d(9)])) == {d(3), d(4), d(9)}


def test_the_narrow_plan_keeps_every_row_it_is_not_told_to_change():
    stored = {("A", d(2)): event(1.0), ("A", d(8)): event(1.0), ("OLD", d(3)): event(1.0)}
    planned = {("A", d(2)): event(2.0), ("A", d(8)): event(0.5), ("A", d(25)): event(1.0)}
    claims = {"A": (d(1), d(20), ())}
    v2 = {"A": (d(1), d(28), ())}
    plan = load.plan_narrow(stored, planned, set(), claims, v2)
    assert (plan.delete, plan.replace, plan.insert) == ([], [("A", d(2))], [("A", d(25))])
    assert plan.claims == {"A": (d(1), d(25), ((d(21), d(24), U),))}


def test_a_day_v2_does_not_know_is_stored_but_not_claimed():
    plan = load.plan_narrow({}, {("A", d(2)): event(1.0)}, set(), {}, {})
    assert plan.insert == [("A", d(2))] and plan.claims == {}


def test_only_a_stored_row_is_deleted_and_never_a_planned_one():
    stored = {("A", d(2)): event(1.0)}
    plan = load.plan_narrow(stored, {}, {("A", d(2)), ("A", d(9))}, {}, {})
    assert plan.delete == [("A", d(2))]
    with pytest.raises(ValueError, match="both deleted and planned"):
        load.plan_narrow(stored, {("A", d(2)): event(1.0)}, {("A", d(2))}, {}, {})


def test_a_deleted_day_v2_does_not_know_becomes_unknown():
    stored = {("A", d(2)): event(1.0), ("A", d(8)): event(1.0)}
    claims = {"A": (d(1), d(20), ())}
    v2 = {"A": (d(1), d(20), ((d(2), d(2), U),))}
    plan = load.plan_narrow(stored, {}, set(stored), claims, v2)
    assert plan.claims == {"A": (d(1), d(20), ((d(2), d(2), ("ambiguous_owner",)),))}

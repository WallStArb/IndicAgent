"""The spec's eligibility predicate over stored membership facts (per-strategy universe design,
approach A; 442 universe proposal page 1)."""

import datetime as dt

import pytest
from pydantic import ValidationError

from src.intelligence.research import membership
from src.intelligence.research.spec import Eligibility, PanelSpec

D = dt.date
JAN, FEB, MAR = D(2024, 1, 31), D(2024, 2, 29), D(2024, 3, 28)
STOCKS = Eligibility(
    types=["CS", "ADRC"], dollar_volume_enter=1e6, dollar_volume_exit=5e5, min_close=1.0
)


def _row(as_of, symbol, security_type="CS", dollar=2e6, close=10.0):
    return (as_of, symbol, security_type, dollar, close)


def test_only_the_declared_types_stay():
    rows = [_row(JAN, "A"), _row(JAN, "B", "ADRC"), _row(JAN, "SPY", "ETF")]
    got = membership.eligible_members(rows, [JAN], **STOCKS.model_dump())
    assert got == {JAN: frozenset({"A", "B"})}


def test_a_name_enters_at_the_entry_floor_stays_at_the_exit_floor_and_resets_on_leaving():
    rows = [
        _row(JAN, "A", dollar=7e5),  # between the floors: not an entrant
        _row(FEB, "A", dollar=2e6),
        _row(MAR, "A", dollar=7e5),  # between the floors: stays
        _row(JAN, "B", dollar=2e6),
        _row(MAR, "B", dollar=7e5),  # no FEB row: state reset, an entrant again
    ]
    got = membership.eligible_members(rows, [JAN, FEB, MAR], **STOCKS.model_dump())
    assert got == {JAN: frozenset({"B"}), FEB: frozenset({"A"}), MAR: frozenset({"A"})}


def test_min_close_gates_the_month():
    spec = STOCKS.model_copy(update={"min_close": 5.0})
    got = membership.eligible_members([_row(JAN, "A", close=4.0)], [JAN], **spec.model_dump())
    assert got == {JAN: frozenset()}


@pytest.mark.parametrize(
    "change",
    [
        {"dollar_volume_enter": 5e5, "dollar_volume_exit": 2e5},  # below what the table stores
        {"min_close": 0.5},
        {"dollar_volume_exit": 2e6},  # exit above entry
        {"types": []},
        {"types": ["CS", "PFD"]},
    ],
)
def test_a_predicate_the_table_cannot_answer_is_refused(change):
    values = STOCKS.model_dump() | change
    with pytest.raises(ValidationError):
        Eligibility.model_validate(values)


def _panel(**extra):
    return {
        "universe": "universe_membership",
        "tf": "1d",
        "bars_per_session": 1,
        "start": "2020-01-01",
        "end_exclusive": "2021-01-01",
    } | extra


def test_eligibility_belongs_to_the_daily_membership_universes():
    block = STOCKS.model_dump()
    assert PanelSpec.model_validate(_panel(eligibility=block)).eligibility == STOCKS
    for universe, bps in (("compute_eligible_1d", 1), ("universe_membership_5m", 78)):
        with pytest.raises(ValidationError):
            PanelSpec.model_validate(
                _panel(eligibility=block, universe=universe, bars_per_session=bps, tf="1d")
            )


def test_types_have_one_canonical_order():
    swapped = STOCKS.model_dump() | {"types": ["ADRC", "CS"]}
    assert Eligibility.model_validate(swapped) == Eligibility.model_validate(STOCKS.model_dump())


def test_a_months_members_read_only_facts_dated_at_or_before_it():
    """Point in time: cutting the facts after any month-end leaves that month and every earlier
    one as they were, whatever the later rows say."""
    built = [JAN, FEB, MAR]
    rows = [
        _row(JAN, "A", dollar=2e6),
        _row(FEB, "A", dollar=7e5),
        _row(FEB, "B", dollar=2e6),
        _row(MAR, "A", dollar=1e3),
        _row(MAR, "B", "ETF"),
        _row(MAR, "C", dollar=9e9),
    ]
    full = membership.eligible_members(rows, built, **STOCKS.model_dump())
    for i, cut in enumerate(built, start=1):
        known = [r for r in rows if r[0] <= cut]
        got = membership.eligible_members(known, built[:i], **STOCKS.model_dump())
        assert got == {as_of: full[as_of] for as_of in built[:i]}

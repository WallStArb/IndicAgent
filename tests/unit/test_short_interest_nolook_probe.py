"""The no-look probes of the short interest family on fixtures; no database."""

from __future__ import annotations

from datetime import date

from scripts.research.short_interest_nolook_probe import (
    coverage,
    member_values,
    month_end_members,
    ratio_check,
    tied_keys,
    visible,
)

# settled 2020-01-15, published 2020-01-27: available at the end of the 27th = the 28th at 00:00
FIRST = (date(2020, 1, 15), date(2020, 1, 28), 2.0)
SECOND = (date(2020, 1, 31), date(2020, 2, 11), 3.0)


def test_month_end_members_keeps_the_last_day_of_each_month() -> None:
    members = {
        date(2020, 1, 30): {"A"},
        date(2020, 1, 31): {"A", "B"},
        date(2020, 2, 28): {"B"},
    }
    assert month_end_members(members) == {date(2020, 1, 31): {"A", "B"}, date(2020, 2, 28): {"B"}}


def test_a_figure_is_invisible_before_the_end_of_its_publication_day() -> None:
    assert visible([FIRST], date(2020, 1, 26), 45) == []
    assert visible([FIRST], date(2020, 1, 27), 45) == [FIRST]


def test_staleness_bound_is_calendar_days_to_the_next_day() -> None:
    assert visible([FIRST], date(2020, 2, 28), 45) == [FIRST]  # 45 days to Feb 29
    assert visible([FIRST], date(2020, 2, 29), 45) == []  # 46 days to Mar 1


def test_the_change_member_needs_a_positive_previous_figure() -> None:
    assert member_values([FIRST, SECOND], date(2020, 2, 20), 45) == (True, True)
    assert member_values([FIRST], date(2020, 2, 20), 45) == (True, False)
    zero = (date(2019, 12, 31), date(2020, 1, 14), 0.0)
    assert member_values([zero, FIRST], date(2020, 2, 20), 45) == (True, False)
    assert member_values([], date(2020, 2, 20), 45) == (False, False)


def test_coverage_counts_universe_name_months_by_year() -> None:
    members = {date(2020, 2, 28): {"A", "B"}}
    result = coverage(members, {"A": [FIRST, SECOND]}, 45)
    assert result["name_months"] == 2
    assert result["s1_share"] == 0.5
    assert result["years"]["2020"] == {"name_months": 2, "s1_share": 0.5, "s2_share": 0.5}


def test_ratio_check_counts_rows_within_tolerance_and_zero_volume() -> None:
    result = ratio_check([(100, 50, 2.0), (100, 50, 2.5), (10, 0, 0.0)], 0.01)
    assert result["rows_with_volume"] == 2
    assert result["rows_zero_volume"] == 1
    assert result["within_tolerance"] == 1
    assert result["largest_gap"] == 0.5


def test_tied_keys_counts_two_tickers_on_one_symbol_and_date() -> None:
    keys = [
        ("A", date(2020, 1, 15), "A1"),
        ("A", date(2020, 1, 15), "A2"),
        ("B", date(2020, 1, 15), "B"),
    ]
    assert tied_keys(keys) == 1

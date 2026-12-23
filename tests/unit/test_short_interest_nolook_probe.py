"""The no-look probes of the short interest family on fixtures; no database."""

from __future__ import annotations

import math
from datetime import UTC, date, datetime

from scripts.research.short_interest_nolook_probe import (
    computed_days_to_cover,
    coverage,
    figures_by_symbol,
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


def test_computed_days_to_cover_is_missing_without_volume() -> None:
    assert computed_days_to_cover(25, 100) == 0.25  # no floor at 1.00
    assert computed_days_to_cover(2_000_000, 1) == 2_000_000  # no cap at 999.99
    assert math.isnan(computed_days_to_cover(10, 0))
    assert math.isnan(computed_days_to_cover(10, None))


def test_a_latest_figure_without_volume_is_missing_and_gives_no_change() -> None:
    missing = (SECOND[0], SECOND[1], float("nan"))
    assert member_values([FIRST, missing], date(2020, 2, 20), 45) == (False, False)
    previous = (FIRST[0], FIRST[1], float("nan"))
    assert member_values([previous, SECOND], date(2020, 2, 20), 45) == (True, False)


def test_ratio_check_compares_the_served_figure_under_the_floor_and_cap() -> None:
    result = ratio_check([(25, 100, 1.0), (2_000_000, 1, 999.99), (25, 100, 0.25)], 0.0051)
    assert result["within_tolerance"] == 2  # an unfloored served value is a gap
    assert result["rows_below_floor"] == 2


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


def test_zero_short_interest_is_served_as_zero_not_the_floor() -> None:
    assert ratio_check([(0, 3877, 0.0)], 0.0051)["within_tolerance"] == 1


def test_a_stale_previous_figure_gives_no_change() -> None:
    old = (date(2019, 11, 15), date(2019, 11, 28), 2.0)  # 61 days before FIRST
    assert member_values([old, FIRST], date(2020, 2, 20), 45) == (True, False)


def test_rows_map_to_the_computed_ratio_not_the_served_figure() -> None:
    row = {
        "symbol": "A",
        "settlement_date": date(2020, 1, 15),
        "available_at": datetime(2020, 1, 28, 5, tzinfo=UTC),
        "short_interest": 25,
        "avg_daily_volume": 100,
        "days_to_cover": 1.0,
    }
    assert figures_by_symbol([row]) == {"A": [(date(2020, 1, 15), date(2020, 1, 28), 0.25)]}

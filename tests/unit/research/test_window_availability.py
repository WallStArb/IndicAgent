"""What the dry S0 prints and refuses about the window target: availability only, no returns."""

import numpy as np
import pytest

from src.intelligence.research.window_target import availability, over_ceiling

nan = np.nan
_DATES = np.datetime64("2010-01-04") + np.arange(12)


def _inputs():
    close = np.full((12, 4), 10.0)
    window = close.copy()
    # name 1 halted past the wait and trades again; name 2 stops for good
    close[3:10, 1] = window[3:10, 1] = nan
    close[3:, 2] = window[3:, 2] = nan
    # name 3 has a close but no window price on one row
    window[2, 3] = nan
    member = np.ones((12, 4), dtype=bool)
    member[3:, 2] = False
    volume = np.full((12, 4), 1e7, dtype=np.float32)
    volume[:, 1] = 1e6
    return window, close, member, volume


def _report(**k):
    window, close, member, volume = _inputs()
    args = dict(horizon=2, exit_wait=2, dollar_volume=volume, symbols=("a", "b", "c", "d"))
    return availability(window, close, member, _DATES, **{**args, **k})


def test_entries_are_counted_by_year_and_exit_case():
    year = _report()["by_year"]["2010"]
    assert year["entered"] == sum(year["exits"].values()) and year["no_exit"] == 0
    assert year["exits"]["halted_trades_again"] > 0 and year["exits"]["stopped_trading"] > 0
    assert year["member_days_without_window_price"] == pytest.approx(1 / 32)  # days with a close


def test_the_late_share_counts_waits_and_halts_and_is_shown_for_thin_names():
    year = _report()["by_year"]["2010"]
    late = year["exits"]["delayed_close"] + year["exits"]["halted_trades_again"]
    assert year["late_exit_share"] == pytest.approx(late / year["entered"])
    assert year["late_exit_share_under_thin_floor"] > year["late_exit_share"]


def test_a_split_segment_is_not_a_delisting():
    report = _report(symbols=("a", "b", "c", "c~1"))
    exits = report["by_year"]["2010"]["exits"]
    assert exits["split_segment_end"] > 0 and exits["stopped_trading"] == 0


def test_a_year_over_either_ceiling_is_named():
    report = _report()
    assert over_ceiling(report, late=1.0, unpriced=1.0) == []
    assert any("late" in r for r in over_ceiling(report, late=0.001, unpriced=1.0))
    assert any("without a window price" in r for r in over_ceiling(report, late=1.0, unpriced=0.0))
    assert over_ceiling(report, late=1.0, unpriced=None) == []


def test_a_halt_in_a_column_that_splits_later_is_still_a_halt():
    plain = _report()["by_year"]["2010"]
    split = _report(symbols=("a", "b", "c", "b~1"))["by_year"]["2010"]
    assert split["exits"]["halted_trades_again"] == plain["exits"]["halted_trades_again"] > 0
    assert split["late_exit_share"] == plain["late_exit_share"]


def test_a_column_with_no_close_that_day_is_not_counted_as_a_missed_entry():
    window, close, member, volume = _inputs()
    window[:, 3] = close[:, 3] = nan  # a later segment's column before it starts
    report = availability(
        window,
        close,
        member,
        _DATES,
        horizon=2,
        exit_wait=2,
        dollar_volume=volume,
        symbols=("a", "b", "c", "d"),
    )
    base = _report()["by_year"]["2010"]["no_entry_share"]
    assert report["by_year"]["2010"]["no_entry_share"] <= base + 0.05

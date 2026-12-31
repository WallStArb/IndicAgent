"""The session window price: the mean of a session's 5-minute closes away from the open and close."""

from datetime import date, datetime

import pytest

from src.intelligence.bars.selection import SESSION_TZ, Candidate
from src.intelligence.bars.window_price import BasisMismatch, DailyBar, window_prices

_FULL, _HALF = date(2025, 11, 26), date(2025, 11, 28)  # a full session and a 13:00 half day


def _bar(day: date, hhmm: str, close: float, volume: int = 100) -> Candidate:
    ts = datetime.combine(day, datetime.strptime(hhmm, "%H:%M").time(), SESSION_TZ)
    return Candidate(ts, "AAA", "5m", "massive", "sip_flat_adj", close, close, close, close, volume)


def _run(bars, low=1.0, high=1000.0, close=None, **kw):
    """Each day's daily close defaults to its last traded bar's close."""
    daily = {}
    for b in sorted(bars, key=lambda b: b.timestamp):
        if b.volume:
            day = b.timestamp.astimezone(SESSION_TZ).date()
            daily[day] = DailyBar(low, high, close or b.close)
    args = {
        "open_offset_minutes": 30,
        "close_offset_minutes": 30,
        "tolerance_bp": 0.0,
        "close_tolerance_bp": 200.0,
        "close_run_sessions": 3,
        "close_min_gap": 0.02,
        "split_sized_ratio": 1.5,
    } | kw
    return window_prices(bars, daily, **args)


def test_only_bars_starting_inside_the_window_are_averaged():
    bars = [_bar(_FULL, t, c) for t, c in (("09:55", 90.0), ("10:00", 10.0), ("15:25", 20.0))]
    bars.append(_bar(_FULL, "15:30", 90.0))
    (row,) = _run(bars).rows
    assert (row.session_date, row.avg_close, row.n_bars, row.n_window_bars) == (_FULL, 15.0, 2, 66)


def test_a_half_day_has_a_shorter_window():
    bars = [_bar(_HALF, "10:00", 10.0), _bar(_HALF, "12:25", 20.0), _bar(_HALF, "12:30", 90.0)]
    (row,) = _run(bars).rows
    assert (row.avg_close, row.n_bars, row.n_window_bars) == (15.0, 2, 30)


def test_a_bar_with_no_trade_is_not_a_price():
    (row,) = _run([_bar(_FULL, "10:00", 10.0), _bar(_FULL, "10:05", 90.0, volume=0)]).rows
    assert (row.avg_close, row.n_bars) == (10.0, 1)


def test_an_average_outside_the_daily_range_is_not_written():
    out = _run([_bar(_FULL, "10:00", 10.0)], low=10.5, high=11.0)
    assert (out.rows, out.outside_range) == ([], [_FULL])
    assert _run([_bar(_FULL, "10:00", 10.0)], low=10.01, high=11.0, tolerance_bp=20.0).rows


@pytest.mark.parametrize(("low", "high"), [(1.0, 5.0), (20.0, 40.0)])
def test_a_split_sized_miss_fails_loud(low, high):
    with pytest.raises(ValueError, match="split-sized"):
        _run([_bar(_FULL, "10:00", 10.0)], low=low, high=high)


def test_a_session_without_a_daily_bar_cannot_be_checked_and_is_not_written():
    out = window_prices(
        [_bar(_FULL, "10:00", 10.0)],
        {},
        open_offset_minutes=30,
        close_offset_minutes=30,
        tolerance_bp=0.0,
        close_tolerance_bp=200.0,
        close_run_sessions=3,
        close_min_gap=0.02,
        split_sized_ratio=1.5,
    )
    assert (out.rows, out.no_daily_bar) == ([], [_FULL])


_RUN = (date(2025, 11, 24), date(2025, 11, 25), _FULL)


def _ratio_days(*ratios):
    """Sessions whose daily close is 10 and whose last 5-minute close is 10 times the ratio."""
    bars = [
        _bar(day, hhmm, 10.0 * r)
        for day, r in zip(_RUN, ratios)
        for hhmm, r in (("10:00", 1.0), ("15:55", r))
    ]
    return _run(bars, low=9.0, high=11.0, close=10.0)


def test_one_day_off_the_close_is_written_and_counted():
    out = _ratio_days(1.0, 1.05, 1.0)
    assert (len(out.rows), out.off_close) == (3, [_RUN[1]])


def test_a_steady_ratio_off_the_close_is_a_basis_fault():
    # a 5% stock dividend applied to one side only: every average sits inside its day's range
    with pytest.raises(BasisMismatch, match="one basis"):
        _ratio_days(1.05, 1.05, 1.05)


def test_unsteady_gaps_are_not_a_basis_fault():
    assert len(_ratio_days(1.05, 0.95, 1.05).rows) == 3


def test_penny_gaps_of_a_tick_are_not_a_basis_fault():
    # 0.17 against 0.16 is 6% and one cent: a tick, not a factor
    bars = [_bar(d, h, p) for d in _RUN for h, p in (("10:00", 0.16), ("15:55", 0.17))]
    assert len(_run(bars, low=0.15, high=0.20, close=0.16).rows) == 3


def test_a_drifting_gap_is_not_one_ratio():
    # each day is near the day before, not near the run's first
    assert len(_ratio_days(1.03, 1.045, 1.06).rows) == 3


def test_a_row_carries_the_daily_close_it_was_checked_against():
    (row,) = _run([_bar(_FULL, "10:00", 10.0)], close=10.1).rows
    assert row.daily_close == 10.1

"""Economic inputs (184-13, B8a): headline rule, decision-time join, session age, basis refusal.

Covers the pure module only; the spec kind and the S0 capture land with the reviewed spec.py and
snapshot.py batch (see .planning/phases/184-multi-timeframe-research-inputs/184-13-OWED-EDITS.md).
"""

from __future__ import annotations

from datetime import UTC, date, datetime
from pathlib import Path

import numpy as np
import pytest

from src.intelligence.research import economic_inputs as ei
from src.intelligence.research.clock import closes_at


def _row(sid, obs, value, avail, basis="release_record"):
    return (sid, obs, value, avail, basis)


def _utc(*a):
    return datetime(*a, tzinfo=UTC)


def _book(days):
    """(closes_at, session_days) of a 1d book over NYSE session dates."""
    d = np.array(days, dtype="datetime64[D]")
    return closes_at(d, np.ones(len(d), dtype=bool), "1d", 1), d


def _on_clock(release_utc, days, max_age=5):
    closes, d = _book(days)
    vals = np.array([1.0])
    avail = np.array([np.datetime64(release_utc.replace(tzinfo=None), "ns")])
    return ei.economic_on_clock(vals, avail, closes, d, max_age)


def test_sql_filters_cutoff_and_never_reads_current_view():
    assert "available_at <= $2" in ei.ECONOMIC_SQL
    assert "_current" not in ei.ECONOMIC_SQL
    src = Path(ei.__file__).read_text()
    assert src.count("economic_series_observation_current") == 0


def test_refuses_assumed_lag_naming_b8a():
    rows = [_row("DGS10", date(2024, 1, 2), 4.0, _utc(2024, 1, 3), "assumed_lag")]
    with pytest.raises(ValueError, match="B8a"):
        ei.economic_arrays(rows, ["DGS10"])


def test_accepts_every_allowed_basis():
    for i, basis in enumerate(ei.ALLOWED_BASES):
        rows = [_row("S", date(2024, 1, 2 + i), 1.0, _utc(2024, 1, 3 + i), basis)]
        ei.check_bases(rows)


def test_missing_series_raises():
    with pytest.raises(ValueError, match="B8a"):
        ei.economic_arrays([], ["DGS10"])


def test_headline_ignores_revision_of_older_observation():
    rows = [
        _row("S", date(2024, 1, 2), 1.0, _utc(2024, 1, 9)),
        _row("S", date(2024, 1, 9), 2.0, _utc(2024, 1, 16)),
        _row("S", date(2024, 1, 2), 1.5, _utc(2024, 2, 1), "fetch"),  # revises the older point
    ]
    values, avail = ei.economic_arrays(rows, ["S"])["S"]
    assert values.tolist() == [
        1.0,
        2.0,
    ]  # the revision neither displaces obs 01-09 nor adds an event
    assert np.all(np.diff(avail.astype(np.int64)) >= 0)


def test_headline_takes_latest_vintage_of_latest_observation():
    rows = [
        _row("S", date(2024, 1, 9), 2.0, _utc(2024, 1, 16)),
        _row("S", date(2024, 1, 9), 2.2, _utc(2024, 2, 1), "fetch"),
    ]
    values, _ = ei.economic_arrays(rows, ["S"])["S"]
    assert values.tolist() == [2.0, 2.2]


def test_same_availability_time_collapses_to_one_event():
    t = _utc(2024, 1, 16)
    rows = [_row("S", date(2024, 1, 8), 1.0, t), _row("S", date(2024, 1, 9), 2.0, t)]
    values, avail = ei.economic_arrays(rows, ["S"])["S"]
    assert values.tolist() == [2.0] and len(avail) == 1


def test_naive_availability_refused():
    with pytest.raises(ValueError, match="time zone"):
        ei.economic_arrays([_row("S", date(2024, 1, 2), 1.0, datetime(2024, 1, 3))], ["S"])


def test_decision_time_join_intraday_release_used_same_session():
    # 2024-01-04 13:00 UTC (08:00 ET) is before that day's close and after the prior day's.
    value, age, idx = _on_clock(_utc(2024, 1, 4, 13), [date(2024, 1, 3), date(2024, 1, 4)])
    assert np.isnan(value[0, 0]) and idx[0, 0] == -1
    assert value[1, 0] == 1.0 and age[1, 0] == 0


def test_decision_time_join_after_close_release_next_session():
    # 2024-01-04 21:30 UTC: 16:30 ET, after the 21:00 UTC close.
    value, age, _ = _on_clock(_utc(2024, 1, 4, 21, 30), [date(2024, 1, 4), date(2024, 1, 5)])
    assert np.isnan(value[0, 0])
    assert value[1, 0] == 1.0 and age[1, 0] == 0


def test_age_calendar_saturday_release_age_zero_monday():
    days = [date(2024, 1, 5), date(2024, 1, 8), date(2024, 1, 9)]
    value, age, _ = _on_clock(_utc(2024, 1, 6, 15), days)
    assert np.isnan(value[0, 0])
    assert age[:, 0].tolist() == [-1, 0, 1]


def test_age_calendar_holiday_counts_sessions_not_days():
    # Thursday 2024-03-28 release before the close; Good Friday 03-29 is closed.
    days = [date(2024, 3, 28), date(2024, 4, 1), date(2024, 4, 2)]
    _, age, _ = _on_clock(_utc(2024, 3, 28, 13), days)
    assert age[:, 0].tolist() == [0, 1, 2]


def test_age_calendar_holiday_after_close_release():
    days = [date(2024, 3, 28), date(2024, 4, 1), date(2024, 4, 2)]
    value, age, _ = _on_clock(_utc(2024, 3, 28, 21, 30), days)
    assert np.isnan(value[0, 0]) and age[:, 0].tolist() == [-1, 0, 1]


def test_age_calendar_half_day_release_after_early_close():
    # 2024-11-29 closes 13:00 ET (18:00 UTC); a 13:30 ET (18:30 UTC) release is first usable 12-02.
    days = [date(2024, 11, 29), date(2024, 12, 2)]
    value, age, _ = _on_clock(_utc(2024, 11, 29, 18, 30), days)
    assert np.isnan(value[0, 0]) and age[1, 0] == 0


def test_age_calendar_dst_sessions_use_calendar_close():
    # 2024-03-08 close 21:00 UTC (EST); 2024-03-11 close 20:00 UTC (EDT).
    days = [date(2024, 3, 8), date(2024, 3, 11)]
    value, _, _ = _on_clock(_utc(2024, 3, 11, 20, 30), days)  # 16:30 EDT, after the close
    assert np.isnan(value[1, 0])
    value, age, _ = _on_clock(_utc(2024, 3, 11, 19, 30), days)  # 15:30 EDT, before the close
    assert value[1, 0] == 1.0 and age[1, 0] == 0


def test_max_age_masks_to_nan_and_idx():
    days = [date(2024, 1, d) for d in (2, 3, 4, 5, 8, 9, 10, 11)]
    value, age, idx = _on_clock(_utc(2024, 1, 2, 13), days, max_age=2)
    assert age[:, 0].tolist()[:3] == [0, 1, 2]
    assert np.isnan(value[3:, 0]).all() and (idx[3:, 0] == -1).all() and (age[3:, 0] == -1).all()


def test_broadcasts_to_symbols_and_gathers_latest_release():
    days = [date(2024, 1, 3), date(2024, 1, 4), date(2024, 1, 5)]
    closes, d = _book(days)
    avail = np.array(["2024-01-03T13:00", "2024-01-05T13:00"], dtype="datetime64[ns]")
    value, age, idx = ei.economic_on_clock(np.array([1.0, 2.0]), avail, closes, d, 5, n_symbols=3)
    assert value.shape == (3, 3)
    assert value[:, 0].tolist() == [1.0, 1.0, 2.0] and age[:, 2].tolist() == [0, 1, 0]


def test_nonfinite_release_is_skipped_not_read():
    days = [date(2024, 1, 3), date(2024, 1, 4)]
    closes, d = _book(days)
    avail = np.array(["2024-01-03T13:00", "2024-01-04T13:00"], dtype="datetime64[ns]")
    value, _, _ = ei.economic_on_clock(np.array([1.0, np.nan]), avail, closes, d, 5)
    assert value[:, 0].tolist() == [1.0, 1.0]


def test_negative_max_age_and_shape_mismatch_refused():
    closes, d = _book([date(2024, 1, 3)])
    avail = np.array(["2024-01-03T13:00"], dtype="datetime64[ns]")
    with pytest.raises(ValueError, match="negative"):
        ei.economic_on_clock(np.array([1.0]), avail, closes, d, -1)
    with pytest.raises(ValueError, match="do not match"):
        ei.economic_on_clock(np.array([1.0]), avail, closes, np.array([], dtype="datetime64[D]"), 1)


def test_same_value_new_observation_is_a_fresh_event():
    rows = [
        _row("S", date(2024, 1, 2), 5.0, _utc(2024, 1, 3)),
        _row("S", date(2024, 1, 3), 5.0, _utc(2024, 1, 4)),
    ]
    values, avail = ei.economic_arrays(rows, ["S"])["S"]
    assert values.tolist() == [5.0, 5.0] and len(avail) == 2


def test_revision_does_not_reset_age():
    rows = [
        _row("S", date(2024, 1, 2), 1.0, _utc(2024, 1, 2, 13)),
        _row("S", date(2023, 12, 28), 0.9, _utc(2024, 1, 5, 13), "fetch"),
    ]
    values, avail = ei.economic_arrays(rows, ["S"])["S"]
    days = [date(2024, 1, d) for d in (2, 3, 4, 5, 8)]
    closes, d = _book(days)
    value, age, _ = ei.economic_on_clock(values, avail, closes, d, 2)
    assert age[:, 0].tolist() == [0, 1, 2, -1, -1] and np.isnan(value[3:, 0]).all()


def test_release_before_book_start_counts_its_own_session():
    # released 2023-06-01, book starts 2024-01-02: far older than max_age 1
    value, age, idx = _on_clock(_utc(2023, 6, 1, 13), [date(2024, 1, 2), date(2024, 1, 3)], 1)
    assert np.isnan(value).all() and (idx == -1).all() and (age == -1).all()


def test_book_missing_a_session_row_keeps_true_age():
    # 01-04 and 01-05 are absent from the book; the 01-09 row is 4 sessions after 01-03
    days = [date(2024, 1, 3), date(2024, 1, 8), date(2024, 1, 9)]
    value, age, _ = _on_clock(_utc(2024, 1, 3, 13), days, 2)
    assert age[:, 0].tolist() == [0, -1, -1] and np.isnan(value[1:, 0]).all()


def test_nat_close_on_release_session_keeps_true_age():
    closes, d = _book([date(2024, 1, 3), date(2024, 1, 4), date(2024, 1, 5)])
    closes = closes.copy()
    closes[0] = np.datetime64("NaT")
    avail = np.array(["2024-01-03T13:00"], dtype="datetime64[ns]")
    value, age, _ = ei.economic_on_clock(np.array([1.0]), avail, closes, d, 0)
    assert np.isnan(value).all()  # row 01-04 is age 1 > 0
    value, age, _ = ei.economic_on_clock(np.array([1.0]), avail, closes, d, 1)
    assert age[1, 0] == 1


def test_intraday_rows_share_the_session_age():
    d = np.array(["2024-01-03"] * 3 + ["2024-01-04"] * 3, dtype="datetime64[D]")
    closes = np.array(
        [f"2024-01-0{3 if i < 3 else 4}T{h}:00" for i, h in enumerate((15, 17, 21, 15, 17, 21))],
        dtype="datetime64[ns]",
    )
    avail = np.array(["2024-01-03T16:00"], dtype="datetime64[ns]")
    value, age, _ = ei.economic_on_clock(np.array([1.0]), avail, closes, d, 5)
    assert age[:, 0].tolist() == [-1, 0, 0, 1, 1, 1]


def test_non_session_destination_and_nonmonotonic_closes_refused():
    closes, _ = _book([date(2024, 1, 5), date(2024, 1, 8)])
    avail = np.array(["2024-01-03T13:00"], dtype="datetime64[ns]")
    sat = np.array(["2024-01-06", "2024-01-08"], dtype="datetime64[D]")
    with pytest.raises(ValueError, match="NYSE session"):
        ei.economic_on_clock(np.array([1.0]), avail, closes, sat, 5)
    _, d = _book([date(2024, 1, 5), date(2024, 1, 8)])
    with pytest.raises(ValueError, match="non-decreasing"):
        ei.economic_on_clock(np.array([1.0]), avail, closes[::-1], d, 5)


def test_session_days_earlier_than_closes_refused():
    closes, _ = _book([date(2024, 1, 4), date(2024, 1, 5)])
    early = np.array(["2024-01-03", "2024-01-04"], dtype="datetime64[D]")
    avail = np.array(["2024-01-04T13:00"], dtype="datetime64[ns]")
    with pytest.raises(ValueError, match="do not match"):
        ei.economic_on_clock(np.array([1.0]), avail, closes, early, 5)


def _shift(release_utc, days):
    closes, d = _book(days)
    avail = np.array([np.datetime64(release_utc.replace(tzinfo=None), "ns")])
    return ei.shift_one_session(avail, closes, d)[0], closes


def test_shift_calendar_intraday_release_moves_to_next_session_close():
    out, closes = _shift(_utc(2024, 1, 4, 13), [date(2024, 1, 4), date(2024, 1, 5)])
    assert out == closes[1]


def test_shift_calendar_after_close_release_skips_a_session():
    # 16:30 ET on 01-04 is first eligible on 01-05; shifted to 01-08's close
    out, _ = _shift(
        _utc(2024, 1, 4, 21, 30), [date(2024, 1, 4), date(2024, 1, 5), date(2024, 1, 8)]
    )
    assert out == np.datetime64("2024-01-08T21:00")


def test_shift_calendar_weekend_and_holiday():
    out, _ = _shift(_utc(2024, 1, 6, 15), [date(2024, 1, 5), date(2024, 1, 8), date(2024, 1, 9)])
    assert out == np.datetime64("2024-01-09T21:00")  # Saturday: first row Monday, shifted Tuesday
    days = [date(2024, 3, 28), date(2024, 4, 1)]
    out, _ = _shift(_utc(2024, 3, 28, 13), days)  # Good Friday 03-29 is closed
    assert out == np.datetime64("2024-04-01T20:00")  # EDT close


def test_shift_calendar_half_day_close_and_dst():
    out, _ = _shift(_utc(2024, 11, 27, 13), [date(2024, 11, 27), date(2024, 11, 29)])
    assert out == np.datetime64("2024-11-29T18:00")  # 13:00 ET half day, Thanksgiving skipped
    out, _ = _shift(_utc(2024, 3, 8, 13), [date(2024, 3, 8), date(2024, 3, 11)])
    assert out == np.datetime64("2024-03-11T20:00")  # first EDT session


def test_shift_calendar_unreadable_release_unchanged_and_monotone():
    closes, d = _book([date(2024, 1, 4), date(2024, 1, 5)])
    avail = np.array(
        ["2024-01-04T13:00", "2024-01-05T13:00", "2024-02-01T00:00"], dtype="datetime64[ns]"
    )
    out = ei.shift_one_session(avail, closes, d)
    assert out[2] > avail[2] and np.all(np.diff(out.astype(np.int64)) >= 0)
    assert np.array_equal(ei.shift_one_session(avail[:0], closes, d), avail[:0])


def test_shift_test_delays_every_read_by_one_session():
    days = [date(2024, 1, d) for d in (2, 3, 4, 5, 8)]
    closes, d = _book(days)
    avail = np.array(["2024-01-02T13:00"], dtype="datetime64[ns]")
    base, _, _ = ei.economic_on_clock(np.array([1.0]), avail, closes, d, 9)
    shifted = ei.shift_one_session(avail, closes, d)
    moved, _, _ = ei.economic_on_clock(np.array([1.0]), shifted, closes, d, 9)
    assert not np.isnan(base[0, 0]) and np.isnan(moved[0, 0]) and moved[1, 0] == 1.0


def test_shift_calendar_readable_then_post_book_release_stays_ordered():
    closes, d = _book([date(2024, 1, 4), date(2024, 1, 5)])
    avail = np.array(
        ["2024-01-05T13:00", "2024-01-05T22:00", "2024-03-01T00:00"], dtype="datetime64[ns]"
    )
    out = ei.shift_one_session(avail, closes, d)
    expected = [
        np.datetime64("2024-01-08T21:00", "ns"),
        np.datetime64("2024-01-09T21:00", "ns"),
        np.datetime64("2024-03-04T21:00", "ns"),
    ]
    assert np.array_equal(out, np.array(expected, dtype="datetime64[ns]"))
    ei.economic_on_clock(np.array([1.0, 2.0, 3.0]), out, closes, d, 5)  # align accepts it


def test_shift_calendar_beyond_book_end_and_missing_session_row():
    out, _ = _shift(_utc(2024, 1, 5, 13), [date(2024, 1, 4), date(2024, 1, 5)])
    assert out == np.datetime64("2024-01-08T21:00")  # next session lies past the book
    out, _ = _shift(_utc(2024, 1, 3, 13), [date(2024, 1, 3), date(2024, 1, 5)])
    assert out == np.datetime64("2024-01-04T21:00")  # measured from the book row's session


def test_shift_calendar_intraday_mid_session_release():
    d = np.array(["2024-01-03"] * 3 + ["2024-01-04"] * 3, dtype="datetime64[D]")
    closes = np.array(
        [f"2024-01-0{3 if i < 3 else 4}T{h}:00" for i, h in enumerate((15, 17, 21, 15, 17, 21))],
        dtype="datetime64[ns]",
    )
    avail = np.array(["2024-01-03T16:00"], dtype="datetime64[ns]")
    assert ei.shift_one_session(avail, closes, d)[0] == np.datetime64("2024-01-04T21:00")


def test_shift_mislabeled_session_days_refused():
    closes, _ = _book([date(2024, 1, 4), date(2024, 1, 5)])
    early = np.array(["2024-01-03", "2024-01-04"], dtype="datetime64[D]")
    avail = np.array(["2024-01-04T13:00"], dtype="datetime64[ns]")
    with pytest.raises(ValueError, match="did not move later"):
        ei.shift_one_session(avail, closes, early)

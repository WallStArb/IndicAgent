"""The covered flag of a session from nightly dividend coverage captures (plan 188-02)."""

from datetime import date, datetime, timedelta

import pytest

from src.intelligence.bars.sessions import nyse_sessions
from src.intelligence.forward.dividend_flags import (
    CoverageCaptureRecord,
    CoverageSpanRecord,
    DividendFlagResult,
    dividend_flag,
)

SESSIONS = nyse_sessions(date(2027, 1, 4), date(2027, 2, 26))
DAYS = list(SESSIONS)
T = 10


def _night(i):
    return SESSIONS[DAYS[i]][1] + timedelta(hours=3)


def _span(through, gaps=(), start=0, source="massive", declarations=()):
    return CoverageSpanRecord(source, DAYS[start], DAYS[through], tuple(gaps), tuple(declarations))


def _capture(night, through, more=(), **changes):
    span = _span(through, **changes)
    return CoverageCaptureRecord(_night(night), (span, *more))


def _flag(captures, cutoff=30, lag=5):
    return dividend_flag(DAYS[T], captures, _night(cutoff), lag)


def test_coverage_the_same_night_is_covered_and_on_time():
    assert _flag([_capture(T, T)]) == DividendFlagResult(covered=True, final=True, late=False)


def test_coverage_one_night_late_upgrades_the_flag_and_is_counted_late():
    captures = [_capture(T, T - 1), _capture(T + 1, T + 1)]
    assert not _flag(captures, cutoff=T).covered
    assert _flag(captures) == DividendFlagResult(covered=True, final=True, late=True)


def test_the_last_night_of_the_lag_counts_and_the_next_does_not():
    assert _flag([_capture(T + 5, T + 5)]).covered
    assert not _flag([_capture(T + 6, T + 6)]).covered


def test_a_flag_inside_the_lag_is_not_final():
    assert not _flag([_capture(T, T - 1)], cutoff=T + 4).final
    assert _flag([_capture(T, T - 1)], cutoff=T + 6).final


def test_the_flag_is_the_same_in_every_run_once_final():
    captures = [_capture(i, i - 2) for i in range(T, 30)]
    assert len({_flag(captures, cutoff=c) for c in range(T + 6, 30)}) == 1


def test_the_latest_capture_wins_even_when_it_withdraws_coverage():
    captures = [_capture(T, T), _capture(T + 2, T + 2, gaps=[(DAYS[T], DAYS[T])])]
    assert _flag(captures) == DividendFlagResult(covered=False, final=True, late=False)
    assert _flag(captures[::-1]).covered is False


def test_a_gap_of_one_source_is_filled_by_another():
    other = _span(T, source="yahoo")
    assert _flag([_capture(T, T, gaps=[(DAYS[T], DAYS[T])], more=(other,))]).covered


def test_a_night_on_which_the_name_has_no_claim_is_not_covered():
    assert not _flag([CoverageCaptureRecord(_night(T), ())]).covered
    assert not _flag([]).covered


def test_a_session_before_the_span_is_not_covered():
    assert not _flag([_capture(T, 20, start=T + 1)]).covered


def test_a_capture_after_the_cutoff_is_not_read():
    assert not _flag([_capture(T + 3, T + 3)], cutoff=T + 2).covered


@pytest.mark.parametrize(
    "call",
    [
        lambda: dividend_flag(date(2027, 1, 9), [], _night(T), 5),  # a Saturday
        lambda: _flag([], lag=-1),
        lambda: _flag([], cutoff=T - 1),
        lambda: _span(4, start=5),
        lambda: _span(T, source="yahoo", declarations=[(DAYS[T], DAYS[T])]),
        lambda: CoverageCaptureRecord(datetime(2027, 1, 20), ()),
        lambda: _flag([_capture(T, T), _capture(T, T - 1)]),
    ],
)
def test_meaningless_input_refuses(call):
    with pytest.raises(ValueError):
        call()


def test_an_event_declared_after_its_ex_date_uncovers_its_session_for_massive_only():
    late = [(DAYS[T], DAYS[T + 1])]
    assert not _flag([_capture(T, T, declarations=late)]).covered
    assert _flag([_capture(T, T, declarations=[(DAYS[T], DAYS[T])])]).covered
    assert _flag([_capture(T, T, declarations=late, more=(_span(T, source="yahoo"),))]).covered


def test_a_late_declared_ex_date_that_is_no_session_uncovers_the_next_one():
    holiday = date(2027, 1, 18)  # the session after it is DAYS[T]
    assert DAYS[T] == date(2027, 1, 19)
    assert not _flag([_capture(T, T, declarations=[(holiday, DAYS[T])])]).covered

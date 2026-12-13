"""Tests for src/intelligence/bars/gap_plan.py: one pure definition of a missing bar
(plan 185-18 task 1a, todo 462; design: docs/plans/2026-09-29-intraday-bar-store-
redesign.md change 2).

The AnsweredWindows cases moved here from the deleted tests/unit/scripts/test_request_coverage.py.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.intelligence.bars.gap_plan import (
    ANSWERED_OUTCOMES,
    COVERAGE_ROUTE,
    COVERAGE_WHAT_TO_SHOW,
    AnsweredWindows,
)

_HOUR = timedelta(hours=1)
_QUARTER = timedelta(minutes=15)


def _t(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2026, 1, day, hour, minute, tzinfo=UTC)


class TestAnsweredWindows:
    def test_empty_covers_nothing(self):
        assert not AnsweredWindows().covers(_t(2, 15), _HOUR)

    def test_slot_inside_a_window_is_covered(self):
        windows = AnsweredWindows.from_rows([(_t(2, 15), _t(2, 18))])
        assert windows.covers(_t(2, 15), _HOUR)
        assert windows.covers(_t(2, 17), _HOUR)

    def test_slot_running_past_the_window_end_is_not_covered(self):
        windows = AnsweredWindows.from_rows([(_t(2, 15), _t(2, 18))])
        assert not windows.covers(_t(2, 18), _HOUR)
        assert not windows.covers(_t(2, 14), _HOUR)
        # a 90 minute bar starting at 17:00 would end at 18:30, past the window
        assert not windows.covers(_t(2, 17), timedelta(minutes=90))

    def test_overlapping_and_touching_windows_merge(self):
        windows = AnsweredWindows.from_rows(
            [(_t(2, 17), _t(2, 19)), (_t(2, 15), _t(2, 18)), (_t(2, 19), _t(2, 21))]
        )
        assert windows.starts == (_t(2, 15),)
        assert windows.ends == (_t(2, 21),)

    def test_disjoint_windows_leave_the_gap_uncovered(self):
        windows = AnsweredWindows.from_rows([(_t(2, 15), _t(2, 16)), (_t(2, 18), _t(2, 19))])
        assert windows.covers(_t(2, 15), _HOUR)
        assert not windows.covers(_t(2, 16), _HOUR)
        assert not windows.covers(_t(2, 17), _HOUR)
        assert windows.covers(_t(2, 18), _HOUR)

    def test_empty_or_inverted_window_is_ignored(self):
        windows = AnsweredWindows.from_rows([(_t(2, 15), _t(2, 15)), (_t(2, 17), _t(2, 16))])
        assert windows == AnsweredWindows()

    def test_coverage_constants_name_the_stored_bar_route(self):
        assert (COVERAGE_ROUTE, COVERAGE_WHAT_TO_SHOW) == ("SMART", "TRADES")
        # timeout and failed answers never cover
        assert set(ANSWERED_OUTCOMES) == {"bars", "no_data"}


def test_gap_plan_module_is_pure():
    """Ring rule + purity: no import from services/ or scripts/, and no clock or
    connection reaches the planner (enforced as a source-level guard so CI catches
    a new import without executing anything)."""
    source = Path("src/intelligence/bars/gap_plan.py").read_text()
    assert "import services" not in source
    assert "from services" not in source
    assert "import scripts" not in source
    assert "from scripts" not in source
    assert "datetime.now" not in source
    assert "cursor" not in source


class TestConfirmedEmptySpans:
    """Plan 185-19 (D-20): a span is empty only when SMART and every required venue
    answered no_data for it; the rule is pure, over one fetch run's no_data windows."""

    _DAY = timedelta(days=1)

    @staticmethod
    def _w(a, b):
        return (datetime(2012, 1, a, tzinfo=UTC), datetime(2012, 1, b, tzinfo=UTC))

    def test_the_span_every_route_answered_is_confirmed_with_its_answer_count(self):
        from src.intelligence.bars.gap_plan import confirmed_empty_spans

        windows = {
            "SMART": [self._w(1, 10)],
            "NYSE": [self._w(1, 10)],
            "ARCA": [self._w(1, 10)],
        }
        (span,) = confirmed_empty_spans(windows, ["SMART", "NYSE", "ARCA"], slack=self._DAY)
        assert (span.start, span.end) == self._w(1, 10)
        assert span.n_confirming == 3

    def test_only_the_intersection_of_the_routes_is_confirmed(self):
        from src.intelligence.bars.gap_plan import confirmed_empty_spans

        windows = {"SMART": [self._w(1, 20)], "NYSE": [self._w(5, 30)]}
        (span,) = confirmed_empty_spans(windows, ["SMART", "NYSE"], slack=self._DAY)
        assert (span.start, span.end) == self._w(5, 20)

    def test_a_required_route_with_no_answer_confirms_nothing(self):
        from src.intelligence.bars.gap_plan import confirmed_empty_spans

        windows = {"SMART": [self._w(1, 10)], "NYSE": [self._w(1, 10)]}
        assert confirmed_empty_spans(windows, ["SMART", "NYSE", "ARCA"], slack=self._DAY) == []

    def test_adjacent_chunks_merge_within_the_slack_and_count_every_answer(self):
        from src.intelligence.bars.gap_plan import confirmed_empty_spans

        windows = {
            "SMART": [self._w(1, 5), self._w(6, 10)],
            "NYSE": [self._w(1, 10)],
        }
        (span,) = confirmed_empty_spans(windows, ["SMART", "NYSE"], slack=self._DAY)
        assert (span.start, span.end) == self._w(1, 10)
        assert span.n_confirming == 3

    def test_a_gap_wider_than_the_slack_leaves_two_spans(self):
        from src.intelligence.bars.gap_plan import confirmed_empty_spans

        windows = {"SMART": [self._w(1, 3), self._w(9, 12)], "NYSE": [self._w(1, 12)]}
        spans = confirmed_empty_spans(windows, ["SMART", "NYSE"], slack=self._DAY)
        assert [(s.start, s.end) for s in spans] == [self._w(1, 3), self._w(9, 12)]

    def test_no_required_routes_confirms_nothing(self):
        from src.intelligence.bars.gap_plan import confirmed_empty_spans

        assert confirmed_empty_spans({"SMART": [self._w(1, 5)]}, [], slack=self._DAY) == []


# --- the 1h RTH grid is IBKR's stamping: the opening bar, then clock hours (review finding 5) ---


def _hhmm(slots):
    return [slot.strftime("%H:%M") for slot in slots]


def test_a_partial_slot_is_never_covered():
    """Migration 479: a bar an answer served incomplete is not an answer for its slot."""
    t0 = datetime(2026, 10, 12, 19, 50, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=5)
    windows = AnsweredWindows.from_rows([(t0, t1 + timedelta(minutes=30))], partial=[t1])
    assert windows.covers(t0, timedelta(minutes=5)) and not windows.covers(t1, timedelta(minutes=5))


def test_load_range_windows_run_from_the_first_midnight_to_the_midnight_after_the_end_day():
    from datetime import date

    from src.intelligence.bars.gap_plan import load_range_windows

    windows = load_range_windows(
        [(date(2026, 10, 5), date(2026, 10, 7)), (date(2026, 10, 9), date(2026, 10, 8))]
    )
    assert windows == [(datetime(2026, 10, 5, tzinfo=UTC), datetime(2026, 10, 8, tzinfo=UTC))]
    answered = AnsweredWindows.from_rows(windows)
    last_slot = datetime(2026, 10, 7, 19, 55, tzinfo=UTC)
    assert answered.covers(last_slot, timedelta(minutes=5))
    assert not answered.covers(datetime(2026, 10, 8, 13, 30, tzinfo=UTC), timedelta(minutes=5))

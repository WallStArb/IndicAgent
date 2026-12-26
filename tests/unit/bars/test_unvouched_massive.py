"""A 5m Massive session from the archive end on is selected only when a recorded load vouches for
it (todo 650 F2)."""

from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from services import bar_selection, feed_load
from services.feed_load import FeedLoad
from src.intelligence.bars.selection import Candidate, PolicyRow

END = date(2026, 11, 16)
BEFORE, DAY, LATER = date(2026, 11, 13), date(2026, 12, 1), date(2026, 12, 2)


def _raw(day, vendor="massive"):
    stamp = datetime(day.year, day.month, day.day, 15, tzinfo=UTC)
    return Candidate(stamp, "X", "5m", vendor, "k", 1.0, 1.0, 1.0, 1.0, 1)


def _policy(primary):
    return [PolicyRow("5m", None, date(2020, 1, 1), None, primary, None)]


@pytest.fixture
def held(monkeypatch):
    """The held sessions under a stored record of December: DAY read, BAD left unresolved."""
    stored = {(2026, 12): FeedLoad(frozenset({DAY}), {"BAD": "unrecorded_split 2026-12-01"})}
    monkeypatch.setattr(bar_selection, "resolve_archive_end", lambda: END)
    monkeypatch.setattr(feed_load, "read_loads_on", lambda cur, tf: stored)

    def judge(symbol, raw, primary="massive", timeframe="5m", pending=None):
        winners = [r.timestamp.date() for r in raw if r.vendor == "massive"]
        return bar_selection.unvouched_sessions(
            None, symbol, timeframe, raw, winners, _policy(primary), pending
        )

    return judge


def test_only_recorded_days_of_resolved_names_are_selected(held):
    raw = [_raw(BEFORE), _raw(DAY), _raw(LATER)]
    assert held("AAA", raw) == {LATER}
    assert held("BAD", raw) == {DAY, LATER}


def test_a_massive_primary_session_with_no_massive_row_is_left_as_it_is(held):
    """A name outside the load's scope, or a day not loaded: its Alpaca bars are not retracted."""
    assert held("AAA", [_raw(DAY, "alpaca"), _raw(LATER, "alpaca")]) == {DAY, LATER}
    assert held("AAA", [_raw(BEFORE, "alpaca")]) == set()
    assert held("AAA", [_raw(DAY, "alpaca")], primary="alpaca") == set()


def test_a_massive_winner_behind_another_primary_needs_the_record_too(held):
    assert held("BAD", [_raw(DAY)], primary="alpaca") == {DAY}


def test_the_load_about_to_be_recorded_outranks_the_stored_record(held):
    pending = {(2026, 12): FeedLoad(frozenset({DAY, LATER}), {})}
    assert held("BAD", [_raw(DAY), _raw(LATER)], pending=pending) == set()


def test_timeframes_with_no_recorded_loads_are_not_judged(held):
    assert held("BAD", [_raw(DAY)], timeframe="1m") == set()


def test_the_role_selection_runs_under_may_read_the_record():
    migration = (
        Path(__file__).parents[3] / "production/migrations/707_bar_writer_reads_feed_load.sql"
    )
    assert (
        "GRANT SELECT ON ohlcv_feed_load_current TO bar_derivation_writer;" in migration.read_text()
    )

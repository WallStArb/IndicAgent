"""A 5m Massive session from the archive end on is selected only when a recorded load vouches for
it (todo 650 F2)."""

from datetime import date

import pytest

from services import bar_selection, feed_load
from services.feed_load import FeedLoad

END = date(2026, 11, 16)
BEFORE, DAY, LATER = date(2026, 11, 13), date(2026, 12, 1), date(2026, 12, 2)


@pytest.fixture
def held(monkeypatch):
    """The held sessions under a stored record of December: DAY read, BAD left unresolved."""
    stored = {(2026, 12): FeedLoad(frozenset({DAY}), {"BAD": "unrecorded_split 2026-12-01"})}
    monkeypatch.setattr(bar_selection, "resolve_archive_end", lambda: END)
    monkeypatch.setattr(feed_load, "read_loads_on", lambda cur, tf: stored)

    def judge(symbol, sessions, timeframe="5m", pending=None):
        return bar_selection.unvouched_massive_sessions(None, symbol, timeframe, sessions, pending)

    return judge


def test_only_recorded_days_of_resolved_names_are_selected(held):
    assert held("AAA", [BEFORE, DAY, LATER]) == {LATER}
    assert held("BAD", [BEFORE, DAY]) == {DAY}


def test_the_load_about_to_be_recorded_outranks_the_stored_record(held):
    pending = {(2026, 12): FeedLoad(frozenset({DAY, LATER}), {})}
    assert held("BAD", [DAY, LATER], pending=pending) == set()


def test_timeframes_with_no_recorded_loads_are_not_judged(held):
    assert held("BAD", [DAY], timeframe="1m") == set()

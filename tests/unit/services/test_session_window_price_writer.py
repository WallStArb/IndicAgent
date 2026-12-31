"""The window price writer: one name replaces its rows whole; an off-basis name writes nothing."""

import json
from datetime import UTC, date, datetime

import pytest

from services import session_window_price_writer as writer
from src.intelligence.bars.selection import SESSION_TZ, Candidate, SelectionOutcome
from src.intelligence.bars.window_price import DailyBar

_DAY = date(2025, 11, 26)
_PARAMS = writer.WindowParams(
    open_offset_minutes=30,
    close_offset_minutes=30,
    tolerance_bp=50.0,
    close_tolerance_bp=200.0,
    close_run_sessions=5,
    close_min_gap=0.02,
    split_sized_ratio=1.5,
)


class _Cursor:
    def __init__(self):
        self.executed: list[str] = []
        self.inserted: list[tuple] = []

    def execute(self, sql, params=None):
        self.executed.append(sql)

    def executemany(self, sql, rows):
        self.executed.append(sql)
        self.inserted.extend(rows)


def _build(monkeypatch, *, daily: DailyBar, held=frozenset(), doubted=False):
    ts = datetime(2025, 11, 26, 10, 0, tzinfo=SESSION_TZ)
    bar = Candidate(ts, "AAA", "5m", "massive", "sip_flat_adj", 10.0, 10.0, 10.0, 10.0, 100)
    outcome = SelectionOutcome.__new__(SelectionOutcome)
    object.__setattr__(outcome, "winners", [bar])
    monkeypatch.setattr(writer, "is_identity_doubted", lambda cur, s: doubted)
    monkeypatch.setattr(writer, "read_selection", lambda *a, **k: (outcome, set(held)))
    monkeypatch.setattr(writer, "canonical_winners", lambda cur, s, t, winners, h: winners)
    monkeypatch.setattr(writer, "read_daily_bars", lambda *a: {_DAY: daily})
    cur = _Cursor()
    report = writer.build_symbol(
        cur, "AAA", date(2025, 1, 1), date(2026, 1, 1), _PARAMS, {}, datetime.now(UTC)
    )
    return cur, report


def test_a_name_replaces_its_rows_and_reports_them(monkeypatch):
    cur, report = _build(monkeypatch, daily=DailyBar(9.0, 11.0, 10.0))
    assert [s.split()[0] for s in cur.executed] == ["DELETE", "INSERT"]
    assert cur.inserted[0][:4] == ("AAA", _DAY, 10.0, 1)
    assert report.years[2025] == {"daily_sessions": 1, "written": 1}


def test_an_off_basis_name_writes_nothing_and_drops_its_old_rows(monkeypatch):
    cur, report = _build(monkeypatch, daily=DailyBar(90.0, 110.0, 100.0))
    assert [s.split()[0] for s in cur.executed] == ["DELETE"]
    assert report.error is not None


@pytest.mark.parametrize(("kwargs", "reason"), [({"held": {_DAY}}, "unvouched_held")])
def test_a_held_session_is_counted_and_not_written(monkeypatch, kwargs, reason):
    cur, report = _build(monkeypatch, daily=DailyBar(9.0, 11.0, 10.0), **kwargs)
    assert cur.inserted == []
    assert report.years[2025] == {"daily_sessions": 1, reason: 1, "no_price": 1}


def test_an_identity_doubted_name_is_left_as_it_is(monkeypatch):
    cur, report = _build(monkeypatch, daily=DailyBar(9.0, 11.0, 10.0), doubted=True)
    assert [s.split()[0] for s in cur.executed] == ["DELETE"]
    assert report.identity_held


def test_a_report_serialises(monkeypatch):
    _, report = _build(monkeypatch, daily=DailyBar(9.0, 11.0, 10.0))
    line = json.loads(report.to_json())
    assert line["years"]["2025"] == {"daily_sessions": 1, "written": 1}


def test_a_resume_skips_only_what_this_range_built_and_never_a_named_symbol():
    built = {"AAA"}
    assert writer.to_build(["AAA", "BBB"], built, named=False) == ["BBB"]
    assert writer.to_build(["AAA"], built, named=True) == ["AAA"]
    assert "build_start = %s AND build_end = %s" in writer._BUILT_SQL

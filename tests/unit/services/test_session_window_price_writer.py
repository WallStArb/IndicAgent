"""The window price writer: one name replaces its rows whole; an off-basis name writes nothing."""

import json
from datetime import UTC, date, datetime
from types import SimpleNamespace

import pytest

from services import session_window_price_writer as writer
from src.intelligence.bars.selection import SESSION_TZ, Candidate, SelectionOutcome
from src.intelligence.bars.window_price import CODE_FILES, DailyBar, build_code_key

_DAY = date(2025, 11, 26)
_PARAMS = writer.WindowParams(
    open_offset_minutes=30,
    close_offset_minutes=30,
    tolerance_bp=50.0,
    close_tolerance_bp=200.0,
    close_run_sessions=5,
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
    assert cur.executed == [writer._DROP_SQL]
    assert report.error is not None


@pytest.mark.parametrize(("kwargs", "reason"), [({"held": {_DAY}}, "unvouched_held")])
def test_a_held_session_is_counted_and_not_written(monkeypatch, kwargs, reason):
    cur, report = _build(monkeypatch, daily=DailyBar(9.0, 11.0, 10.0), **kwargs)
    assert cur.inserted == []
    assert report.years[2025] == {"daily_sessions": 1, reason: 1, "no_price": 1}


def test_an_identity_doubted_name_is_left_as_it_is(monkeypatch):
    cur, report = _build(monkeypatch, daily=DailyBar(9.0, 11.0, 10.0), doubted=True)
    assert cur.executed == [writer._DROP_SQL]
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


_KEY, _P = "k1", {"open_offset_minutes": 30}


@pytest.mark.parametrize(
    ("record", "named", "refused"),
    [
        (None, False, None),
        (("k1", _P), False, None),  # a resume of the same code and parameters
        (("k0", _P), False, "other code"),
        (("k1", {"open_offset_minutes": 15}), False, "other parameters"),
        (None, True, "no full build"),
        (("k1", _P), True, None),
        (("k0", _P), True, "other code"),
    ],
)
def test_rows_of_one_horizon_come_from_one_code_and_one_set_of_parameters(record, named, refused):
    got = writer.record_refusal(record, _KEY, _P, named=named)
    assert got is None if refused is None else refused in got


def test_the_code_key_moves_with_the_files_that_define_the_price(tmp_path):
    for path in CODE_FILES:
        (tmp_path / path).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / path).write_text(path)
    before = build_code_key(tmp_path)
    (tmp_path / CODE_FILES[0]).write_text("changed")
    assert build_code_key(tmp_path) != before
    assert build_code_key() != before


class _Conn:
    """A connection whose cursor records every statement; no build record on file."""

    def __init__(self):
        self.executed: list[tuple] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def cursor(self):
        return self

    def transaction(self, **_):
        return self

    def execute(self, sql, params=None):
        self.executed.append((sql, params))

    def fetchone(self):
        return (True,) if "advisory_lock" in self.executed[-1][0] else None

    def fetchall(self):
        return []


def _run_build(monkeypatch, *, apply: bool, error: str | None = None, params: bool = False):
    conn = _Conn()
    monkeypatch.setattr(writer.psycopg, "connect", lambda *a, **k: conn)
    monkeypatch.setattr(writer, "read_params", lambda cur: _PARAMS)
    monkeypatch.setattr(
        writer, "read_raw_params", lambda cur: SimpleNamespace(kind_order={"sip_flat_adj": 1})
    )
    report = SimpleNamespace(error=error, to_json=lambda: "{}")
    monkeypatch.setattr(writer, "build_symbol", lambda *a: report)
    job = writer.SessionWindowPriceWriter.__new__(writer.SessionWindowPriceWriter)
    job.logger = SimpleNamespace(info=lambda *a, **k: None, error=lambda *a, **k: None)
    job._db_dsn, job._apply, job._symbols, job._report_path = "x", apply, None, None
    job._horizon, job._start, job._end = datetime.now(UTC), date(2025, 1, 1), date(2026, 1, 1)
    monkeypatch.setattr(writer, "_SYMBOLS_SQL", "SELECT 1")
    conn.fetchall = lambda: [("AAA",)] if conn.executed[-1][0] == "SELECT 1" else []
    job._build()
    return dict(conn.executed) if params else [sql for sql, _ in conn.executed]


def test_a_full_build_opens_its_record_first_and_closes_it_last(monkeypatch):
    statements = _run_build(monkeypatch, apply=True)
    assert statements.index(writer._OPEN_SQL) < statements.index(writer._BUILT_SQL)
    assert statements[-1] == writer._CLOSE_SQL


def test_a_dry_run_writes_no_record(monkeypatch):
    statements = _run_build(monkeypatch, apply=False)
    assert writer._OPEN_SQL not in statements and writer._CLOSE_SQL not in statements


def test_the_record_holds_the_source_ranking_and_hashes_every_file_that_moves_the_price(
    monkeypatch,
):
    assert {"sessions.py", "split_rescale.py"} <= {p.rsplit("/", 1)[1] for p in CODE_FILES}
    conn_params = _run_build(monkeypatch, apply=True, params=True)
    assert conn_params[writer._OPEN_SQL][4].obj["kind_order"] == {"sip_flat_adj": 1}

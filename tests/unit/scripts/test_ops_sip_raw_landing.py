"""The sip_raw landing steps (todo 770): every refusal, with fakes; nothing touches a database."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime

import pytest

from scripts.ops.bars import ops_sip_raw_landing as mod
from services.bar_selection import SelectionResult

RECORDED = datetime(2026, 12, 9, tzinfo=UTC)
ROUTE = [{"vendor": "alpaca", "kind": "sip_rth"}]
SITM_MARKET = ("m1", "split", date(2026, 12, 1), 3.0, "massive_reference", False, None, None,
               RECORDED, [], {"src": "massive"})  # fmt: skip
SITM_ROUTE = ("r1", "split", date(2026, 12, 1), 3.0, "calendar_audit", True, ROUTE, None,
              RECORDED, [], {"rows_file": "x"})  # fmt: skip
SITM_RIGHT = (*SITM_MARKET[:2], date(2026, 12, 4), *SITM_MARKET[3:])


class FakeCursor:
    def __init__(self, answers):
        self.answers, self.sql, self.params = answers, [], []

    def execute(self, sql, params=()):
        self.sql.append(sql)
        self.params.append(params)
        self._last = sql

    def _rows(self):
        for key, rows in self.answers.items():
            if key in self._last:
                return rows
        return []

    def fetchall(self):
        return list(self._rows())

    def fetchone(self):
        rows = self._rows()
        return rows[0] if rows else None

    def inserts(self, table="corporate_action"):
        return [p for s, p in zip(self.sql, self.params) if s.startswith(f"INSERT INTO {table}")]


class FakeConn:
    def __init__(self, answers):
        self.cur = FakeCursor(answers)
        self.rollback = None

    def cursor(self):
        return self.cur

    @contextmanager
    def transaction(self, force_rollback=False):
        self.rollback = force_rollback
        yield


@pytest.fixture(autouse=True)
def _patched(monkeypatch):
    calls = []
    monkeypatch.setattr(mod, "lock_selections", lambda *a: None)
    monkeypatch.setattr(mod, "read_apr_value", lambda cur, key, default=None: 10)
    params = type("P", (), {"kind_order": {}, "write": type("W", (), {"batch_rows": 1})()})()
    monkeypatch.setattr(mod, "read_raw_params", lambda cur: params)
    monkeypatch.setattr(
        mod,
        "select_and_write",
        lambda conn, **kw: calls.append(kw) or SelectionResult(1, 2, 3, 0),
    )
    return calls


def _split_conn(*rows, unserved=()):
    first = datetime(2026, 11, 16, 14, 30, tzinfo=UTC)
    return FakeConn(
        {"FROM corporate_action_current": rows, "served_at IS NULL": unserved,
         'min("timestamp")': [(first,)]}
    )  # fmt: skip


def _land(conn, **kw):
    args = dict(symbol="SITM", effective_date=date(2026, 12, 4), ex_date=date(2026, 12, 7),
                witness="yahoo 2026-12-17", apply=True)  # fmt: skip
    return mod.land_split_ex_date(conn, **(args | kw))


def test_sitm_after_the_correction_one_market_row_and_the_route_row_voided(_patched):
    conn = _split_conn(SITM_MARKET, SITM_ROUTE)
    landing = _land(
        conn, effective_date=date(2026, 12, 1), corrected_effective_date=date(2026, 12, 4)
    )
    market, void = conn.cur.inserts()
    assert market[2:5] == (date(2026, 12, 4), 3.0, "massive_reference")
    assert market[-1] == date(2026, 12, 7) and market[-2] == "m1"
    assert market[7] == RECORDED  # the superseded row's recorded_at is kept
    assert void[1] == "void" and void[-2] == "r1" and void[4] == "operator"
    assert _patched[0]["timeframe"] == "5m" and landing.selection.new == 1
    assert conn.rollback is False


def test_dry_run_rolls_back(_patched):
    conn = _split_conn(SITM_RIGHT)
    _land(conn, apply=False)
    assert conn.rollback is True


def test_a_wrong_effective_date_is_refused_without_the_correction():
    with pytest.raises(ValueError, match="not the session before"):
        _land(_split_conn(SITM_MARKET), effective_date=date(2026, 12, 1))


def test_a_correction_to_another_date_is_refused():
    with pytest.raises(ValueError, match="not the session before"):
        _land(_split_conn(SITM_MARKET), effective_date=date(2026, 12, 1),
              corrected_effective_date=date(2026, 12, 3))  # fmt: skip


def test_a_needless_correction_is_refused():
    with pytest.raises(ValueError, match="already"):
        _land(_split_conn(SITM_RIGHT), corrected_effective_date=date(2026, 12, 4))


def test_the_ex_date_must_be_a_session():
    with pytest.raises(ValueError, match="not an NYSE session"):
        _land(_split_conn(SITM_RIGHT), ex_date=date(2026, 12, 6))


def test_the_unserved_row_guard_refuses_the_whole_landing():
    unserved = [(datetime(2026, 11, 20, 15, tzinfo=UTC), "SITM", "5m", "alpaca", "sip_rth",
                 1.0, 1.0, 1.0, 1.0, 5, None)]  # fmt: skip
    conn = _split_conn(SITM_RIGHT, unserved=unserved)
    with pytest.raises(ValueError, match="no served_at"):
        _land(conn)
    assert conn.cur.inserts() == []


def test_a_recorded_ex_date_is_not_overwritten():
    row = (*SITM_RIGHT[:7], date(2026, 12, 7), *SITM_RIGHT[8:])
    with pytest.raises(ValueError, match="already recorded"):
        _land(_split_conn(row))


def test_a_missing_split_row_and_an_empty_witness_are_refused():
    with pytest.raises(ValueError, match="0 market split rows"):
        _land(_split_conn())
    with pytest.raises(ValueError, match="witness"):
        _land(_split_conn(SITM_RIGHT), witness=" ")


def test_a_route_row_with_other_routes_is_refused():
    other = (*SITM_ROUTE[:6], ROUTE + [{"vendor": "ibkr", "kind": "smart_trades"}], *SITM_ROUTE[7:])
    with pytest.raises(ValueError, match="void it by hand"):
        _land(_split_conn(SITM_RIGHT, other))


def test_a_route_row_of_another_event_is_left_alone():
    clbk = (*SITM_ROUTE[:2], date(2025, 3, 3), 0.5, *SITM_ROUTE[4:])
    conn = _split_conn(SITM_RIGHT, clbk)
    _land(conn)
    assert len(conn.cur.inserts()) == 1


def test_a_corrected_date_that_collides_with_another_market_row_is_refused():
    clash = (*SITM_RIGHT[:2], *SITM_RIGHT[2:])
    twin = ("m2", *clash[1:])
    with pytest.raises(ValueError, match="already effective"):
        _land(_split_conn(SITM_MARKET, twin), effective_date=date(2026, 12, 1),
              corrected_effective_date=date(2026, 12, 4))  # fmt: skip


# cutover

D = date


def _cut(rows=(), coverage=(), **kw):
    conn = FakeConn({"FROM bar_kind_cutover": rows, "GROUP BY": coverage})
    args = dict(symbol="AAOX", timeframe="5m", from_session=D(2026, 12, 1),
                evidence={"asked": "raw"}, apply=True)  # fmt: skip
    return conn, mod.land_cutover(conn, **(args | kw))


COVER = [(D(2026, 12, 1), "sip_rth", 78), (D(2026, 12, 1), "sip_raw", 78),
         (D(2026, 12, 2), "sip_rth", 78), (D(2026, 12, 2), "sip_raw", 78)]  # fmt: skip


def test_a_cutover_appends_one_row_and_reselects_from_the_session(_patched):
    conn, landing = _cut(coverage=COVER)
    (row,) = conn.cur.inserts("bar_kind_cutover")
    assert row[:4] == ("AAOX", "5m", D(2026, 12, 1), None)
    assert _patched[0]["start"].date() == D(2026, 12, 1)
    assert landing.applied


def test_a_cutover_supersedes_the_live_row():
    live = [("c1", "AAOX", "5m", D(2026, 12, 2), RECORDED, None)]
    conn, _ = _cut(rows=live, coverage=COVER)
    assert conn.cur.inserts("bar_kind_cutover")[0][3] == "c1"


def test_the_same_cutover_twice_is_refused():
    live = [("c1", "AAOX", "5m", D(2026, 12, 1), RECORDED, None)]
    with pytest.raises(ValueError, match="already in force"):
        _cut(rows=live, coverage=COVER)


def test_revert_supersedes_with_no_session_and_needs_a_live_row():
    live = [("c1", "AAOX", "5m", D(2026, 12, 1), RECORDED, None)]
    conn, _ = _cut(rows=live, from_session=None)
    assert conn.cur.inserts("bar_kind_cutover")[0][2:4] == (None, "c1")
    with pytest.raises(ValueError, match="no cutover to revert"):
        _cut(from_session=None)


def test_no_sip_raw_rows_is_refused():
    with pytest.raises(ValueError, match="no sip_raw rows"):
        _cut(coverage=[(D(2026, 12, 1), "sip_rth", 78)])


def test_a_session_without_raw_is_refused():
    cover = [c for c in COVER if c[:2] != (D(2026, 12, 2), "sip_raw")]
    with pytest.raises(ValueError, match="a session is whole in one kind"):
        _cut(coverage=cover)


def test_a_session_short_of_a_slot_is_refused():
    cover = [(D(2026, 12, 1), "sip_rth", 78), (D(2026, 12, 1), "sip_raw", 77)]
    with pytest.raises(ValueError, match="short of sip_rth"):
        _cut(coverage=cover)


def test_a_non_session_from_session_and_a_non_direct_timeframe_are_refused():
    with pytest.raises(ValueError, match="not an NYSE session"):
        _cut(from_session=D(2026, 12, 5), coverage=[(D(2026, 12, 7), "sip_raw", 78)])
    with pytest.raises(ValueError, match="only direct timeframes"):
        _cut(timeframe="1d", coverage=COVER)
    with pytest.raises(ValueError, match="evidence"):
        _cut(evidence={}, coverage=COVER)


def test_aaox_a_split_row_appended_after_the_cutover_needs_no_rule_here(_patched):
    # AAOX (1-for-16, ex 12-02): raw 11-30 20:00Z is 1.0997 against 17.6 on the split ask; the
    # cutover only gates coverage, the as-traded division is selection's (test_sip_raw_kind).
    conn, landing = _cut(coverage=COVER)
    assert landing.selection.new == 1 and conn.rollback is False

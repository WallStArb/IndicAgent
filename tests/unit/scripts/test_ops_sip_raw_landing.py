"""The sip_raw landing steps (todo 770): every refusal, with fakes; nothing touches a database."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta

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


class _Calls(list):
    apr: dict
    ran: list


@pytest.fixture(autouse=True)
def _patched(monkeypatch):
    calls = _Calls()
    apr = {mod._ROUTE_WINDOW_KEY: 10}
    monkeypatch.setattr(mod, "lock_selections", lambda *a: None)
    monkeypatch.setattr(mod, "read_apr_value", lambda cur, key: apr[key])
    params = type("P", (), {"kind_order": {}, "write": type("W", (), {"batch_rows": 1})()})()
    monkeypatch.setattr(mod, "read_raw_params", lambda cur: params)
    monkeypatch.setattr(
        mod,
        "select_and_write",
        lambda conn, **kw: calls.append(kw) or SelectionResult(1, 2, 3, 0),
    )
    calls.apr = apr
    calls.ran = ran = []
    monkeypatch.setattr(
        mod.subprocess,
        "run",
        lambda cmd, **kw: ran.append(cmd) or type("R", (), {"returncode": 0})(),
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


def test_sitm_after_the_correction_one_market_row_and_the_route_row_left_live(_patched):
    conn = _split_conn(SITM_MARKET, SITM_ROUTE)
    landing = _land(
        conn, effective_date=date(2026, 12, 1), corrected_effective_date=date(2026, 12, 4)
    )
    (market,) = conn.cur.inserts()  # the route row is not voided: the 1d reader still uses it
    assert market[2:5] == (date(2026, 12, 4), 3.0, "massive_reference")
    assert market[-1] == date(2026, 12, 7) and market[-2] == "m1"
    assert market[7] == RECORDED  # the superseded row's recorded_at is kept
    assert _patched.ran == [mod.rederive_daily_command("SITM", apply=True)]
    assert landing.daily_exit == 0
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


def test_a_missing_route_window_key_is_refused(_patched):
    del _patched.apr[mod._ROUTE_WINDOW_KEY]
    with pytest.raises(ValueError, match="is not set"):
        _land(_split_conn(SITM_RIGHT))


def test_the_1d_re_derive_runs_without_apply_on_a_dry_run(_patched):
    _land(_split_conn(SITM_RIGHT), apply=False)
    assert _patched.ran == [mod.rederive_daily_command("SITM", apply=False)]
    command = mod.rederive_daily_command("SITM", apply=False)
    assert command[1:] == ["-m", "services.bar_derivation", "--stage", "daily", "--symbols", "SITM"]
    assert mod.rederive_daily_command("SITM", apply=True)[-1] == "--apply"


def test_a_corrected_date_that_collides_with_another_market_row_is_refused():
    clash = (*SITM_RIGHT[:2], *SITM_RIGHT[2:])
    twin = ("m2", *clash[1:])
    with pytest.raises(ValueError, match="already effective"):
        _land(_split_conn(SITM_MARKET, twin), effective_date=date(2026, 12, 1),
              corrected_effective_date=date(2026, 12, 4))  # fmt: skip


# cutover

D = date


def _cut(rows=(), coverage=(), **kw):
    conn = FakeConn({"FROM bar_kind_cutover": rows, "GROUP BY": coverage,
                     "corporate_action_current": [], "min(": [(datetime(2026, 11, 16, 14, tzinfo=UTC),)]})  # fmt: skip
    args = dict(symbol="AAOX", timeframe="5m", from_session=D(2026, 12, 1),
                evidence={"asked": "raw"}, apply=True)  # fmt: skip
    return conn, mod.land_cutover(conn, **(args | kw))


OPEN = {D(2026, 12, 1): datetime(2026, 12, 1, 14, 30, tzinfo=UTC),
        D(2026, 12, 2): datetime(2026, 12, 2, 14, 30, tzinfo=UTC)}  # fmt: skip


def _slots(day, n=78, start=0):
    return [OPEN[day] + timedelta(minutes=5 * (start + i)) for i in range(n)]


COVER = [(day, kind, _slots(day)) for day in OPEN for kind in ("sip_rth", "sip_raw")]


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
        _cut(coverage=[(D(2026, 12, 1), "sip_rth", _slots(D(2026, 12, 1)))])


def test_a_session_without_raw_is_refused():
    cover = [c for c in COVER if c[:2] != (D(2026, 12, 2), "sip_raw")]
    with pytest.raises(ValueError, match="a session is whole in one kind"):
        _cut(coverage=cover)


def test_a_session_short_of_a_slot_is_refused():
    day = D(2026, 12, 1)
    cover = [(day, "sip_rth", _slots(day)), (day, "sip_raw", _slots(day)[:-1])]
    with pytest.raises(ValueError, match="short of sip_rth"):
        _cut(coverage=cover)


def test_raw_extended_hours_bars_do_not_stand_in_for_a_missing_rth_slot():
    day = D(2026, 12, 1)
    premarket = [OPEN[day] - timedelta(minutes=5 * (i + 1)) for i in range(78)]
    # same count as sip_rth, one RTH slot swapped for a pre-market bar: a count would pass
    raw = [*_slots(day)[1:], *premarket[:1]]
    with pytest.raises(ValueError, match="short of sip_rth"):
        _cut(coverage=[(day, "sip_rth", _slots(day)), (day, "sip_raw", raw)])
    # extended-hours raw only: no regular-hours sip_raw at all
    with pytest.raises(ValueError, match="without regular-hours sip_raw"):
        _cut(coverage=[(day, "sip_rth", _slots(day)), (day, "sip_raw", premarket)])


def test_a_non_session_from_session_and_a_non_direct_timeframe_are_refused():
    with pytest.raises(ValueError, match="not an NYSE session"):
        _cut(
            from_session=D(2026, 12, 5),
            coverage=[(D(2026, 12, 7), "sip_raw", [datetime(2026, 12, 7, 15, tzinfo=UTC)])],
        )
    with pytest.raises(ValueError, match="only direct timeframes and 1d"):
        _cut(timeframe="15m", coverage=COVER)
    with pytest.raises(ValueError, match="evidence"):
        _cut(evidence={}, coverage=COVER)


def test_aaox_a_split_row_appended_after_the_cutover_needs_no_rule_here(_patched):
    # AAOX (1-for-16, ex 12-02): raw 11-30 20:00Z is 1.0997 against 17.6 on the split ask; the
    # cutover only gates coverage, the as-traded division is selection's (test_sip_raw_kind).
    conn, landing = _cut(coverage=COVER)
    assert landing.selection.new == 1 and conn.rollback is False


def _day_cover(*pairs):
    return [(D(2026, 12, d), kind, [datetime(2026, 12, d, 5, tzinfo=UTC)]) for d, kind in pairs]


def test_a_1d_cutover_needs_every_sip_rth_session_covered_and_rederives(_patched):
    cover = _day_cover((1, "sip_rth"), (1, "sip_raw"), (2, "sip_rth"), (2, "sip_raw"))
    conn, landing = _cut(timeframe="1d", coverage=cover)  # apply=True default
    (row,) = conn.cur.inserts("bar_kind_cutover")
    assert row[:4] == ("AAOX", "1d", D(2026, 12, 1), None)
    assert landing.selection is None
    assert _patched.ran == [mod.rederive_daily_command("AAOX", apply=True)]


def test_a_1d_cutover_refuses_a_session_without_raw_and_no_raw_at_all():
    with pytest.raises(ValueError, match="without a sip_raw row"):
        _cut(timeframe="1d", coverage=_day_cover((1, "sip_rth"), (1, "sip_raw"), (2, "sip_rth")))
    with pytest.raises(ValueError, match="no sip_raw rows"):
        _cut(timeframe="1d", coverage=_day_cover((1, "sip_rth")))


def test_a_1d_cutover_dry_run_is_refused():
    with pytest.raises(ValueError, match="cannot be dry-run"):
        _cut(timeframe="1d", coverage=COVER, apply=False)


def test_the_effective_date_audit_refuses_a_split_row_without_ex_date_or_off_the_session_before():
    actions = [
        mod._ActionRow("a", "split", mod.SplitRow(D(2026, 12, 1), 3.0, datetime(2026, 12, 9, tzinfo=UTC), True, ex_date=None),
                       datetime(2026, 12, 9, tzinfo=UTC), [], {}, "nightly_overlap", 3.0)
    ]  # fmt: skip
    with pytest.raises(ValueError, match="run the split landing"):
        mod.audit_split_effective_dates(actions, D(2026, 11, 16), "SITM")
    off = [mod._ActionRow("a", "split", mod.SplitRow(D(2026, 12, 1), 3.0, datetime(2026, 12, 9, tzinfo=UTC), True, ex_date=D(2026, 12, 7)),
                          datetime(2026, 12, 9, tzinfo=UTC), [], {}, "nightly_overlap", 3.0)]  # fmt: skip
    with pytest.raises(ValueError, match="run the split landing"):
        mod.audit_split_effective_dates(off, D(2026, 11, 16), "SITM")
    mod.audit_split_effective_dates(off, D(2026, 12, 2), "SITM")  # outside the series: not audited


def _span_slots(day, start_hour_utc, start_min, count):
    first = datetime(day.year, day.month, day.day, start_hour_utc, start_min, tzinfo=UTC)
    return {first + timedelta(minutes=5 * i) for i in range(count)}


def _coverage_fixture():
    """Session 2026-11-16 (Monday): its regular-hours 5m slots and an extended-hours sip_rth set
    from 04:00 to 19:55 ET (09:00 to 00:55Z next day, 192 bars)."""
    from src.intelligence.bars.sessions import nyse_sessions

    day = date(2026, 11, 16)
    opens, closes = nyse_sessions(day, day)[day]
    regular = {t for t in _span_slots(day, 9, 0, 192) if opens <= t < closes}
    extended = _span_slots(day, 9, 0, 192)
    assert extended > regular
    return day, regular, extended


def test_check_coverage_passes_when_sip_rth_holds_extended_hours_and_sip_raw_is_regular_complete():
    day, regular, extended = _coverage_fixture()
    mod.check_coverage(
        {day: {"sip_raw": set(regular), "sip_rth": set(extended)}}, day, "AAOX", "5m"
    )


def test_check_coverage_refuses_a_regular_hours_sip_rth_slot_missing_from_sip_raw():
    day, regular, extended = _coverage_fixture()
    raw = set(regular) - {min(regular)}
    with pytest.raises(ValueError, match="short of sip_rth"):
        mod.check_coverage({day: {"sip_raw": raw, "sip_rth": set(extended)}}, day, "AAOX", "5m")


def test_check_coverage_refuses_a_session_with_only_extended_hours_sip_raw():
    day, regular, extended = _coverage_fixture()
    ext_only = extended - regular
    other = date(2026, 11, 17)
    other_regular = {t for t in _span_slots(other, 14, 30, 78)}
    per_session = {day: {"sip_raw": ext_only, "sip_rth": set(extended)},
                   other: {"sip_raw": other_regular, "sip_rth": other_regular}}  # fmt: skip
    with pytest.raises(ValueError, match="without regular-hours sip_raw"):
        mod.check_coverage(per_session, day, "AAOX", "5m")


def _live():
    return [("c1", "AAOX", "5m", D(2026, 12, 1), RECORDED, None)]


def test_a_revert_over_sessions_whole_in_sip_rth_proceeds():
    conn, _ = _cut(rows=_live(), from_session=None, coverage=COVER)
    assert conn.cur.inserts("bar_kind_cutover")[0][2:4] == (None, "c1")


def test_a_revert_does_not_judge_a_sip_raw_session_before_the_cutover():
    before = [
        datetime(2026, 11, 30, 14, 30, tzinfo=UTC) + timedelta(minutes=5 * i) for i in range(78)
    ]
    conn, _ = _cut(
        rows=_live(), from_session=None, coverage=[(D(2026, 11, 30), "sip_raw", before), *COVER]
    )
    assert conn.cur.inserts("bar_kind_cutover")[0][2:4] == (None, "c1")


def test_a_revert_refuses_a_session_holding_sip_raw_without_sip_rth():
    cover = [c for c in COVER if c[:2] != (D(2026, 12, 2), "sip_rth")]
    with pytest.raises(ValueError, match="revert would leave sessions short of sip_rth"):
        _cut(rows=_live(), from_session=None, coverage=cover)


def test_a_revert_refuses_a_session_short_of_a_raw_slot_in_sip_rth():
    cover = [(d, k, s[:-1] if (d, k) == (D(2026, 12, 2), "sip_rth") else s) for d, k, s in COVER]
    with pytest.raises(ValueError, match="2026-12-02"):
        _cut(rows=_live(), from_session=None, coverage=cover)


def test_a_revert_ignores_sip_rth_extended_hours_and_sessions_without_raw():
    premarket = [OPEN[D(2026, 12, 1)] - timedelta(minutes=5 * (i + 1)) for i in range(10)]
    cover = [
        (D(2026, 12, 1), "sip_rth", [*premarket, *_slots(D(2026, 12, 1))]),
        (D(2026, 12, 1), "sip_raw", _slots(D(2026, 12, 1))),
        (D(2026, 12, 2), "sip_rth", _slots(D(2026, 12, 2))),
    ]
    _cut(rows=_live(), from_session=None, coverage=cover)


def test_a_1d_revert_refuses_a_sip_raw_session_without_sip_rth():
    cover = _day_cover((1, "sip_rth"), (1, "sip_raw"), (2, "sip_raw"))
    live = [("c1", "AAOX", "1d", D(2026, 12, 1), RECORDED, None)]
    with pytest.raises(ValueError, match="revert would leave sessions short"):
        _cut(timeframe="1d", rows=live, from_session=None, coverage=cover)

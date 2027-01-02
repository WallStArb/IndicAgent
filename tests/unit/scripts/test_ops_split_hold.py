"""Release of a 5m split hold: refused while Alpaca sessions are on the old scale; the hold goes and
the series is re-selected in one transaction."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import UTC, date, datetime

import pytest

from scripts.ops.bars import ops_split_hold as tool


class _Conn:
    def __init__(self) -> None:
        self.events: list[str] = []

    @contextmanager
    def transaction(self):
        try:
            yield
        except BaseException:
            self.events.append("rollback")
            raise
        self.events.append("commit")

    @contextmanager
    def cursor(self):
        yield object()


class _Cur:
    def __init__(self, dates):
        self.dates = dates

    def execute(self, *_args):
        pass

    def fetchall(self):
        return [(d,) for d in self.dates]


@pytest.mark.parametrize(
    ("hold_dates", "rows", "listed", "refused"),
    [
        ([date(2026, 12, 3)], [(date(2026, 12, 2), 3.0)], [], False),  # the usual day before
        ([date(2026, 12, 3)], [(date(2026, 12, 12), 3.0)], [], False),  # a seam-dated row
        ([date(2026, 12, 3)], [], [], True),
        ([date(2026, 12, 3)], [(date(2026, 11, 1), 3.0)], [], True),  # another split's row
        ([None], [(date(2026, 11, 18), 0.5)], [], False),  # a hand hold names no date
        ([None], [(date(2026, 11, 1), 0.5)], [], True),
        # a row for the hold's date, but the list still has a later split with none
        ([date(2026, 12, 3)], [(date(2026, 12, 2), 3.0)], ["unrecorded_split"], True),
    ],
)
def test_release_needs_the_split_row(monkeypatch, hold_dates, rows, listed, refused):
    monkeypatch.setattr(tool.split_gap, "market_split_rows", lambda conn: {"AAA": rows})
    monkeypatch.setattr(
        tool,
        "read_split_list",
        lambda conn, since, max_age_days: ([{"symbol": "AAA", "status": s} for s in listed], []),
    )

    class _Reader:
        @contextmanager
        def cursor(self):
            yield _Cur(hold_dates)

    if refused:
        with pytest.raises(ValueError, match="no-row"):
            tool.require_split_row(_Reader(), "AAA", date(2026, 11, 16))
    else:
        tool.require_split_row(_Reader(), "AAA", date(2026, 11, 16))


def _release(monkeypatch, conn, *, old: int = 0, select=None, no_row=None, row=True) -> None:
    monkeypatch.setattr(tool, "read_old_scale_sessions", lambda cur, s, since: old)

    def require(c, s, since):
        if not row:
            raise ValueError("no recorded split row; --no-row")

    monkeypatch.setattr(tool, "require_split_row", require)
    monkeypatch.setattr(
        tool,
        "release_split_hold",
        lambda cur, s, why, by, no_row=None: conn.events.append(f"release {no_row}") or 1,
    )
    monkeypatch.setattr(
        tool, "reselect", select or (lambda c, s: conn.events.append("select") or "done")
    )
    tool.release(conn, "AAA", why="row recorded", since=date(2026, 11, 16), no_row=no_row)


def test_old_scale_sessions_refuse_the_release(monkeypatch):
    conn = _Conn()
    with pytest.raises(ValueError, match="old scale"):
        _release(monkeypatch, conn, old=3)
    assert conn.events == ["rollback"]


def test_the_release_commits_only_with_the_re_selection(monkeypatch):
    conn = _Conn()
    _release(monkeypatch, conn)
    assert conn.events == ["release None", "select", "commit"]

    def boom(_conn, _symbol):
        raise RuntimeError("selection failed")

    conn = _Conn()
    with pytest.raises(RuntimeError):
        _release(monkeypatch, conn, select=boom)
    assert conn.events == ["release None", "rollback"]


def test_a_release_without_a_row_is_refused_unless_it_says_why(monkeypatch):
    conn = _Conn()
    with pytest.raises(ValueError, match="no-row"):
        _release(monkeypatch, conn, row=False)
    assert conn.events == ["rollback"]
    conn = _Conn()
    _release(monkeypatch, conn, row=False, no_row="the listing was wrong")
    assert conn.events == ["release the listing was wrong", "select", "commit"]


_ROUTED = {"unadjusted_routes": [{"vendor": "alpaca", "kind": "sip_rth"}]}
_RAW_ONLY = {"unadjusted_routes": [{"vendor": "alpaca", "kind": "raw"}]}


@pytest.mark.parametrize(
    ("rows", "checked"),
    [
        # SITM: the 12-01 route row answers the 12-04 row up to 12-01 only
        (
            [(date(2026, 12, 1), 3.0, _ROUTED), (date(2026, 12, 4), 3.0, {})],
            {date(2026, 12, 4): date(2026, 12, 2)},
        ),
        # CBSH: a route row of the split's own date leaves nothing to check
        ([(date(2026, 11, 30), 1.05, {}), (date(2026, 11, 30), 1.05, _ROUTED)], {}),
        # another split's route row (a different factor) exempts nothing
        (
            [(date(2026, 12, 1), 2.0, {}), (date(2026, 12, 4), 3.0, _ROUTED)],
            {date(2026, 12, 1): date(2026, 11, 16)},
        ),
        # a route for another kind does not rescale the 5m sip_rth answers
        ([(date(2026, 12, 1), 3.0, _RAW_ONLY)], {date(2026, 12, 1): date(2026, 11, 16)}),
    ],
)
def test_only_a_route_row_of_the_same_split_exempts_sessions(rows, checked):
    assert tool.sessions_to_check(rows, date(2026, 11, 16)) == checked


def test_an_answer_before_the_open_after_the_split_is_old_scale():
    """The nightly serves session D at 04:40 UTC on D+1, before the split opens."""

    class _Rows:
        def __init__(self):
            self.asked = []

        def execute(self, sql, params):
            self.asked.append(params)

        def fetchall(self):
            return [(date(2026, 11, 30), 1.05, {})]

        def fetchone(self):
            return (1,)

    cur = _Rows()
    assert tool.read_old_scale_sessions(cur, "CBSH", date(2026, 11, 16)) == 1
    *_, boundary = cur.asked[1]
    assert boundary == datetime(2026, 12, 1, 14, 30, tzinfo=UTC)
    assert datetime(2026, 12, 1, 4, 40, tzinfo=UTC) < boundary

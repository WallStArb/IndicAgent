"""Release of a 5m split hold: refused while Alpaca sessions are on the old scale; the hold goes and
the series is re-selected in one transaction."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date

import pytest

from scripts.ops.bars import ops_split_hold as tool


def test_a_row_that_rescales_alpaca_needs_no_re_ask():
    rows = [
        (date(2026, 11, 30), {"unadjusted_routes": [{"vendor": "alpaca", "kind": "sip_rth"}]}),
        (date(2026, 11, 30), {}),
        (date(2026, 12, 4), {}),
    ]
    assert tool.split_dates_to_check(rows) == [date(2026, 12, 4)]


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


def _release(monkeypatch, conn, *, old: int = 0, select=None) -> None:
    monkeypatch.setattr(tool, "read_old_scale_sessions", lambda cur, s, since: old)
    monkeypatch.setattr(
        tool, "release_split_hold", lambda cur, s, why, by: conn.events.append("release") or 1
    )
    monkeypatch.setattr(
        tool, "reselect", select or (lambda c, s: conn.events.append("select") or "done")
    )
    tool.release(conn, "AAA", why="row recorded", since=date(2026, 11, 16))


def test_old_scale_sessions_refuse_the_release(monkeypatch):
    conn = _Conn()
    with pytest.raises(ValueError, match="old scale"):
        _release(monkeypatch, conn, old=3)
    assert conn.events == ["rollback"]


def test_the_release_commits_only_with_the_re_selection(monkeypatch):
    conn = _Conn()
    _release(monkeypatch, conn)
    assert conn.events == ["release", "select", "commit"]

    def boom(_conn, _symbol):
        raise RuntimeError("selection failed")

    conn = _Conn()
    with pytest.raises(RuntimeError):
        _release(monkeypatch, conn, select=boom)
    assert conn.events == ["release", "rollback"]

"""Todo 704: `IcMeasure.open_tf` never reads on a connection that idled across the panel build.

The build takes hours, past the database's idle_session_timeout (60 min), and the server then
closes any connection left idle across it (dry run A, 2026-11-29: IdleSessionTimeout on the
`after` digests). The fake server here kills every connection open while the build runs; the
session must still take `after`, the feature rows and the block fetch, on a live connection.
"""

from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from services import ic_measure


class _ServerClosed(Exception):
    """What psycopg raises on a connection the server closed (IdleSessionTimeout)."""


class _FakeServer:
    def __init__(self) -> None:
        self.open: list[_FakeConn] = []
        self.opened = 0

    @contextmanager
    def connect(self, dsn: str) -> Any:
        conn = _FakeConn(self, self.opened)
        self.opened += 1
        self.open.append(conn)
        try:
            yield conn
        finally:
            self.open.remove(conn)

    def idle_timeout(self) -> None:
        for conn in self.open:
            conn.killed = True


class _FakeConn:
    def __init__(self, server: _FakeServer, number: int) -> None:
        self.server, self.number, self.killed, self.autocommit = server, number, False, False
        self.reads: list[str] = []

    def read(self, what: str) -> None:
        if self.killed:
            raise _ServerClosed(f"connection {self.number} was closed by the server ({what})")
        self.reads.append(what)


def _patch(monkeypatch: pytest.MonkeyPatch, server: _FakeServer) -> None:
    monkeypatch.setattr(ic_measure, "short_lived_conn", server.connect)
    monkeypatch.setattr(ic_measure, "horizons_for", lambda apr, tf: (1,))
    monkeypatch.setattr(ic_measure, "load_params", lambda apr, tf: SimpleNamespace())
    monkeypatch.setattr(ic_measure.IcMeasure, "_universe", lambda self, tf: (["AAA"], None))

    def start(self: Any, conn: _FakeConn, tf: str, symbols: Any) -> datetime:
        conn.read("start")
        return datetime(2003, 9, 10, tzinfo=UTC)

    def digests(conn: _FakeConn, tf: str, symbols: Any, start: Any, end: Any) -> dict:
        conn.read("digests")
        return {"AAA": "d"}

    async def build(*args: Any) -> list[str]:
        server.idle_timeout()  # the hours-long build: every connection open now goes idle past 60 min
        return ["panel"]

    def long_form(conn: _FakeConn, *args: Any) -> Any:
        conn.read("feature rows")
        return SimpleNamespace(bar_ts=[], symbols=["AAA"])

    def names(conn: _FakeConn, table: str) -> list[str]:
        conn.read("feature names")
        return []

    def fetcher(self: Any, conn: _FakeConn, run: Any, ctx: Any, keys: Any) -> Any:
        return lambda block: conn.read("block fetch")

    monkeypatch.setattr(ic_measure.IcMeasure, "_start", start)
    monkeypatch.setattr(ic_measure, "bar_content_digests", digests)
    monkeypatch.setattr(ic_measure, "build_target_panels", build)
    monkeypatch.setattr(
        ic_measure.research_panel, "load", lambda p: SimpleNamespace(symbols=["AAA"])
    )
    monkeypatch.setattr(
        ic_measure, "check_bar_digests", lambda before, after, used, allow_absent: []
    )
    monkeypatch.setattr(ic_measure, "fetch_long_form", long_form)
    monkeypatch.setattr(ic_measure, "make_tf_context", lambda *args: SimpleNamespace())
    monkeypatch.setattr(ic_measure, "identity_snapshot", lambda *args: {})
    monkeypatch.setattr(ic_measure, "feature_names", names)
    monkeypatch.setattr(ic_measure.IcMeasure, "_block_fetcher", fetcher)


def _measure() -> ic_measure.IcMeasure:
    args = argparse.Namespace(
        dry_run=True, allow_absent_digests=False, feature_table="fv", run_id="r"
    )
    return ic_measure.IcMeasure(args, "postgresql://fake")


def test_no_read_after_the_panel_build_uses_a_connection_that_idled_across_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = _FakeServer()
    _patch(monkeypatch, server)
    apr = {ic_measure._FETCH_CHUNK_KEY: 1000}
    with _measure().open_tf(apr, "1d", datetime(2025, 12, 24, 5, 15, tzinfo=UTC)) as session:
        session.fetch(["AAA"])  # the block fetch runs on the session's live connection
        live = session.read_conn
        assert live.autocommit and not live.killed
        assert live.reads == ["digests", "feature rows", "feature names", "block fetch"]
    assert server.open == []  # both connections are closed when the session ends
    assert server.opened == 2  # one before the build (start, before), one after it


def test_the_old_shape_fails_on_the_same_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fake is a real check: a connection kept across the build is closed under it."""
    server = _FakeServer()
    _patch(monkeypatch, server)
    with server.connect("dsn") as kept:
        kept.read("before")
        server.idle_timeout()
        with pytest.raises(_ServerClosed):
            kept.read("after")

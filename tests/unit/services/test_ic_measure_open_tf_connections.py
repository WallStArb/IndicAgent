"""Todo 704: `IcMeasure.open_tf` never reads on a connection that idled across the panel build.

The build takes hours, past the database's idle_session_timeout (60 min), and the server then
closes any connection left idle across it (dry run A, 2026-11-29: IdleSessionTimeout on the
`after` digests). The fake server here kills every connection open while the build runs; the
session must still take `after`, the feature rows and the block fetch, on a live connection.
"""

from __future__ import annotations

import argparse
import dataclasses
from contextlib import contextmanager
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import pytest
import structlog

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
        self.executed: list[str] = []

    def execute(self, statement: str) -> None:
        self.read(statement)
        self.executed.append(statement)

    def commit(self) -> None:
        return None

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
    apr = {ic_measure._FETCH_CHUNK_KEY: 1000, ic_measure._TIME_CHUNK_KEY.format(tf="1d"): 0}
    with _measure().open_tf(apr, "1d", datetime(2025, 12, 24, 5, 15, tzinfo=UTC)) as session:
        session.fetch(["AAA"])  # the block fetch runs on the session's live connection
        live = session.read_conn
        assert live.autocommit and not live.killed
        assert live.executed == [ic_measure._NO_IDLE_TIMEOUT_SQL]  # compute between reads
        assert live.reads == [
            ic_measure._NO_IDLE_TIMEOUT_SQL,
            "digests",
            "feature rows",
            "feature names",
            "block fetch",
        ]
    assert server.open == []  # both connections are closed when the session ends
    assert server.opened == 2  # one before the build (start, before), one after it


def test_open_tf_logs_the_wall_seconds_of_each_build_phase_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Todo 709: a silent hours-long build cannot be told from a wedge."""
    _patch(monkeypatch, _FakeServer())
    apr = {ic_measure._FETCH_CHUNK_KEY: 1000, ic_measure._TIME_CHUNK_KEY.format(tf="1d"): 0}
    with structlog.testing.capture_logs() as logs:
        with _measure().open_tf(apr, "1d", datetime(2025, 12, 24, 5, 15, tzinfo=UTC)):
            pass
    phases = [line for line in logs if line["event"] == "ic_measure.open_tf_phase"]
    assert [line["phase"] for line in phases] == [
        "setup",
        "target_panels",
        "after_digests",
        "feature_keys",
        "tf_context",
    ]
    assert all(line["tf"] == "1d" and line["seconds"] >= 0 for line in phases)


def test_the_fake_server_kills_a_connection_kept_across_the_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A self-test of the fake (not of open_tf): a connection kept across the build is closed
    under it, so the first test's pass means open_tf kept none."""
    server = _FakeServer()
    _patch(monkeypatch, server)
    with server.connect("dsn") as kept:
        kept.read("before")
        server.idle_timeout()
        with pytest.raises(_ServerClosed):
            kept.read("after")


def test_each_timeframe_writes_on_its_own_session_closed_before_the_next_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The write connection opens on the first write, after a timeframe's panel build; one write
    session per timeframe, closed before the next timeframe starts, so it never idles across the
    next build (todo 704, the adjacent trap)."""
    sessions: list[Any] = []
    seen: list[tuple[str, int, bool]] = []

    class _Write:
        def __init__(self, dsn: str) -> None:
            self.closed = False
            sessions.append(self)

        def close(self) -> None:
            self.closed = True

    def run_tf(self: Any, write: _Write, apr: Any, tf: str, jobs: Any, oos: Any) -> None:
        seen.append((tf, sessions.index(write), all(s.closed for s in sessions[:-1])))

    monkeypatch.setattr(ic_measure, "_WriteSession", _Write)
    monkeypatch.setattr(ic_measure.IcMeasure, "_run_tf", run_tf)
    _measure()._run_tfs(["1d", "1h"], {}, [], datetime(2025, 12, 24, 5, 15, tzinfo=UTC))
    assert seen == [("1d", 0, True), ("1h", 1, True)]
    assert all(s.closed for s in sessions)


def test_the_sweep_recorder_holds_no_connection_across_the_panel_build(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """ic_sweep_recorder reads its APR and concepts on a connection it closes before open_tf, so
    none of its own idles across the build (todo 704)."""
    from services import ic_sweep_recorder as recorder

    @dataclasses.dataclass(frozen=True)
    class _Run:
        horizons: tuple[int, ...]

    @dataclasses.dataclass(frozen=True)
    class _Session:
        run: _Run

    server = _FakeServer()
    during: list[int] = []
    monkeypatch.setattr(recorder, "short_lived_conn", server.connect)
    values = {recorder.MIN_NAMES_KEY: 5, recorder._VINTAGE_KEY: "v1"}
    cfg = SimpleNamespace(get_sync=lambda key, default: values.get(key, "2025-12-24T05:15:00Z"))
    monkeypatch.setattr(recorder, "load_config_service_sync", lambda conn: cfg)
    monkeypatch.setattr(recorder, "apr_keys_read", lambda tf: set())
    monkeypatch.setattr(recorder, "_concept_names", lambda conn: {"f"})

    class _Runner:
        def __init__(self, args: Any, dsn: str) -> None:
            pass

        @contextmanager
        def open_tf(self, apr: Any, tf: str, oos: Any) -> Any:
            during.append(len(server.open))  # the build runs inside open_tf
            yield _Session(run=_Run(horizons=(1,)))

    monkeypatch.setattr(recorder, "IcMeasure", _Runner)
    monkeypatch.setattr(recorder, "_horizons", lambda requested, available: (1,))

    async def measured(*args: Any) -> Any:
        return SimpleNamespace(names=[])

    async def record(*args: Any, **kwargs: Any) -> dict:
        return {}

    monkeypatch.setattr(recorder, "_measure_observed", measured)
    monkeypatch.setattr(recorder, "record_blocks", record)
    args = argparse.Namespace(
        tf="1d",
        dry_run=True,
        symbols=None,
        start=None,
        feature_table="fv",
        allow_absent_digests=False,
        run_id="r",
        features=None,
        horizons=None,
        declared_n_looks=None,
    )
    recorder.run(args, "postgresql://fake")
    assert during == [0]


def test_a_failed_write_session_entry_leaves_no_half_open_connection(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """_WriteSession keeps its connection only once the compressed write session is entered: a
    failed entry closes it, and the next unit's write opens a fresh one (todo 704 review)."""
    server = _FakeServer()
    entries: list[int] = []

    @contextmanager
    def write_session(conn: _FakeConn, table: str) -> Any:
        entries.append(conn.number)
        if len(entries) == 1:
            raise RuntimeError("decompression refused")
        yield

    monkeypatch.setattr(ic_measure, "short_lived_conn", server.connect)
    monkeypatch.setattr(ic_measure, "compressed_hypertable_write_session", write_session)
    write = ic_measure._WriteSession("postgresql://fake")
    with pytest.raises(RuntimeError, match="decompression refused"):
        write.connection()
    assert server.open == [] and write._conn is None
    conn = write.connection()
    assert conn.number == 1 and server.open == [conn]
    write.close()
    assert server.open == []


def test_the_session_connections_close_when_the_body_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    server = _FakeServer()
    _patch(monkeypatch, server)
    apr = {ic_measure._FETCH_CHUNK_KEY: 1000, ic_measure._TIME_CHUNK_KEY.format(tf="1d"): 0}
    with (
        pytest.raises(RuntimeError, match="unit failed"),
        _measure().open_tf(apr, "1d", datetime(2025, 12, 24, 5, 15, tzinfo=UTC)),
    ):
        raise RuntimeError("unit failed")
    assert server.open == [] and server.opened == 2

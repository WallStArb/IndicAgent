"""--close: a started run is recorded completed or failed through the runner (todo 702, lead e2)."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from typing import Any

import pytest

from services import corpus_rerun as cr
from services.rebuild_preconditions import CheckResult

RUN = "0380ad27-d0d0-4119-aec9-3fdcc130d746"
AT = datetime(2026, 12, 4, 10, 30, tzinfo=UTC)
DONE = {"data_gate": "completed", "pin_gate": "completed", "ic_measure": "completed"}


def test_completed_needs_the_ic_measure_completed() -> None:
    caveat = cr.close_caveat("started", {**DONE, "canary": "failed"}, "completed", " ok ", AT)
    assert caveat == {
        "code": "run_closed",
        "status": "completed",
        "reason": "ok",
        "closed_at": "2026-12-04T10:30:00Z",
        "steps_not_completed": {"canary": "failed"},
    }
    for steps in ({**DONE, "ic_measure": "started"}, {"pilot": "completed"}):
        with pytest.raises(cr.CloseRefused, match="ic_measure"):
            cr.close_caveat("started", steps, "completed", "ok", AT)


def test_failed_closes_from_any_point() -> None:
    caveat = cr.close_caveat("started", {"pilot": "started"}, "failed", "abandoned", AT)
    assert caveat["status"] == "failed"
    assert caveat["steps_not_completed"] == {"pilot": "started"}


@pytest.mark.parametrize(
    ("run_status", "status", "reason", "match"),
    [
        (None, "failed", "x", "no such"),
        ("failed", "failed", "x", "already 'failed'"),
        ("completed", "completed", "x", "already 'completed'"),
        ("started", "failed", "  ", "reason"),
        ("started", "abandoned", "x", "--status"),
    ],
)
def test_refusals(run_status: str | None, status: str, reason: str, match: str) -> None:
    with pytest.raises(cr.CloseRefused, match=match):
        cr.close_caveat(run_status, DONE, status, reason, AT)


class Events:
    def __init__(self) -> None:
        self.seen: list[str] = []

    def info(self, event: str, **_: Any) -> None:
        self.seen.append(event)

    warning = info


@pytest.fixture(autouse=True)
def quiet_host(monkeypatch: pytest.MonkeyPatch) -> Events:
    """No writer process live, and the log events recorded (this host may run a real runner)."""
    monkeypatch.setattr(cr, "_live_writer_check", lambda: CheckResult("no_live_run", True, ""))
    events = Events()
    monkeypatch.setattr(cr, "_logger", events)
    return events


class FakeStore:
    def __init__(self, lock: bool = True, status: str | None = "started", moved: bool = True):
        self.lock, self.status, self.moved = lock, status, moved
        self.closed: list[tuple[str, str, dict[str, Any]]] = []

    def try_lock(self) -> bool:
        return self.lock

    def run_status(self, run_id: str) -> str | None:
        return self.status

    def step_statuses(self, run_id: str) -> dict[str, str]:
        return dict(DONE)

    def close_run(self, run_id: str, status: str, caveat: dict[str, Any]) -> bool:
        self.closed.append((run_id, status, caveat))
        return self.moved

    def load_run(self, run_id: str) -> Any:
        raise AssertionError("a closed run must be refused before it is loaded")


def _run(monkeypatch: pytest.MonkeyPatch, store: FakeStore, status: str = "completed") -> int:
    monkeypatch.setattr(cr, "RunStore", lambda conn: store)
    args = argparse.Namespace(close=RUN, status=status, reason="IC measure and recheck passed")
    return cr._close_command(args, conn=None)


def test_close_writes_once_under_the_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    store = FakeStore()
    assert _run(monkeypatch, store) == 0
    [(run_id, status, caveat)] = store.closed
    assert (run_id, status, caveat["code"]) == (RUN, "completed", "run_closed")


@pytest.mark.parametrize(
    "store", [FakeStore(lock=False), FakeStore(status="failed"), FakeStore(moved=False)]
)
def test_close_refuses_loudly(
    monkeypatch: pytest.MonkeyPatch, store: FakeStore, quiet_host: Events
) -> None:
    assert _run(monkeypatch, store) == 1
    if not store.lock or store.status != "started":
        assert store.closed == []
    assert quiet_host.seen == ["corpus_rerun.close_refused"]


def test_close_refuses_while_a_writer_process_is_live(monkeypatch: pytest.MonkeyPatch) -> None:
    """The session-level lock frees when the server kills the runner's session mid-step, while
    the runner process keeps computing: the process check is the guard that still holds."""
    live = CheckResult("no_live_run", False, "live writer process(es): 4242 python -m ic_measure")
    monkeypatch.setattr(cr, "_live_writer_check", lambda: live)
    store = FakeStore()
    assert _run(monkeypatch, store, status="failed") == 1
    assert store.closed == []


class Cursor:
    def __init__(self, rowcount: int) -> None:
        self.rowcount, self.calls = rowcount, []

    def __enter__(self) -> Cursor:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, sql: str, params: tuple[Any, ...]) -> None:
        self.calls.append((" ".join(sql.split()), params))


class Conn:
    def __init__(self, rowcount: int) -> None:
        self.cur = Cursor(rowcount)

    def cursor(self) -> Cursor:
        return self.cur


@pytest.mark.parametrize(("rowcount", "moved"), [(1, True), (0, False)])
def test_close_sql_moves_only_a_started_run_and_appends(rowcount: int, moved: bool) -> None:
    conn = Conn(rowcount)
    caveat = {"code": "run_closed", "status": "failed"}
    assert cr.RunStore(conn).close_run(RUN, "failed", caveat) is moved
    [(sql, params)] = conn.cur.calls
    assert sql == (
        "UPDATE corpus_run SET status = %s, caveats = caveats || jsonb_build_array(%s::jsonb) "
        "WHERE run_id = %s AND status = 'started'"
    )
    assert (params[0], params[1].obj, params[2]) == ("failed", caveat, RUN)


@pytest.mark.parametrize("run_status", ["failed", "completed", None])
def test_runner_refuses_a_closed_run_before_any_step(
    monkeypatch: pytest.MonkeyPatch, run_status: str | None, quiet_host: Events
) -> None:
    """A relaunch (ic_measure_launch.sh runs --through ic_measure) after --close writes nothing."""
    monkeypatch.setattr(cr, "Settings", lambda: None)
    monkeypatch.setattr(cr, "_connect", lambda settings: Conn(0))
    monkeypatch.setattr(cr, "setup_service_logging", lambda path: None)
    monkeypatch.setattr(cr, "flush_and_shutdown_metrics", lambda: None)
    monkeypatch.setattr(cr, "RunStore", lambda conn: FakeStore(status=run_status))
    monkeypatch.setattr(Conn, "close", lambda self: None, raising=False)
    assert cr.main(["--run-id", RUN, "--through", "ic_measure"]) == 1
    assert quiet_host.seen == ["corpus_rerun.closed_run_refused"]


def test_close_arguments() -> None:
    args = cr._parse_args(["--close", RUN, "--status", "failed", "--reason", "abandoned"])
    assert (args.close, args.status, args.reason) == (RUN, "failed", "abandoned")
    for argv in (
        ["--close", RUN],
        ["--close", RUN, "--status", "failed"],
        ["--close", RUN, "--status", "done", "--reason", "x"],
        ["--run-id", RUN, "--step", "pilot", "--status", "failed"],
        ["--close", RUN, "--run-id", RUN, "--status", "failed", "--reason", "x"],
    ):
        with pytest.raises(SystemExit):
            cr._parse_args(argv)


def test_runner_takes_a_started_run_to_load_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """The resume path: a started run passes the closed-run guard and is loaded (the guard
    mutated to refuse every run fails here)."""

    class Loaded(Exception):
        pass

    def load_run(self: FakeStore, run_id: str) -> Any:
        raise Loaded(run_id)

    monkeypatch.setattr(cr, "Settings", lambda: None)
    monkeypatch.setattr(cr, "_connect", lambda settings: Conn(0))
    monkeypatch.setattr(cr, "setup_service_logging", lambda path: None)
    monkeypatch.setattr(cr, "flush_and_shutdown_metrics", lambda: None)
    monkeypatch.setattr(cr, "RunStore", lambda conn: FakeStore(status="started"))
    monkeypatch.setattr(FakeStore, "load_run", load_run)
    monkeypatch.setattr(Conn, "close", lambda self: None, raising=False)
    with pytest.raises(Loaded, match=RUN):
        cr.main(["--run-id", RUN, "--through", "ic_measure"])

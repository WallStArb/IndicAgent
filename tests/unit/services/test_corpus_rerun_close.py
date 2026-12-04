"""--close: a started run is recorded completed or failed through the runner (todo 702, lead e2)."""

from __future__ import annotations

import argparse
from datetime import UTC, datetime
from typing import Any

import pytest

from services import corpus_rerun as cr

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
def test_close_refuses_loudly(monkeypatch: pytest.MonkeyPatch, store: FakeStore) -> None:
    assert _run(monkeypatch, store) == 1
    if not store.lock or store.status != "started":
        assert store.closed == []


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

"""The coverage ledger rebuild wrapper: ledger lock first, writer role, one commit."""

from __future__ import annotations

import pytest

from scripts.ops.bars import ops_coverage_rebuild
from scripts.ops.bars.ops_coverage_rebuild import rebuild_ledger
from services.ohlcv_coverage_writer import _LEDGER_LOCK_EXCLUSIVE_SQL

_STALE = ("AAA", "5m", "ibkr", None, None, 10, None)
_FRESH = ("AAA", "5m", "ibkr", None, None, 0, None)


class _Cursor:
    def __init__(self, events: list[str]) -> None:
        self._events, self._reads = events, 0

    def __enter__(self) -> _Cursor:
        return self

    def __exit__(self, *exc: object) -> None:
        return None

    def execute(self, sql: str, params: object = None) -> None:
        if sql == _LEDGER_LOCK_EXCLUSIVE_SQL:  # the shared form would not do
            self._events.append("ledger_lock")
        elif "set_config('lock_timeout'" in sql:
            self._events.append(f"lock_timeout={params[0] if params else 0}")
        else:
            self._events.append("read" if sql.lstrip().startswith("SELECT") else sql)

    def fetchall(self) -> list[tuple]:
        self._reads += 1
        return [_STALE] if self._reads == 1 else [_FRESH]


class _Conn:
    def __init__(self, events: list[str]) -> None:
        self._events = events

    def cursor(self) -> _Cursor:
        return _Cursor(self._events)

    def commit(self) -> None:
        self._events.append("commit")

    def rollback(self) -> None:
        self._events.append("rollback")

    def close(self) -> None:
        self._events.append("close")


def _run(events: list[str], *, apply: bool, fail: bool = False):
    def rebuild(cur: _Cursor) -> int:
        events.append("rebuild")
        if fail:
            raise RuntimeError("boom")
        return 1

    def connect(dsn: str, **kwargs: object) -> _Conn:
        assert not kwargs, "an autocommit connection would break SET LOCAL ROLE and the rollback"
        return _Conn(events)

    return rebuild_ledger(
        "dsn",
        apply=apply,
        lock_timeout_s=900,
        connect=connect,
        rebuild=rebuild,
    )


def test_apply_takes_the_ledger_lock_sets_the_writer_role_rebuilds_and_commits_once():
    events: list[str] = []
    assert _run(events, apply=True) == {"ibkr": 1}
    assert events == [
        "lock_timeout=900s",  # the bound is set before the lock statement (todo 728)
        "ledger_lock",
        "lock_timeout=0",
        "read",
        "SET LOCAL ROLE bar_derivation_writer",
        "rebuild",
        "read",
        "commit",
        "close",
    ]


def test_a_dry_run_reports_the_drift_and_rolls_back_without_committing():
    events: list[str] = []
    assert _run(events, apply=False) == {"ibkr": 1}
    assert "commit" not in events and events.count("rollback") >= 1


def test_a_rebuild_failure_rolls_back_and_never_commits():
    events: list[str] = []
    with pytest.raises(RuntimeError):
        _run(events, apply=True, fail=True)
    assert "commit" not in events and events[-1] == "close" and "rollback" in events


def test_main_runs_the_rebuild_without_asking_which_writers_are_active(monkeypatch):
    seen = {}

    def fake(dsn: str, *, apply: bool, lock_timeout_s: int):
        seen.update(apply=apply, lock_timeout_s=lock_timeout_s)
        return {"ibkr": 1}

    class _AprCursor:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

    class _AprConn(_AprCursor):
        def cursor(self):
            return _AprCursor()

    monkeypatch.setattr(ops_coverage_rebuild.psycopg, "connect", lambda dsn: _AprConn())
    monkeypatch.setattr(ops_coverage_rebuild, "read_apr_value", lambda cur, key, default: 123)

    monkeypatch.setattr(ops_coverage_rebuild, "setup_service_logging", lambda *_: None)
    monkeypatch.setattr(ops_coverage_rebuild, "rebuild_ledger", fake)
    assert ops_coverage_rebuild.main(["--apply"]) == 0
    assert seen == {"apply": True, "lock_timeout_s": 123}
    assert not hasattr(
        ops_coverage_rebuild, "running_writers"
    )  # todo 642: the ledger lock replaced it

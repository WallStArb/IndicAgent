"""The grid pass's wall-time budget, resume and backlog rule (todo 753).

A --changed-only pass over the discovered symbols stops at a chunk boundary once its wall time
reaches infra.bar_derivation.grid_budget_s, records the last symbol it reached in its batch
detail, exits 0, and the next run starts after that symbol. A pass that stops at the budget
grid_budget_backlog_runs times in a row fails loudly. An explicit symbol list or a full pass is
never budgeted. Fakes only, no DB; the per-symbol work is stubbed so the test reads the loop.
"""

from __future__ import annotations

import asyncio
import json

import pytest

from services import bar_derivation
from services.bar_derivation import (
    BarDerivation,
    _backlog_exceeded,
    _detail_dict,
    _resume_order,
    _SymbolResult,
)
from tests.unit._apr_rows import apr_records

_SYMBOLS = [f"S{i:02d}" for i in range(25)]  # three chunks of 10, 10 and 5


def test_resume_order_starts_after_the_stopping_symbol_and_wraps():
    assert _resume_order(["A", "B", "C", "D"], None) == ["A", "B", "C", "D"]
    assert _resume_order(["A", "B", "C", "D"], "B") == ["C", "D", "A", "B"]
    assert _resume_order(["A", "B", "C", "D"], "D") == ["A", "B", "C", "D"]
    # A stopping symbol that has since left the discovered set still orders by name.
    assert _resume_order(["A", "C", "D"], "B") == ["C", "D", "A"]


def test_backlog_needs_this_pass_and_the_runs_before_it_all_stopped():
    assert not _backlog_exceeded([True, True], False, 3)
    assert _backlog_exceeded([True, True], True, 3)
    assert not _backlog_exceeded([True, False], True, 3)
    assert not _backlog_exceeded([True], True, 3)  # too little history to call a backlog
    assert _backlog_exceeded([], True, 1)


def test_detail_reads_both_decoded_and_text_jsonb():
    assert _detail_dict({"a": 1}) == {"a": 1}
    assert _detail_dict('{"a": 1}') == {"a": 1}
    assert _detail_dict(None) == {}


class _Conn:
    def __init__(self, apr: dict[str, str], prior: list[dict]) -> None:
        self.apr = apr
        self.prior = prior
        self.closed_detail: dict | None = None
        self.closed_status: str | None = None

    class _Txn:
        async def __aenter__(self) -> None:
            return None

        async def __aexit__(self, *exc: object) -> bool:
            return False

    def transaction(self) -> _Conn._Txn:
        return self._Txn()

    async def fetch(self, sql: str, *args: object) -> list[object]:
        if "config_state" in sql:
            return apr_records(self.apr)
        if "DISTINCT symbol" in sql:
            return [(s,) for s in _SYMBOLS]
        if "/* prior_grid_batches */" in sql:
            return [{"detail": json.dumps(d)} for d in self.prior]
        raise AssertionError(f"unexpected fetch: {sql}")

    async def fetchval(self, sql: str, *args: object) -> object:
        assert "bar_derivation_batch" in sql
        return "11111111-1111-1111-1111-111111111111"

    async def execute(self, sql: str, *args: object) -> str:
        if "UPDATE bar_derivation_batch" in sql:
            self.closed_status = str(args[1])
            self.closed_detail = json.loads(str(args[2]))
        return "UPDATE 1"


class _Pool:
    def __init__(self, conn: _Conn) -> None:
        self.conn = conn

    class _Acquire:
        def __init__(self, conn: _Conn) -> None:
            self.conn = conn

        async def __aenter__(self) -> _Conn:
            return self.conn

        async def __aexit__(self, *exc: object) -> bool:
            return False

    def acquire(self) -> _Pool._Acquire:
        return self._Acquire(self.conn)


@pytest.fixture
def seen(monkeypatch) -> list[str]:
    """Stub the per-symbol work and the stage lock; record the symbols in processing order."""
    order: list[str] = []

    async def _run_symbol(self, conn, *, symbol, batch_id, limits):
        order.append(symbol)
        return _SymbolResult("unchanged", None, 0)

    class _Released:
        async def close(self) -> None:
            return None

    async def _lock(dsn, stage):
        return _Released()

    monkeypatch.setattr(BarDerivation, "_run_symbol", _run_symbol)
    monkeypatch.setattr(bar_derivation, "acquire_stage_lock", _lock)
    return order


def _apr(budget_s: str, backlog: str = "3") -> dict[str, str]:
    return {
        "infra.bar_derivation.grid_symbol_batch": "10",
        "infra.selection_gate.request_load_match_s": "120",
        "infra.bar_derivation.grid_budget_s": budget_s,
        "infra.bar_derivation.grid_budget_backlog_runs": backlog,
    }


def _run(
    conn: _Conn,
    *,
    changed_only: bool = True,
    symbols: list[str] | None = None,
    apply: bool = True,
) -> dict:
    writer = BarDerivation(
        "postgresql://unused",
        stage="grid",
        symbols=symbols,
        changed_only=changed_only,
        apply=apply,
    )
    return asyncio.run(writer.execute(_Pool(conn)))


def test_a_spent_budget_stops_after_the_first_chunk_and_records_where(seen):
    conn = _Conn(_apr("0"), prior=[])
    totals = _run(conn)
    assert seen == _SYMBOLS[:10]
    assert totals["unchanged"] == 10
    assert conn.closed_detail is not None
    assert conn.closed_detail["stopped_at_budget"] is True
    assert conn.closed_detail["resume_after"] == "S09"
    assert conn.closed_detail["symbols_remaining"] == 15


def test_the_next_run_resumes_after_the_recorded_symbol(seen):
    prior = [{"budget_s": 14400, "stopped_at_budget": True, "resume_after": "S09"}]
    conn = _Conn(_apr("86400"), prior=prior)
    _run(conn)
    assert seen == _SYMBOLS[10:] + _SYMBOLS[:10]
    assert conn.closed_detail is not None
    assert conn.closed_detail["stopped_at_budget"] is False
    assert conn.closed_detail["resume_after"] is None


def test_a_finished_last_pass_starts_from_the_top(seen):
    prior = [{"budget_s": 14400, "stopped_at_budget": False, "resume_after": None}]
    _run(_Conn(_apr("86400"), prior=prior))
    assert seen == _SYMBOLS


def test_the_backlog_run_fails_loudly_after_closing_its_batch(seen):
    prior = [
        {"budget_s": 14400, "stopped_at_budget": True, "resume_after": "S19"},
        {"budget_s": 14400, "stopped_at_budget": True, "resume_after": "S09"},
    ]
    conn = _Conn(_apr("0", backlog="3"), prior=prior)
    with pytest.raises(RuntimeError, match="3 runs in a row; 15 symbols left"):
        _run(conn)
    assert seen == _SYMBOLS[20:] + _SYMBOLS[:5]
    assert conn.closed_detail is not None
    assert conn.closed_detail["resume_after"] == "S04"


@pytest.mark.parametrize(
    "kwargs",
    [{"changed_only": False}, {"changed_only": True, "symbols": _SYMBOLS}],
    ids=["full-pass", "explicit-symbols"],
)
def test_full_passes_and_explicit_lists_are_never_budgeted(seen, kwargs):
    conn = _Conn(_apr("0"), prior=[])
    _run(conn, **kwargs)
    assert seen == _SYMBOLS
    assert conn.closed_detail is not None
    assert conn.closed_detail["stopped_at_budget"] is False
    assert conn.closed_detail["budget_s"] is None


def test_only_budgeted_batches_feed_the_cursor():
    """A manual --changed-only --symbols run writes budget_s null and must not reset the
    nightly cursor (review of becafdbf7)."""
    sql = bar_derivation._PRIOR_GRID_BATCHES_SQL
    assert "detail ->> 'budget_s' IS NOT NULL" in sql
    assert "status <> 'running'" in sql


def test_a_crash_keeps_the_cursor_and_fails_the_batch(seen, monkeypatch):
    calls = {"n": 0}

    async def _run_symbol(self, conn, *, symbol, batch_id, limits):
        calls["n"] += 1
        if symbol == "S15":
            raise ConnectionError("dropped")
        seen.append(symbol)
        return _SymbolResult("unchanged", None, 0)

    monkeypatch.setattr(BarDerivation, "_run_symbol", _run_symbol)
    prior = [{"budget_s": 14400, "stopped_at_budget": True, "resume_after": "S04"}]
    conn = _Conn(_apr("86400"), prior=prior)
    with pytest.raises(ConnectionError):
        _run(conn)
    assert conn.closed_status == "failed"
    assert conn.closed_detail is not None
    # S05..S14 finished as one chunk; the crash came inside the next chunk.
    assert conn.closed_detail["resume_after"] == "S14"
    assert conn.closed_detail["stopped_at_budget"] is False
    assert conn.closed_detail["symbols_remaining"] == 15


def test_a_crash_with_no_progress_clears_the_cursor(seen, monkeypatch):
    """A symbol that always raises in its chunk must not pin every later run there
    (re-review of ed91c1abf): with no chunk finished, the next run starts from the top."""

    async def _run_symbol(self, conn, *, symbol, batch_id, limits):
        raise ConnectionError("dropped")

    monkeypatch.setattr(BarDerivation, "_run_symbol", _run_symbol)
    prior = [{"budget_s": 14400, "stopped_at_budget": True, "resume_after": "S04"}]
    conn = _Conn(_apr("86400"), prior=prior)
    with pytest.raises(ConnectionError):
        _run(conn)
    assert conn.closed_detail is not None
    assert conn.closed_status == "failed"
    assert conn.closed_detail["resume_after"] is None
    assert conn.closed_detail["symbols_remaining"] == 25


def test_a_crashed_pass_is_resumed_by_the_next_run(seen):
    prior = [{"budget_s": 14400, "stopped_at_budget": False, "resume_after": "S14"}]
    _run(_Conn(_apr("86400"), prior=prior))
    assert seen == _SYMBOLS[15:] + _SYMBOLS[:15]


def test_a_dry_run_is_never_budgeted(seen):
    _run(_Conn(_apr("0"), prior=[]), apply=False)
    assert seen == _SYMBOLS

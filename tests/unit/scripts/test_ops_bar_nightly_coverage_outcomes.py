"""The nightly counts the coverage outcomes it committed (todo 614 row 21b): after the flush
transaction, per (provider, timeframe, status); a dry run or a failed transaction counts none."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest

from scripts.ops.bars import ops_bar_nightly as nightly

AT = datetime(2026, 11, 28, 4, 40, tzinfo=UTC)


class _Recorder:
    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def add(self, value, attributes) -> None:
        self.calls.append((value, dict(attributes)))


class _Sink:
    def flush(self) -> int:
        return 0

    def pending(self) -> int:
        return 0

    def discard(self) -> None:
        return None


class _Conn:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail

    def transaction(self):
        return self

    def cursor(self):
        return self

    def execute(self, *args) -> None:
        return None

    def __enter__(self):
        return self

    def __exit__(self, *exc) -> bool:
        return False


def _sink(monkeypatch, conn: _Conn) -> tuple[nightly._NightlySink, _Recorder]:
    recorder = _Recorder()
    monkeypatch.setattr(nightly, "COVERAGE_OUTCOMES", recorder)

    def record(cur, symbol, timeframe, status, answered_at, *, provider):
        if conn.fail:
            raise RuntimeError("ledger write refused")

    monkeypatch.setattr(nightly, "record_fetch_outcome", record)
    sink = nightly._NightlySink(_Sink(), conn, provider="alpaca")
    sink._newest = {
        ("AAA", "1d"): (AT, "ok"),
        ("BBB", "1d"): (AT, "ok"),
        ("AAA", "5m"): (AT, "error"),
    }
    return sink, recorder


def test_a_written_flush_counts_its_committed_outcomes(monkeypatch) -> None:
    sink, recorder = _sink(monkeypatch, _Conn())
    sink.flush(write=True)
    assert sorted(recorder.calls, key=lambda c: (c[1]["timeframe"], c[1]["status"])) == [
        (2, {"provider": "alpaca", "timeframe": "1d", "status": "ok"}),
        (1, {"provider": "alpaca", "timeframe": "5m", "status": "error"}),
    ]


def test_a_dry_run_or_a_failed_transaction_counts_nothing(monkeypatch) -> None:
    sink, recorder = _sink(monkeypatch, _Conn())
    sink.flush(write=False)
    assert recorder.calls == []
    sink, recorder = _sink(monkeypatch, _Conn(fail=True))
    with pytest.raises(RuntimeError, match="ledger write refused"):
        sink.flush(write=True)
    assert recorder.calls == []

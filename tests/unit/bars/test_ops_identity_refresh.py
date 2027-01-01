"""The nightly's identity step: order, caps, and what it leaves for a person. The writers it
calls have their own tests."""

import asyncio
from contextlib import asynccontextmanager
from datetime import date
from types import SimpleNamespace

import pytest

from scripts.ops.bars import ops_identity_refresh as step
from services.ticker_entity_map_writer import InstallRefused
from src.intelligence.bars.span_end_plan import SpanEndRecord, SpanEndResult
from src.intelligence.bars.ticker_entity_map_pit import PitSpan

D = date.fromisoformat
GONE = SpanEndRecord("DEAD", "DEAD", D("2026-12-15"), "delisted")
MOVED = SpanEndRecord("OLD", "OLD", D("2026-12-16"), "renamed", "NEWT")


def span(symbol: str, start: str) -> PitSpan:
    return PitSpan(symbol, symbol, D(start), None, "r", "{}")


class _Pool:
    @asynccontextmanager
    async def acquire(self):
        yield self

    @asynccontextmanager
    async def transaction(self):
        yield


def run(monkeypatch, tmp_path, ends=(), spans=(), fail=None):
    calls: list = []

    class Raw:
        def __init__(self, dsn, roots, apply, max_rows, *, named, endpoints):
            assert apply and endpoints == ["tickers_active"]

        async def execute(self, pool):
            calls.append("capture")

    async def end_spans(conn, rows):
        calls.append(("end", [r[0] for r in rows], [r[4] for r in rows]))
        if fail:
            raise fail

    async def build(conn, data_root, gap, pinned, version, sha):
        calls.append("plan")
        return SimpleNamespace(plan=SimpleNamespace(spans=tuple(spans)))

    async def place(pool, dsn, data_root, built):
        calls.append("place")

    gap = tmp_path / "20261121_abc" / "gap_list.csv"
    gap.parent.mkdir(exist_ok=True)
    gap.write_text("x")
    monkeypatch.setattr(step, "ReferenceRawWriter", Raw)
    monkeypatch.setattr(
        step.span_ends, "build_plan", lambda root: SpanEndResult(tuple(ends), {"ODD": "why"})
    )
    monkeypatch.setattr(step.writer, "end_spans_in_transaction", end_spans)
    monkeypatch.setattr(step.writer, "build_increment_map", build)
    monkeypatch.setattr(step.loader, "latest_gap_list", lambda root: gap)
    monkeypatch.setattr(step, "_place", place)
    try:
        got = asyncio.run(step._refresh(_Pool(), "dsn", tmp_path, D("2026-12-01")))
    except InstallRefused as error:
        return error, calls
    return got, calls


def test_the_capture_loads_then_ends_apply_then_new_names_are_planned_and_placed(
    monkeypatch, tmp_path
):
    got, calls = run(monkeypatch, tmp_path, (GONE, MOVED), (span("IPO", "2026-12-31"),))
    assert calls == ["capture", ("end", ["DEAD", "OLD"], ["", "NEWT"]), "plan", "place"]
    assert got == step.Refreshed(1, 1, 1, 1, ())


def test_an_empty_night_writes_no_span_and_no_map(monkeypatch, tmp_path):
    got, calls = run(monkeypatch, tmp_path)
    assert calls == ["capture", "plan"]
    assert got == step.Refreshed(0, 0, 0, 1, ())


def test_a_broken_list_changes_nothing(monkeypatch, tmp_path):
    error, calls = run(monkeypatch, tmp_path, (GONE,) * (step.MAX_CHANGES + 1))
    assert "check the captures" in str(error) and calls == ["capture"]
    many = tuple(span(f"N{i}", "2026-12-31") for i in range(step.MAX_CHANGES))
    error, calls = run(monkeypatch, tmp_path, (GONE,), many)
    assert "check the captures" in str(error) and "place" not in calls


def test_a_refused_end_places_nothing(monkeypatch, tmp_path):
    error, calls = run(monkeypatch, tmp_path, (GONE,), (), InstallRefused("bars stored"))
    assert "bars stored" in str(error) and "plan" not in calls


def test_a_name_that_started_before_the_first_loaded_month_is_returned(monkeypatch, tmp_path):
    early, due = span("LATE", "2026-11-28"), span("IPO", "2026-12-01")
    got, _ = run(monkeypatch, tmp_path, (), (early, due))
    assert got.late == (early,)


def test_a_lock_that_is_not_granted_is_a_refusal(monkeypatch, tmp_path):
    class Closing(_Pool):
        async def close(self):
            pass

    async def pool(*args, **kwargs):
        assert kwargs["server_settings"] == {"lock_timeout": step._LOCK_TIMEOUT_MS}
        return Closing()

    async def locked(*args):
        raise step.asyncpg.LockNotAvailableError("timeout")

    monkeypatch.setattr(step, "get_settings", lambda: SimpleNamespace(database_url="x"))
    monkeypatch.setattr(step, "create_pool", pool)
    monkeypatch.setattr(step, "_refresh", locked)
    with pytest.raises(InstallRefused, match="stayed locked"):
        step.refresh(tmp_path, D("2026-12-01"))

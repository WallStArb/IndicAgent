"""The nightly's identity step: order, caps, and what it leaves for a person. The writers it
calls have their own tests."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import date, datetime
from types import SimpleNamespace

import pytest

from scripts.ops.bars import ops_identity_refresh as step
from services.ticker_entity_map_writer import InstallRefused
from src.intelligence.bars.span_end_plan import SpanEndRecord, SpanEndResult
from src.intelligence.bars.ticker_entity_map_pit import PitSpan

D = date.fromisoformat
GONE = SpanEndRecord("DEAD", "DEAD", D("2026-12-15"), "delisted")
MOVED = SpanEndRecord("OLD", "OLD", D("2026-12-16"), "renamed", "NEWT")


UNPLACED = ({"ticker": "CRH", "disposition": "cik_known"},)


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

    async def load_capture(pool, dsn, reference):
        calls.append("capture")

    async def end_spans(conn, rows):
        calls.append(("end", [r[0] for r in rows], [r[4] for r in rows]))
        if fail:
            raise fail

    async def build(conn, data_root, gap, pinned, version, sha):
        calls.append("plan")
        return SimpleNamespace(plan=SimpleNamespace(spans=tuple(spans), accounting=UNPLACED))

    async def place(pool, dsn, data_root, built):
        calls.append("place")

    gap = tmp_path / "20261121_abc" / "gap_list.csv"
    gap.parent.mkdir(exist_ok=True)
    gap.write_text("x")
    monkeypatch.setattr(step, "_load_capture", load_capture)
    monkeypatch.setattr(
        step.span_ends, "build_plan", lambda root: SpanEndResult(tuple(ends), {"ODD": "why"})
    )
    monkeypatch.setattr(step.writer, "end_spans_in_transaction", end_spans)
    monkeypatch.setattr(step.writer, "build_increment_map", build)
    monkeypatch.setattr(step.loader, "latest_gap_list", lambda root: gap)
    monkeypatch.setattr(step, "_place", place)
    try:
        got = asyncio.run(step._refresh(_Pool(), "dsn", tmp_path))
    except InstallRefused as error:
        return error, calls
    return got, calls


def test_the_capture_loads_then_ends_apply_then_new_names_are_planned_and_placed(
    monkeypatch, tmp_path
):
    got, calls = run(monkeypatch, tmp_path, (GONE, MOVED), (span("IPO", "2026-12-31"),))
    assert calls == ["capture", ("end", ["DEAD", "OLD"], ["", "NEWT"]), "plan", "place"]
    assert got == step.Refreshed(1, 1, 1, 1, (("CRH", "cik_known"),))


def test_an_empty_night_writes_no_span_and_no_map(monkeypatch, tmp_path):
    got, calls = run(monkeypatch, tmp_path)
    assert calls == ["capture", "plan"]
    assert got == step.Refreshed(0, 0, 0, 1, (("CRH", "cik_known"),))


def test_each_part_has_its_own_limit_so_a_refusal_holds_the_next_night(monkeypatch, tmp_path):
    error, calls = run(monkeypatch, tmp_path, (GONE,) * (step.MAX_PER_PART + 1))
    assert "check the captures" in str(error) and calls == ["capture"]
    many = tuple(span(f"N{i}", "2026-12-31") for i in range(step.MAX_PER_PART + 1))
    for ends in ((GONE,), ()):  # the ends committed on the first night
        error, calls = run(monkeypatch, tmp_path, ends, many)
        assert "new names" in str(error) and "place" not in calls


def test_a_refused_end_places_nothing(monkeypatch, tmp_path):
    error, calls = run(monkeypatch, tmp_path, (GONE,), (), InstallRefused("bars stored"))
    assert "bars stored" in str(error) and "plan" not in calls


@pytest.mark.parametrize(
    ("raised", "message"),
    [
        (step.asyncpg.LockNotAvailableError("timeout"), "stayed locked"),
        (step.asyncpg.ExclusionViolationError("overlap"), "one ticker"),
        (step.rc.CaptureError("page 3 missing"), "page 3 missing"),
        (step.ReferenceCaptureError("sha256 differs"), "sha256 differs"),
    ],
)
def test_a_lock_or_a_bad_capture_is_a_refusal(monkeypatch, tmp_path, raised, message):
    class Closing(_Pool):
        async def close(self):
            pass

    async def pool(*args, **kwargs):
        assert kwargs["server_settings"] == {"lock_timeout": step._LOCK_TIMEOUT_MS}
        return Closing()

    async def locked(*args):
        raise raised

    monkeypatch.setattr(step, "get_settings", lambda: SimpleNamespace(database_url="x"))
    monkeypatch.setattr(step, "create_pool", pool)
    monkeypatch.setattr(step, "_refresh", locked)
    with pytest.raises(InstallRefused, match=message):
        step.refresh(tmp_path)


def test_a_partial_loaded_capture_is_left_out_not_fatal():
    def page(path, number, day, next_url=None):
        body = {"status": "OK", "results": [{"ticker": f"T{number}"}], "next_url": next_url}
        return {"manifest_path": path, "page": number, "id": f"{path}{number}",
                "served_at": datetime.fromisoformat(f"{day}T11:00+00:00"),
                "body": json.dumps(body)}  # fmt: skip

    rows = [page("a", 1, "2026-12-30"), page("b", 1, "2026-12-31", "more")]
    assert [day for day, _ in step.writer.ticker_captures(rows)] == [D("2026-12-30")]

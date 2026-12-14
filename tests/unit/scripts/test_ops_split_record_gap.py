"""The finder's scan against a fake reference (todo 781): the effective date is the previous
session, the forward span is never read, and the check fails until the split is recorded."""

from __future__ import annotations

from contextlib import nullcontext
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import pytest

from scripts.ops.bars import ops_split_record_gap as finder
from src.intelligence.bars.split_reconciliation import StringSpan, VendorSplit
from src.intelligence.bars.split_record_gap import APR_PREFIX

_APR = {
    APR_PREFIX + k: v
    for k, v in {
        "record_window_days": "45",
        "level_tol": "0.1",
        "visible_tol": "0.25",
        "max_gap_days": "7",
        "visible_max_gap_days": "60",
        "min_ratio": "1.5",
        "member_before_days": "62",
        "member_after_days": "397",
    }.items()
} | {"alpha.validation.oos_start": "2025-12-24T05:15:00Z"}


def _split(day: date) -> VendorSplit:
    return VendorSplit(f"E{day}", day, 2.0, "CALM", "CALM", None, frozenset({"splits"}), ("raw1",))


class _Conn:
    def __init__(self) -> None:
        self.asked: list[date] = []

    def cursor(self) -> Any:
        return nullcontext()

    def execute(self, sql: str, params: Any = None) -> Any:
        rows: list
        if "universe_membership" in sql:
            rows = [("CALM", date(2004, 12, 31))]
        else:
            self.asked.append(params["x"])
            rows = [(date(2004, 4, 23), 14.31), (date(2004, 4, 26), 6.96)]
        return _R(rows)


class _R(list):
    def fetchall(self) -> list:
        return list(self)


def _reference(actions: list) -> SimpleNamespace:
    return SimpleNamespace(
        active=frozenset(),
        member_spans={"CALM": (StringSpan("CALM", "CALM", date(2003, 9, 10), None),)},
        chains={},
        list_dates={},
        splits=[_split(date(2004, 4, 26)), _split(date(2026, 3, 2))],
        actions=actions,
        scope=frozenset({"CALM"}),
        served_at={"raw1": datetime(2026, 11, 10, tzinfo=UTC)},
        apr={
            finder.audit.REL_TOL_KEY: "0.002",
            "infra.backfill.split_ratio_max_numerator": "50",
            "infra.backfill.split_ratio_max_denominator": "4",
            "infra.backfill.split_ratio_rel_tol": "0.002",
        },
    )


@pytest.fixture(autouse=True)
def _apr(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(finder, "read_apr", lambda cur, **kw: dict(_APR))


def test_an_unrecorded_split_fails_the_check_and_is_proposed(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([]))
    conn = _Conn()
    found = finder.scan(conn)
    assert [g.verdict for g in finder.unresolved(found)] == ["confirmed"]
    assert found.counts["forward_span_excluded"] == 1
    assert conn.asked == [date(2004, 4, 26)]  # the 2026 split's closes are never read
    (line,) = finder.proposed_rows(found, all_member_names=False)
    assert (line["effective_date"], line["factor"], line["action_type"]) == (
        "2004-04-23",
        2.0,
        "split",
    )
    assert line["tape"] == "level_step"


def test_a_recorded_split_passes(monkeypatch: pytest.MonkeyPatch):
    row = ("a", "CALM", "split", date(2004, 4, 23), 2.0, "massive_reference", False, True)
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([row]))
    assert finder.unresolved(finder.scan(_Conn())) == []


def test_a_visible_gap_no_member_session_reads_passes_and_is_counted(
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(finder.audit, "load_reference", lambda conn: _reference([]))
    monkeypatch.setattr(finder.gap, "touches_membership", lambda *args: False)
    found = finder.scan(_Conn())
    assert finder.unresolved(found) == []
    assert found.counts["visible_no_member_session"] == 1

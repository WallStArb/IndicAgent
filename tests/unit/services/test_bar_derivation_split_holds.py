"""The split-holds stage (plan of 2027-01-02, part A): a listed split with no recorded row holds the
name's 5m. Misdated, duplicate, pre-span and unmapped rows are counted and never held."""

from __future__ import annotations

import asyncio
import contextlib
from datetime import date

import pytest

from scripts.ops.bars import ops_massive_split_gap as split_gap
from services import bar_derivation as bd


def _row(symbol: str, status: str, day: str = "2026-12-01") -> dict:
    return {"symbol": symbol, "status": status, "execution_date": day}


def test_only_an_unrecorded_split_is_held_and_the_rest_are_counted():
    rows = [
        _row("AAA", split_gap.UNRECORDED, "2026-12-03"),
        _row("AAA", split_gap.UNRECORDED, "2026-11-20"),
        _row("BBB", split_gap.MISDATED),
        _row("CCC", split_gap.DUPLICATE),
    ]
    unmapped = [{"ticker": "OLD"}, {"ticker": "NOPE"}]
    found = bd.judge_split_list(rows, unmapped, spanned={"OLD", "AAA"})
    assert found.hold == {"AAA": date(2026, 11, 20)}
    assert (found.misdated, found.duplicate, found.pre_span, found.unmapped) == (1, 1, 1, 1)


def test_the_alert_names_active_held_names_first():
    assert bd.order_held({"ZZ", "AA", "MM"}, active={"ZZ"}) == ["ZZ", "AA", "MM"]


def test_an_unusable_capture_fails_the_stage(monkeypatch):
    ages = []

    def broken(*_args, max_age_days):
        ages.append(max_age_days)
        raise bd.massive_reference.CaptureError("splits capture is 9 days old")

    monkeypatch.setattr(bd, "read_split_list", broken)
    monkeypatch.setattr(bd.psycopg, "connect", lambda *a, **k: contextlib.nullcontext())
    stage = bd.BarDerivation(
        "dsn", stage="split-holds", symbols=None, changed_only=False, apply=False
    )

    class _Acquire:
        async def __aenter__(self):
            return object()

        async def __aexit__(self, *exc):
            return False

    class _Pool:
        def acquire(self):
            return _Acquire()

    with pytest.raises(bd.massive_reference.CaptureError):
        asyncio.run(stage._execute_split_holds(_Pool()))
    assert ages == [0]  # only today's capture counts


def test_the_stage_takes_no_symbol_list():
    with pytest.raises(ValueError, match="split-holds"):
        bd.BarDerivation("dsn", stage="split-holds", symbols=["A"], changed_only=False, apply=False)


def test_the_stage_reports_under_its_own_job_name():
    """SplitHoldMissed watches job_completed_total{job_name="split-hold"}; grid and daily share
    the other name, which would hide a stage that never ran."""
    kwargs = {"symbols": None, "changed_only": False, "apply": False}
    assert bd.BarDerivation("dsn", stage="split-holds", **kwargs).job_name == "split-hold"
    assert bd.BarDerivation("dsn", stage="grid", **kwargs).job_name == "bar-derivation"

"""Plan 185-51 (todo 515): a held name, defined once in bar_hold (migration 461).

A name is held for a timeframe while bar_hold_current has a row for it. services/bar_hold.py is
the one writer (record_hold, release_hold, under bar_derivation_writer) and the one read the
fetcher's overlap judge, the daily stage and D7 share. Against a fake connection.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from services import bar_hold as bh

_AT = datetime(2026, 10, 8, 15, 13, tzinfo=UTC)


def _hold_row(symbol="CTVA", factor=39 / 7, **over):
    row = {
        "hold_id": "aaaaaaaa-0000-0000-0000-000000000001",
        "symbol": symbol,
        "timeframe": "1d",
        "reason": "unclassified_rescale",
        "factor": factor,
        "first_affected_date": date(2019, 5, 24),
        "last_affected_date": date(2026, 9, 30),
        "action_id": None,
        "detail": {"vendor_ratios": {"SMART": {"median_ratio": 5.5711}}},
        "recorded_by": "ops_split_detect",
        "recorded_at": _AT,
    }
    row.update(over)
    return row


class FakeConn:
    def __init__(self, existing=(), ratios=(), span_ended=False, selectable=0):
        self.span_ended = date(2026, 12, 1) if span_ended else None
        self.selectable = selectable
        self.existing = list(existing)
        self.ratios = list(ratios)
        self.executed: list[tuple[str, tuple]] = []
        self.fetched: list[tuple[str, tuple]] = []

    def transaction(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def execute(self, sql, *args):
        self.executed.append((" ".join(sql.split()), args))
        return "INSERT 0 1"

    async def fetch(self, sql, *args):
        flat = " ".join(sql.split())
        self.fetched.append((flat, args))
        if "_VENDOR_RATIOS" in flat or "market_data_ohlcv_tradeable" in flat:
            return self.ratios
        assert "bar_hold_current" in flat, flat
        if "symbol = $1" in flat:
            return [r for r in self.existing if (r["symbol"], r["reason"]) == (args[0], args[2])]
        return [r for r in self.existing if r["timeframe"] == args[0]]

    async def fetchval(self, sql, *args):
        assert "span_close" in sql and args[1] == _AT, sql
        assert not any("SET LOCAL ROLE" in s for s, _ in self.executed), "writer role cannot read"
        return self.span_ended

    async def fetchrow(self, sql, *args):
        flat = " ".join(sql.split())
        self.fetched.append((flat, args))
        if "FROM ohlcv_raw" in flat:
            assert args[1:] == ("1d", self.span_ended), args
            return {"bars": self.selectable, "first": args[2], "last": args[2], "vendors": "alpaca"}
        return next((r for r in self.existing if r["hold_id"] == args[0]), None)


def _record(conn, **over):
    kw = {
        "symbol": "CTVA",
        "timeframe": "1d",
        "reason": bh.REASON_UNCLASSIFIED_RESCALE,
        "factor": 5.5714,
        "first_affected_date": date(2026, 9, 3),
        "last_affected_date": date(2026, 9, 30),
        "detail": {"vendor_ratios": {"SMART": {"median_ratio": 5.5714, "n_dates": 20}}},
        "recorded_by": "ibkr-history-fetcher",
        "rel_tol": 0.002,
    }
    kw.update(over)
    return asyncio.run(bh.record_hold(conn, **kw))


def test_a_new_hold_is_inserted_under_the_writer_role():
    conn = FakeConn()
    hold_id = _record(conn)
    assert hold_id
    role, insert = conn.executed
    assert role[0] == "SET LOCAL ROLE bar_derivation_writer"
    sql, args = insert
    assert sql.startswith("INSERT INTO bar_hold")
    assert args[0] == hold_id and args[1:4] == ("CTVA", "1d", "unclassified_rescale")
    assert args[4] == 5.5714 and args[5:7] == (date(2026, 9, 3), date(2026, 9, 30))
    assert json.loads(args[8])["vendor_ratios"]["SMART"]["n_dates"] == 20
    assert "$9::text::jsonb" in sql  # one JSON encoding whatever codecs the connection has


def test_the_same_rescale_is_never_held_twice():
    """Idempotent per symbol and factor: the overlap judge may see the same rescale again."""
    conn = FakeConn(existing=[_hold_row(factor=5.5711)])
    assert _record(conn, factor=5.5714) is None
    assert not [s for s, _ in conn.executed if s.startswith("INSERT")]


def test_a_different_factor_on_a_held_name_is_a_second_hold():
    conn = FakeConn(existing=[_hold_row(factor=5.5711)])
    assert _record(conn, factor=2.37)
    assert [s for s, _ in conn.executed if s.startswith("INSERT")]


def test_a_hold_needs_a_known_reason_and_a_positive_factor():
    with pytest.raises(ValueError, match="reason"):
        _record(FakeConn(), reason="release")
    with pytest.raises(ValueError, match="factor"):
        _record(FakeConn(), factor=0.0)


def test_a_slot_coverage_gap_hold_carries_evidence_and_no_factor():
    """Migration 552, todo 565 part a: the failing share, threshold and verdict time are the
    detail; no factor, no affected span."""
    conn = FakeConn()
    hold_id = asyncio.run(
        bh.record_hold(
            conn,
            symbol="MSM",
            timeframe="5m",
            reason=bh.REASON_SLOT_COVERAGE_GAP,
            detail={
                "metric_value": 0.975,
                "threshold_value": 0.995,
                "evaluated_at": "2026-11-01T07:08:08+00:00",
            },
            recorded_by="ops_hold_slot_coverage_gaps",
        )
    )
    assert hold_id
    sql, args = conn.executed[1]
    assert args[1:5] == ("MSM", "5m", "slot_coverage_gap", None)
    assert args[5:7] == (None, None)
    assert json.loads(args[8])["metric_value"] == 0.975


def test_a_slot_coverage_gap_hold_is_never_recorded_twice():
    conn = FakeConn(
        existing=[_hold_row(symbol="MSM", reason=bh.REASON_SLOT_COVERAGE_GAP, factor=None)]
    )
    assert (
        asyncio.run(
            bh.record_hold(
                conn,
                symbol="MSM",
                timeframe="5m",
                reason=bh.REASON_SLOT_COVERAGE_GAP,
                detail={"metric_value": 0.975},
                recorded_by="ops_hold_slot_coverage_gaps",
            )
        )
        is None
    )
    assert not [s for s, _ in conn.executed if s.startswith("INSERT")]


def test_an_unclassified_rescale_still_needs_its_factor_and_span():
    conn = FakeConn()
    with pytest.raises(ValueError, match="factor and a"):
        asyncio.run(
            bh.record_hold(
                conn,
                symbol="CTVA",
                timeframe="1d",
                reason=bh.REASON_UNCLASSIFIED_RESCALE,
                detail={},
                recorded_by="ops_split_detect",
            )
        )
    assert not [s for s, _ in conn.executed if s.startswith("INSERT")]


def test_held_reads_the_current_view_per_timeframe_and_states_the_cause():
    conn = FakeConn(existing=[_hold_row(), _hold_row(symbol="XYZ", factor=2.37)])
    held = asyncio.run(bh.held(conn, "1d"))
    assert sorted(held) == ["CTVA", "XYZ"]
    sql, args = conn.fetched[0]
    assert "FROM bar_hold_current" in sql and "timeframe = $1" in sql and args == ("1d",)
    (hold,) = held["CTVA"]
    assert hold.cause() == (
        "unclassified_rescale factor 5.5714 over 2019-05-24..2026-09-30, held since 2026-10-08"
    )


def test_release_inserts_a_release_row_for_an_open_hold():
    conn = FakeConn(existing=[_hold_row()])
    release_id = asyncio.run(
        bh.release_hold(
            conn,
            hold_id="aaaaaaaa-0000-0000-0000-000000000001",
            why="spin_off treatment landed",
            recorded_by="ops_split_detect",
        )
    )
    role, (sql, args) = conn.executed[-2:]
    assert role[0] == "SET LOCAL ROLE bar_derivation_writer" and sql.startswith("INSERT")
    assert args[0] == release_id and args[1:4] == ("CTVA", "1d", "release")
    assert args[-1] == "aaaaaaaa-0000-0000-0000-000000000001"  # releases
    assert json.loads(args[8]) == {"why": "spin_off treatment landed"}


def test_release_of_an_unknown_or_released_hold_raises():
    with pytest.raises(LookupError, match="no open hold"):
        asyncio.run(bh.release_hold(FakeConn(), hold_id="x", why="w", recorded_by="r"))


def _release_doubt(
    monkeypatch,
    *,
    cleared=(),
    span_ended=False,
    doubts=(),
    symbol="CTVA",
    listed="S",
    selectable=0,
):
    from scripts.ops.bars import ops_massive_identity_check as ic

    rows = {name: ic.Cleared(("S", "", ""), None) for name in cleared}
    listing = {symbol: {"share_class_figi": listed}} if listed else {}
    today = ([(symbol, symbol)], {}, listing, rows, dict.fromkeys(doubts))
    monkeypatch.setattr(ic, "read_cleared", lambda path: rows)
    monkeypatch.setattr(ic, "current_doubts", lambda root: today)
    row = _hold_row(symbol=symbol, reason=bh.REASON_IDENTITY_DOUBT, factor=None)
    conn = FakeConn(existing=[row], span_ended=span_ended, selectable=selectable)
    release = bh.release_hold(conn, hold_id=row["hold_id"], why="looked at it", recorded_by="r")
    asyncio.run(release)
    return json.loads([a for s, a in conn.executed if s.startswith("INSERT")][0][8])


def test_an_identity_hold_is_not_released_on_text_alone(monkeypatch):
    with pytest.raises(ValueError, match="no ruling"):
        _release_doubt(monkeypatch, cleared=["OTHER"])


def test_a_cleared_row_that_does_not_clear_todays_doubt_releases_nothing(monkeypatch):
    with pytest.raises(ValueError, match="no ruling"):
        _release_doubt(monkeypatch, cleared=["CTVA"], doubts=["CTVA"])


@pytest.mark.parametrize("listed", ["", "OTHER"], ids=["not_listed", "other_identifiers"])
def test_a_cleared_row_for_another_listing_releases_nothing(monkeypatch, listed):
    with pytest.raises(ValueError, match="no ruling"):
        _release_doubt(monkeypatch, cleared=["CTVA"], listed=listed)


@pytest.mark.parametrize(
    ("kw", "ruling"),
    [({"cleared": ["CTVA"]}, "identity_cleared"), ({"span_ended": True}, "span_ended")],
)
def test_an_identity_hold_is_released_on_a_ruling(monkeypatch, kw, ruling):
    assert _release_doubt(monkeypatch, **kw)["ruling"] == ruling


def test_an_ended_span_rules_nothing_while_the_raw_after_it_is_selectable(monkeypatch):
    with pytest.raises(ValueError, match=r"3 1d raw bars \(alpaca\) .* still selectable"):
        _release_doubt(monkeypatch, span_ended=True, selectable=3)


def test_vendor_ratios_compare_each_routes_latest_answer_with_the_canonical_bar():
    conn = FakeConn(
        ratios=[
            {
                "route": "SMART",
                "n_dates": 1848,
                "median_ratio": 5.5711,
                "first_date": date(2019, 5, 24),
                "last_date": date(2026, 9, 30),
            },
        ]
    )
    ratios = asyncio.run(
        bh.vendor_rescale_ratios(conn, "CTVA", None, date(2026, 9, 30), rel_tol=0.002)
    )
    assert ratios["SMART"]["median_ratio"] == 5.5711 and set(ratios) == {"SMART"}
    assert ratios["SMART"]["first_date"] == "2019-05-24"
    sql, args = conn.fetched[0]
    assert "market_data_ohlcv_tradeable" in sql and "q.caller NOT LIKE 'test-%'" in sql
    # Plan 191-10: the vendors' values come from ohlcv_raw, never the observation store.
    assert "FROM ohlcv_raw r" in sql and "ohlcv_observation" not in sql
    assert "tradier" not in sql.lower()
    assert args == ("CTVA", None, date(2026, 9, 30), 0.002)


def test_each_doubted_name_is_held_once_and_a_cleared_one_is_named_never_released():
    held = [
        _hold_row("OLD", None, reason="identity_doubt"),
        _hold_row("CLEARED", None, reason="identity_doubt"),
        _hold_row("CTVA"),  # another reason: neither doubted nor cleared
    ]
    conn = FakeConn(existing=held)
    new, cleared = asyncio.run(
        bh.hold_identity_doubts(conn, {"OLD": "why", "NEW": "listing differs"}, "loader")
    )
    assert (new, cleared) == (["NEW"], ["CLEARED"])
    inserts = [args for sql, args in conn.executed if sql.startswith("INSERT INTO bar_hold")]
    assert [(a[1], a[2], a[3], json.loads(a[8]), a[10]) for a in inserts] == [
        ("NEW", "1d", "identity_doubt", {"doubt": "listing differs"}, None),
        ("NEW", "5m", "identity_doubt", {"doubt": "listing differs"}, None),
    ]


def test_the_newest_reason_constraint_admits_every_reason_the_writer_takes():
    migrations = sorted(
        (Path(bh.__file__).parents[1] / "production" / "migrations").glob("*.sql"),
        key=lambda p: int(p.name.split("_")[0]),
    )
    newest = [
        m.group(1)
        for p in migrations
        for m in re.finditer(r"CHECK \(reason IN \(([^)]*)\)\)", p.read_text())
        if "bar_hold" in p.read_text()
    ][-1]
    assert set(re.findall(r"'(\w+)'", newest)) == bh._HOLD_REASONS | {"release"}
    assert "split_doubt" in bh._HOLD_REASONS

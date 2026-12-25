"""The todo 851 backward extension refuses whatever it cannot show is the same listing."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from scripts.ops.bars.ops_pit_backfill_plan import snapshot_pages
from src.intelligence.bars.ticker_entity_map_backfill import (
    ABSENT,
    FIRST_SNAPSHOT,
    FIRST_TRADE,
    GAP,
    HELD,
    KEYED,
    NAME_DIFFERS,
    OLDER_HOLDER,
    SPLIT_STEP,
    STEP,
    TYPE_DIFFERS,
    TYPE_MISSING,
    DroppedRun,
    extend,
    run_spans,
    trading_floor,
)
from src.intelligence.bars.ticker_entity_map_pit import PitPlanError, pit_record

MONTHS = [date(2010, 1, 29), date(2010, 2, 26), date(2010, 3, 31)]
START = MONTHS[-1]
CIK = "0000000001"


def _record(name: str, kind: str | None = "ETF", cik: str | None = None):
    return pit_record({"ticker": "X", "name": name, "type": kind, "cik": cik}, "")


def _extend(older, anchor="Physical Silver Shares ETF", floor=date(2009, 6, 1), held=()):
    records = {START: [_record(anchor, cik=CIK)], **{m: [r] for m, r in older.items() if r}}
    return extend(
        "X",
        "X",
        START,
        month_ends=MONTHS,
        records=records,
        floor=floor,
        floor_reason=FIRST_TRADE,
        held=held,
    )


SAME = _record("Silver Shares Trust")


def test_unkeyed_months_with_the_same_name_and_type_extend_to_the_first_trade() -> None:
    got = _extend({MONTHS[0]: SAME, MONTHS[1]: SAME})
    assert (got.new_start, got.months, got.stop) == (date(2009, 6, 1), 2, FIRST_SNAPSHOT)


@pytest.mark.parametrize(
    ("ticker", "anchor", "old"),
    [
        ("BBH", "MARKET VECTORS ETF TR BIOTECH ETF", "BIOTECH HLDRS TR HLD CO DP REC"),
        ("PPH", "MARKET VECTORS ETF TR PHARMACEUTICAL ETF", "PHARMACTL HLDR TST DP REC12/40"),
        ("RTH", "MARKET VECTORS ETF TR RETAIL ETF", "RETAIL HOLDRS TRUST (HOLDRS) 12/31/41"),
    ],
)
def test_a_holders_trust_under_the_same_ticker_is_refused(ticker, anchor, old) -> None:
    # the old record's type differs too: the name is what gets it onto the reviewed list
    got = _extend({MONTHS[1]: _record(old, kind="SP")}, anchor=anchor)
    assert (got.months, got.stop, got.other_name) == (0, NAME_DIFFERS, old), ticker


@pytest.mark.parametrize(
    ("older", "stop"),
    [
        (None, ABSENT),
        (_record("Silver Shares Trust", cik="0000000002"), KEYED),
        (_record("Silver Shares Trust", kind=None), TYPE_MISSING),
        (_record("Silver Shares Trust", kind="CS"), TYPE_DIFFERS),
    ],
)
def test_a_month_without_evidence_stops_the_walk(older, stop) -> None:
    got = _extend({MONTHS[1]: older, MONTHS[0]: SAME})
    assert (got.new_start, got.stop) == (START, stop)


def test_the_walk_keeps_the_months_before_a_break_or_another_span() -> None:
    both = {MONTHS[0]: SAME, MONTHS[1]: SAME}
    broken = _extend(both, floor=date(2010, 2, 1))
    assert (broken.new_start, broken.months, broken.stop) == (MONTHS[1], 1, FIRST_TRADE)
    held = _extend(both, held=[(date(2009, 1, 1), MONTHS[1])])
    assert (held.new_start, held.months, held.stop) == (MONTHS[1], 1, HELD)


@pytest.mark.parametrize(
    ("anchor", "old"),
    [
        ("Xiaobai Maimai Inc. ADR", "Hexindai Inc. ADR"),
        ("Color Star Technology", "Huitao Technology"),
    ],
)
def test_a_match_on_generic_words_alone_is_a_mismatch(anchor, old) -> None:
    got = _extend({MONTHS[1]: _record(old)}, anchor=anchor)
    assert (got.months, got.stop) == (0, NAME_DIFFERS)


def test_months_that_name_the_older_keyed_holder_as_well_go_to_review() -> None:
    older = _record("Silver Shares Trust", cik="0000000002")
    got = _extend({MONTHS[1]: SAME, MONTHS[0]: older})
    assert (got.new_start, got.months, got.stop) == (START, 0, OLDER_HOLDER)


SESSIONS = [date(2010, 3, 1) + timedelta(days=i) for i in range(20)]


def _floor(closes, **kwargs):
    return trading_floor(
        {SESSIONS[i]: c for i, c in closes.items()},
        SESSIONS,
        SESSIONS[10],
        gap_sessions=5,
        price_jump=1.5,
        **kwargs,
    )


def test_the_floor_stops_at_a_gap_or_a_price_step() -> None:
    assert _floor({i: 10.0 for i in range(2, 12)}) == (SESSIONS[2], FIRST_TRADE)
    assert _floor({12: 10.0}) == (None, FIRST_TRADE)
    assert _floor({0: 10.0, 1: 10.0, 7: 10.0, 8: 10.0, 9: 10.0, 10: 10.0}) == (SESSIONS[7], GAP)
    stepped = {7: 40.0, 8: 10.0, 9: 10.0, 10: 10.0}
    assert _floor(stepped) == (SESSIONS[8], STEP)
    assert _floor(stepped, split_days={SESSIONS[8]}) == (SESSIONS[8], SPLIT_STEP)
    # a break at the span's own first day leaves nothing to add
    assert _floor({9: 40.0, 10: 10.0}) == (None, STEP)


def test_every_capture_is_read_and_a_missing_month_refuses(tmp_path) -> None:
    for capture, month in (("20261113", "2010-01-29"), ("20261202", "2010-02-26")):
        (tmp_path / capture).mkdir()
        (tmp_path / capture / f"{month}%40active__p0001.json.gz").touch()
    assert list(snapshot_pages(tmp_path)) == MONTHS[:2]
    (tmp_path / "20261202" / "2010-05-28%40active__p0001.json.gz").touch()
    with pytest.raises(PitPlanError):
        snapshot_pages(tmp_path)


def _days(first: date, last: date) -> list[date]:
    all_days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return [d for d in all_days if d.weekday() < 5]


_MONTHS = [date(2003, 9, 30), date(2003, 10, 31), date(2003, 11, 28), date(2003, 12, 31)]


def _run_spans(runs, traded, spans):
    return run_spans(
        runs,
        month_ends=_MONTHS,
        traded=traded,
        sessions=_days(date(2003, 9, 10), date(2003, 12, 31)),
        spans=spans,
    )


def test_run_spans_place_a_rename_before_the_first_live_span():
    traded = {
        "OLD": _days(date(2003, 9, 10), date(2003, 10, 14)),
        "NEW": _days(date(2003, 10, 15), date(2003, 12, 31)),
    }
    runs = [
        DroppedRun("NEW", "OLD", date(2003, 9, 30), date(2003, 9, 30)),
        DroppedRun("NEW", "NEW", date(2003, 10, 31), date(2003, 12, 31)),
    ]
    old, new = _run_spans(runs, traded, {"NEW": [("NEW", date(2003, 12, 1), None)]})
    assert (old.ticker, old.start, old.end) == ("OLD", date(2003, 9, 10), date(2003, 10, 15))
    assert (new.ticker, new.start, new.end) == ("NEW", date(2003, 10, 15), date(2003, 12, 1))


def test_run_spans_never_take_days_another_instrument_holds():
    traded = {"TTT": _days(date(2003, 9, 10), date(2003, 12, 31))}
    runs = [DroppedRun("T", "TTT", date(2003, 9, 30), date(2003, 12, 31))]
    spans = {"T~1": [("TTT", date(2003, 9, 10), date(2003, 11, 3))]}
    (span,) = _run_spans(runs, traded, spans)
    assert (span.start, span.end) == (
        date(2003, 11, 3),
        None,
    )  # spanless, trades to the last session: open


def test_run_spans_end_a_delisted_name_after_its_last_trade():
    traded = {"GONE": _days(date(2003, 9, 10), date(2003, 11, 7))}
    runs = [DroppedRun("GONE", "GONE", date(2003, 9, 30), date(2003, 10, 31))]
    (span,) = _run_spans(runs, traded, {})
    assert (span.start, span.end, span.longest_gap) == (date(2003, 9, 10), date(2003, 11, 8), 0)

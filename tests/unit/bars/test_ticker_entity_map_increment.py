"""Daily identity map increment (todo 857): new securities only, everything else reported."""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from src.intelligence.bars import ticker_entity_map_increment as inc
from src.intelligence.bars.ticker_entity_map_pit import (
    CIK_TICKER,
    COMPOSITE_FIGI,
    SHARE_CLASS_FIGI,
    LiveState,
    pit_record,
)

FIGI_A, FIGI_B = "BBG000000001", "BBG000000002"
SHARE_A = "BBG001000001"
# weekdays from 2026-11-02 to 2026-12-04
SESSIONS = [d for d in (date(2026, 11, 2) + timedelta(n) for n in range(33)) if d.weekday() < 5]


def _rec(ticker, figi=FIGI_A, share=None, cik=None, ref="r1"):
    return pit_record(
        {
            "ticker": ticker,
            "composite_figi": figi,
            "share_class_figi": share,
            "cik": cik,
            "type": "CS",
            "name": f"{ticker} Corp",
            "primary_exchange": "XNYS",
        },
        ref,
    )


def _days(**closes):
    """{session: {ticker: close}}; closes[ticker] = (first day, price) trading to the last."""
    return {d: {t: price for t, (first, price) in closes.items() if d >= first} for d in SESSIONS}


def _live(symbols=(), identifiers=None, spans=()):
    return LiveState(frozenset(symbols), identifiers or {}, list(spans))


def _plan(days, captures, live=None):
    return inc.plan_increment(
        days, captures, live or _live(), gap_sessions=5, price_jump=1.5, split_days={}
    )


LAST = SESSIONS[-1]


def test_a_new_listing_starts_at_its_first_traded_day_not_at_the_capture():
    got = _plan(
        _days(NEW=(date(2026, 11, 18), 20.0)),
        [(date(2026, 12, 2), {"NEW": _rec("NEW", share=SHARE_A)})],
    )
    (span,) = got.plan.spans
    assert (span.symbol, span.ticker, span.start, span.end) == (
        "NEW",
        "NEW",
        date(2026, 11, 18),
        None,
    )
    assert {(i.scheme, i.value) for i in got.plan.identifiers} == {
        (COMPOSITE_FIGI, FIGI_A),
        (SHARE_CLASS_FIGI, SHARE_A),
    }
    assert [s.symbol for s in got.plan.securities] == ["NEW"]


def test_no_span_starts_before_the_day_after_the_closed_list():
    got = _plan(_days(OLD=(SESSIONS[0], 20.0)), [(LAST, {"OLD": _rec("OLD")})])
    assert got.plan.spans[0].start == date(2026, 11, 10)


def test_a_reused_ticker_gets_a_suffixed_symbol_after_the_old_span():
    got = _plan(
        _days(ANSS=(SESSIONS[0], 20.0)),
        [(LAST, {"ANSS": _rec("ANSS")})],
        _live(symbols={"ANSS"}, spans=[("ANSS", date(2003, 9, 10), date(2026, 11, 17))]),
    )
    (span,) = got.plan.spans
    assert span.symbol == f"ANSS~{FIGI_A[-8:]}"
    assert span.start == date(2026, 11, 17)


@pytest.mark.parametrize("break_kind", ["gap", "jump"])
def test_a_break_in_trading_bounds_the_start(break_kind):
    days = _days(NEW=(date(2026, 11, 12), 20.0))
    for d in SESSIONS:
        if date(2026, 11, 16) <= d < date(2026, 11, 24):
            if break_kind == "gap":
                days[d].pop("NEW", None)
        elif break_kind == "jump" and d >= date(2026, 11, 24):
            days[d]["NEW"] = 90.0
    old = _live(symbols={"NEW"}, spans=[("NEW", date(2003, 9, 10), date(2026, 11, 2))])
    got = _plan(days, [(LAST, {"NEW": _rec("NEW")})], old)
    assert got.plan.spans[0].start == date(2026, 11, 24)
    assert got.before_break == ("NEW",)  # the earlier days are listed, not silently dropped


def test_a_first_listing_keeps_its_start_through_a_jump():
    # no earlier holder of the ticker: a new listing that halves on day two is the same security
    days = _days(NEW=(date(2026, 11, 18), 20.0))
    days[date(2026, 11, 18)]["NEW"] = 90.0
    got = _plan(days, [(LAST, {"NEW": _rec("NEW")})])
    assert got.plan.spans[0].start == date(2026, 11, 18)


def test_a_capture_with_another_holder_bounds_the_start():
    got = _plan(
        _days(NEW=(date(2026, 11, 12), 20.0)),
        [
            (date(2026, 11, 20), {"NEW": _rec("NEW", figi=FIGI_B)}),
            (LAST, {"NEW": _rec("NEW")}),
        ],
    )
    assert got.plan.spans[0].start == date(2026, 11, 23)


def test_an_identifier_already_live_is_reported_not_placed():
    got = _plan(
        _days(AATD=(date(2026, 11, 18), 20.0)),
        [(LAST, {"AATD": _rec("AATD")})],
        _live(symbols={"BOLD"}, identifiers={(COMPOSITE_FIGI, FIGI_A): "BOLD"}),
    )
    assert not got.plan.spans
    assert got.existing == (("AATD", "BOLD"),)


def test_a_record_with_no_identifier_is_unkeyed():
    got = _plan(
        _days(PFD=(date(2026, 11, 18), 25.0), GONE=(date(2026, 11, 18), 5.0)),
        [(LAST, {"PFD": _rec("PFD", figi=None)})],
    )
    assert not got.plan.spans
    assert got.unkeyed == ("GONE", "PFD")


def test_a_cik_alone_keys_the_security_with_its_ticker():
    got = _plan(
        _days(NEW=(date(2026, 11, 18), 20.0)),
        [(LAST, {"NEW": _rec("NEW", figi=None, cik="0000000123")})],
    )
    assert [(i.scheme, i.value) for i in got.plan.identifiers] == [(CIK_TICKER, "0000000123:NEW")]


def test_a_ticker_its_span_covers_needs_nothing():
    got = _plan(
        _days(AAPL=(SESSIONS[0], 200.0)),
        [(LAST, {"AAPL": _rec("AAPL")})],
        _live(symbols={"AAPL"}, spans=[("AAPL", date(2003, 9, 10), None)]),
    )
    assert not got.plan.spans and not got.existing and not got.unkeyed


def test_a_name_delisted_since_its_capture_gets_a_closed_span():
    days = _days(NEW=(date(2026, 11, 18), 20.0))
    for d in SESSIONS:
        if d > date(2026, 11, 27):
            days[d].pop("NEW")
    got = _plan(days, [(date(2026, 11, 25), {"NEW": _rec("NEW")}), (LAST, {})])
    (span,) = got.plan.spans
    assert (span.start, span.end) == (date(2026, 11, 18), date(2026, 11, 28))


def test_one_identifier_under_two_new_tickers_places_neither():
    got = _plan(
        _days(AAA=(date(2026, 11, 18), 20.0), BBB=(date(2026, 11, 18), 20.0)),
        [(LAST, {"AAA": _rec("AAA"), "BBB": _rec("BBB")})],
    )
    assert not got.plan.spans
    assert got.claimed_twice == ("AAA", "BBB")


def test_a_cik_keyed_ticker_that_is_already_our_symbol_is_held():
    # its key holds the ticker, so a suffixed twin would be a second company in raw
    live = LiveState(frozenset({"FTAI"}), {}, [])
    got = _plan(
        _days(FTAI=(date(2026, 11, 18), 20.0)),
        [(LAST, {"FTAI": _rec("FTAI", figi=None, cik="0000000123")})],
        live,
    )
    assert not got.plan.spans
    assert got.cik_held == (("FTAI", "1c-own-symbol"),)


def test_an_earlier_capture_without_an_identifier_is_not_another_holder():
    got = _plan(
        _days(NEW=(date(2026, 11, 12), 20.0)),
        [(date(2026, 11, 20), {"NEW": _rec("NEW", figi=None)}), (LAST, {"NEW": _rec("NEW")})],
    )
    assert got.plan.spans[0].start == date(2026, 11, 12)


def test_a_replan_after_a_rolled_back_install_places_the_same_names():
    # the rollback keeps the instruments, so their symbol and CIK are known; they are our own
    live = LiveState(
        frozenset({"NEW"}),
        {},
        [],
        {("cik_ticker", "0000000123:NEW"): "NEW"},
        ciks={"NEW 0000000123": "0000000123"},
    )
    got = _plan(
        _days(NEW=(date(2026, 11, 12), 20.0)),
        [(LAST, {"NEW": _rec("NEW", figi=None, cik="0000000123")})],
        live,
    )
    assert [s.symbol for s in got.plan.spans] == ["NEW"]


@pytest.mark.parametrize(("old_last", "placed"), [(date(2026, 11, 13), 0), (date(2026, 11, 20), 1)])
def test_a_new_ticker_taking_over_from_its_issuers_stopped_one_is_not_placed(old_last, placed):
    # OLD stops and NEW starts under one CIK: a rename, even with a new FIGI. OLD still trading
    # beside NEW is a second security of the issuer.
    live = LiveState(frozenset({"OLD"}), {}, [], ciks={"OLD 0000000123": "0000000123"})
    days = _days(NEW=(date(2026, 11, 16), 20.0))
    for day, rows in days.items():
        if day <= old_last:
            rows["OLD"] = 20.0
    got = _plan(days, [(LAST, {"NEW": _rec("NEW", cik="0000000123")})], live)
    assert len(got.plan.spans) == placed
    assert got.continuations == (() if placed else (("NEW", "OLD"),))


def test_a_quiet_ticker_still_listed_is_not_taken_over():
    # one ETF trust's CIK holds many products; one that did not trade lately is still a product
    live = LiveState(frozenset({"OLD"}), {}, [], ciks={"OLD 0000000123": "0000000123"})
    days = _days(NEW=(date(2026, 11, 16), 20.0))
    days[date(2026, 11, 10)] = {"OLD": 20.0}
    listed = {"NEW": _rec("NEW", cik="0000000123"), "OLD": _rec("OLD", figi=None)}
    got = _plan(days, [(LAST, listed)], live)
    assert [s.ticker for s in got.plan.spans] == ["NEW"]


def test_a_fund_under_its_issuers_cik_is_a_new_product_not_a_rename():
    live = LiveState(frozenset({"OLD"}), {}, [], ciks={"OLD 0000000123": "0000000123"})
    days = _days(NEW=(date(2026, 11, 16), 20.0))
    days[date(2026, 11, 10)] = {"OLD": 20.0}
    fund = inc.PitRecord("NEW", "0000000123", FIGI_A, None, "ETF", "New ETF", "ARCX", None, "r1")
    got = _plan(days, [(LAST, {"NEW": fund})], live)
    assert [s.ticker for s in got.plan.spans] == ["NEW"]


def test_an_admitted_ticker_of_a_held_issuer_records_the_rule():
    live = LiveState(frozenset({"CRMN"}), {}, [], ciks={"CRMN": "0000000123"})
    got = _plan(
        _days(CRMNW=(date(2026, 11, 18), 20.0)),
        [(LAST, {"CRMNW": _rec("CRMNW", figi=None, cik="0000000123")})],
        live,
    )
    (span,) = got.plan.spans
    assert '"admitted_by":"1a"' in span.evidence and not got.cik_held

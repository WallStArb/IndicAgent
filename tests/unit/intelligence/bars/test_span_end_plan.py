"""Which open ticker spans have ended, from the listings and day files (todo 857)."""

from datetime import date, timedelta

import pytest

from src.intelligence.bars.span_end_plan import OpenSpanRecord, SpanEndRecord, plan_span_ends

FLOOR = date(2026, 11, 9)
SESSIONS = [FLOOR + timedelta(days=i) for i in range(40)]
LAST = SESSIONS[10]
IDS = {"composite_figi": {"BBG1"}, "cik_ticker": {"0000000007:ZZZ"}}
GONE = {"ticker": "ZZZ", "composite_figi": "BBG1", "cik": "0000000007"}


def _delisted(day, **changes):
    return {**GONE, "delisted_utc": f"{day}T00:00:00Z", **changes}


def _plan(
    delisted=None,
    listing=None,
    last=LAST,
    ids=IDS,
    raw_after=(),
    listed=None,
    first=None,
    ratio=1.0,
    ruled=None,
    others=(),
):
    delisted = [_delisted(LAST + timedelta(days=1))] if delisted is None else delisted
    return plan_span_ends(
        [OpenSpanRecord("ZZZ~1", "ZZZ", date(2020, 1, 2)), *others],
        {"ZZZ~1": ids},
        listing or {},
        {"ZZZ": delisted},
        {"ZZZ": listed} if listed else {},
        first or {},
        {"ZZZ": last} if last else {},
        SESSIONS,
        floor=FLOOR,
        wait_sessions=5,
        max_lag_days=10,
        raw_after=lambda symbol, day: symbol in raw_after,
        price_ratio=lambda old, new: ratio,
        max_price_jump=1.5,
        ruled=ruled or {},
    )


def test_a_delisted_name_ends_on_its_delisting_day():
    plan = _plan()
    assert plan.ends == (SpanEndRecord("ZZZ~1", "ZZZ", LAST + timedelta(days=1), "delisted"),)
    assert plan.review == {}


def test_the_last_traded_day_stays_inside_the_span():
    (end,) = _plan([_delisted(LAST)]).ends
    assert end.valid_to == LAST + timedelta(days=1)


def test_a_listed_name_is_left_alone():
    plan = _plan(listing={"ZZZ": GONE})
    assert plan.ends == () and plan.review == {}


@pytest.mark.parametrize(
    ("changes", "word"),
    [
        ({"delisted": []}, "no delisted record"),
        ({"last": None}, "no trade"),
        ({"last": SESSIONS[-3]}, "waits"),
        ({"delisted": [_delisted(LAST + timedelta(days=11))]}, "no delisted record"),
        ({"delisted": [_delisted(LAST - timedelta(days=1))]}, "no delisted record"),
        ({"delisted": [_delisted(LAST, composite_figi="BBG2")]}, "another security"),
        ({"delisted": [_delisted(LAST, composite_figi=None, cik=None)]}, "no identifier"),
        ({"raw_after": ("ZZZ~1",)}, "raw bars"),
        ({"last": FLOOR - timedelta(days=5), "delisted": [_delisted(FLOOR)]}, "closed list"),
    ],
)
def test_anything_less_than_agreement_goes_to_review(changes, word):
    plan = _plan(**changes)
    assert plan.ends == () and word in plan.review["ZZZ~1"]


def test_the_last_active_listing_names_a_security_the_delisted_record_does_not():
    bare = [_delisted(LAST, composite_figi=None, cik=None)]
    assert _plan(bare, listed=GONE).ends
    assert (
        "another security" in _plan(bare, listed={**GONE, "composite_figi": "BBG2"}).review["ZZZ~1"]
    )


@pytest.mark.parametrize(
    ("changes", "first", "reason"),
    [
        ({}, 1, "successor:NEW"),
        ({}, 9, "delisted"),
        ({}, 0, "delisted"),
        ({"type": "WARRANT"}, 1, "delisted"),
        ({"cik": "0000000008"}, 1, "delisted"),
    ],
)
def test_a_new_ticker_of_the_issuer_that_starts_as_this_one_ends_is_named(changes, first, reason):
    new = {"ticker": "NEW", "composite_figi": "BBG5", "cik": "7", "type": "CS", **changes}
    (end,) = _plan(
        [_delisted(LAST + timedelta(days=1), type="CS")],
        listing={"NEW": new},
        first={"NEW": LAST + timedelta(days=first)},
    ).ends
    assert end.reason == reason and end.valid_to == LAST + timedelta(days=1)


def test_a_trusts_next_fund_is_no_successor():
    new = {"ticker": "NEW", "cik": "7", "type": "ETF"}
    day = LAST + timedelta(days=1)
    (end,) = _plan([_delisted(day, type="ETF")], listing={"NEW": new}, first={"NEW": day}).ends
    assert end.reason == "delisted"


RENAMED = {"NEW": {**GONE, "ticker": "NEW"}}
NEXT = {"NEW": LAST + timedelta(days=1)}


def test_a_renamed_name_goes_on_under_the_new_ticker_the_day_it_first_trades():
    plan = _plan(listing=RENAMED, first=NEXT)
    assert plan.ends == (SpanEndRecord("ZZZ~1", "ZZZ", NEXT["NEW"], "renamed", "NEW"),)
    assert plan.review == {}


@pytest.mark.parametrize(
    ("changes", "word"),
    [
        ({"first": {}}, "do not follow"),
        ({"first": {"NEW": LAST}}, "do not follow"),
        ({"last": None}, "do not follow"),
        ({"first": {"NEW": SESSIONS[17]}}, "long after"),
        ({"last": FLOOR - timedelta(days=1), "first": {"NEW": FLOOR}}, "closed list"),
        ({"raw_after": ("ZZZ~1",)}, "raw bars"),
        ({"ratio": 1.6}, "the price moves"),
        ({"ratio": 0.5}, "the price moves"),
        ({"ruled": {"ZZZ~1": "its own instrument"}}, "ruled"),
        ({"listing": {**RENAMED, "TWO": {**GONE, "ticker": "TWO"}}}, "more than one"),
        (
            {
                "ids": {**IDS, "share_class_figi": {"BBG7"}},
                "listing": {"NEW": {**GONE, "ticker": "NEW", "share_class_figi": "BBG8"}},
            },
            "share class differs",
        ),
    ],
)
def test_a_rename_that_does_not_line_up_goes_to_review(changes, word):
    plan = _plan(**{"listing": RENAMED, "first": NEXT, **changes})
    assert plan.ends == () and word in plan.review["ZZZ~1"]


def test_a_rename_to_a_ticker_another_name_holds_goes_to_review():
    """The insert would break the one-security constraint and stop the whole batch every night."""
    held = OpenSpanRecord("NEW~0", "NEW", date(2015, 1, 2))
    plan = _plan(listing=RENAMED, first=NEXT, others=(held,))
    assert plan.ends == () and "NEW~0 already holds NEW" in plan.review["ZZZ~1"]


def test_a_cik_is_compared_when_there_is_no_figi():
    assert _plan(ids={"cik_ticker": {"0000000007:ZZZ"}}).ends
    assert "another security" in _plan(ids={"cik_ticker": {"0000000008:ZZZ"}}).review["ZZZ~1"]


def test_an_older_delisting_of_a_reused_ticker_does_not_hide_the_newest():
    old = _delisted(date(2008, 1, 2), composite_figi="BBG9")
    assert _plan([old, _delisted(LAST + timedelta(days=1))]).ends

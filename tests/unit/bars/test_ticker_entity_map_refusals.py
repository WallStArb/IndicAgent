"""The ruled handling of CIK-keyed tickers (todo 857): one example per rule and per way it goes wrong,
shaped on the names refused on 2027-01-01."""

from datetime import date, timedelta

import pytest

from src.intelligence.bars import ticker_entity_map_refusals as rules
from src.intelligence.bars.ticker_entity_map_pit import pit_record

SESSIONS = [d for d in (date(2026, 11, 2) + timedelta(n) for n in range(60)) if d.weekday() < 5]
ENDED, STARTS = SESSIONS[10], SESSIONS[11]
PREF = "Brookfield 5.25% Class A Preferred Limited Partnership Units Series 17"


def rec(ticker, kind="CS", name="", cik="1"):
    return pit_record(
        {"ticker": ticker, "cik": cik, "type": kind, "name": name or f"{ticker} Corp"}, "r"
    )


def trading(start, end=None, price=10.0):
    return {d: price for d in SESSIONS if d >= start and (end is None or d <= end)}


def rule(new, old=None, *, closes=None, held=None, listed=(), own=False, rivals=()):
    ticker = new.ticker
    records = {r.ticker: r for r in (new, old, *rivals) if r is not None}
    closes = closes or {ticker: trading(STARTS), "OLD": trading(SESSIONS[0], ENDED)}
    return rules.rule_cik_keyed(
        ticker,
        new,
        held={"OLD": "OLD"} if held is None else held,
        own_symbol=own,
        records=records,
        listed={t: records[t] for t in (ticker, *listed, *(r.ticker for r in rivals))},
        closes=closes,
        sessions=SESSIONS,
        new_tickers=[ticker, *(r.ticker for r in rivals)],
        price_jump=1.5,
    )


def verdict(ruling):
    return ruling.verdict, ruling.rule


def test_units_splitting_into_shares_are_new_while_the_unit_trades():
    closes = {"BHAI": trading(STARTS), "BHAIU": trading(SESSIONS[0])}
    unit = rec("BHAIU", "UNIT")
    got = rule(rec("BHAI"), unit, closes=closes, held={"BHAIU": "BHAIU"}, listed=("BHAIU",))
    assert verdict(got) == ("new", "1a")


def test_a_preferred_beside_the_common_is_new():
    closes = {"NFEGP": trading(STARTS), "NFE": trading(SESSIONS[0])}
    got = rule(rec("NFEGP", "PFD"), rec("NFE"), closes=closes, held={"NFE": "NFE"}, listed=("NFE",))
    assert verdict(got) == ("new", "1a")


def test_a_shell_under_its_new_ticker_is_a_proposed_rename():
    got = rule(rec("FDGX"), rec("OLD"))
    assert (got.verdict, got.renamed_from) == ("rename", "OLD")


def test_a_preferred_with_the_same_terms_is_a_rename_and_other_terms_are_held():
    new = rec("BEPFpA", "PFD", PREF)
    assert rule(new, rec("OLD", "PFD", PREF)).verdict == "rename"
    other = rec("OLD", "PFD", PREF.replace("5.25%", "5.75%"))
    assert verdict(rule(new, other)) == ("held", "1b-terms")
    assert verdict(rule(rec("BEPFpA", "PFD"), rec("OLD", "PFD"))) == ("held", "1b-terms")


@pytest.mark.parametrize(
    ("closes", "why"),
    [
        ({"FDGX": trading(STARTS, price=30.0), "OLD": trading(SESSIONS[0], ENDED)}, "1b-price"),
        ({"FDGX": trading(ENDED), "OLD": trading(SESSIONS[0], ENDED)}, "1b-both-traded"),
        ({"FDGX": trading(SESSIONS[18]), "OLD": trading(SESSIONS[0], ENDED)}, "1b-gap"),
    ],
)
def test_one_missed_rename_condition_holds(closes, why):
    assert verdict(rule(rec("FDGX"), rec("OLD"), closes=closes)) == ("held", why)


def test_two_candidates_on_a_side_hold():
    closes = {
        "FDGX": trading(STARTS),
        "FDGY": trading(STARTS),
        "OLD": trading(SESSIONS[0], ENDED),
    }
    got = rule(rec("FDGX"), rec("OLD"), closes=closes, rivals=(rec("FDGY"),))
    assert verdict(got) == ("held", "1b-several-candidates")


def test_a_name_ended_long_ago_does_not_block_a_new_security():
    closes = {"NEW": trading(SESSIONS[30]), "OLD": trading(SESSIONS[0], ENDED)}
    assert verdict(rule(rec("NEW"), rec("OLD"), closes=closes)) == ("new", "1a")


def test_a_when_issued_line_is_held():
    got = rule(rec("FLEXV", name="Flex Ltd. When Issued Ordinary Shares"), rec("OLD"))
    assert verdict(got) == ("held", "1a-when-issued")


def test_a_ticker_that_is_already_our_symbol_is_held():
    closes = {"CRH": trading(SESSIONS[0])}
    assert verdict(rule(rec("CRH"), closes=closes, held={}, own=True)) == ("held", "1c-own-symbol")


def test_a_held_name_renamed_earlier_is_found_by_its_current_ticker():
    closes = {"NEWER": trading(STARTS), "AUSB": trading(SESSIONS[0], ENDED)}
    got = rule(rec("NEWER"), rec("AUSB"), closes=closes, held={"VBND": "AUSB"})
    assert (got.verdict, got.renamed_from) == ("rename", "VBND")

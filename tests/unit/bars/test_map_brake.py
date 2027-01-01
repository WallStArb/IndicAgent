"""The brakes of the nightly map steps (todo 857): a short or old vendor list, or an implausible count of
changes, stops the step before it writes."""

from datetime import date

from src.intelligence.bars.map_brake import ListState, count_refusal, list_refusals

TODAY = date(2027, 1, 2)
BASE = {"tickers_active": 13257, "tickers_delisted": 23865}


def lists(active=13260, delisted=23870, fetched=TODAY):
    return {
        "tickers_active": ListState("20270102", fetched, active),
        "tickers_delisted": ListState("20270102", fetched, delisted),
    }


def refusals(found, baseline=BASE):
    return list_refusals(found, baseline, TODAY, max_age_days=1, max_drop_share=0.005)


def test_ordinary_lists_pass():
    assert refusals(lists()) == []


def test_yesterdays_lists_pass_and_older_ones_do_not():
    assert refusals(lists(fetched=date(2027, 1, 1))) == []
    assert len(refusals(lists(fetched=date(2026, 12, 31)))) == 2


def test_half_a_list_is_refused():
    (why,) = refusals(lists(active=6600))
    assert "tickers_active" in why and "6600" in why and "13257" in why


def test_a_drop_within_the_share_passes():
    assert refusals(lists(active=13200)) == []


def test_a_missing_list_is_refused():
    found = lists()
    del found["tickers_delisted"]
    (why,) = refusals(found)
    assert "tickers_delisted" in why


def test_no_baseline_is_refused_not_assumed():
    assert len(refusals(lists(), baseline={})) == 2


def test_a_count_over_its_limit_is_refused():
    assert count_refusal("ends", 150, 150) is None
    assert "245" in count_refusal("ends", 245, 150)

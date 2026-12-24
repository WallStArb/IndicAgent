"""Company mapping, same-day collapse and coverage rule v2 for Massive dividends (synthetic
records; the identities of the known wrong-owner cases are copied from the installed spans)."""

from __future__ import annotations

import ast
import random
import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from src.intelligence.bars import massive_dividends as v1
from src.intelligence.bars import massive_dividends_v2 as md

CAP = date(2026, 11, 10)
D = date
START = md.RULE_START
ONE = timedelta(days=1)
ALL_GROUPS = frozenset(
    md.Group(t, e, s) for t in md.CLAIMABLE_TYPES for e in md.ERAS for s in md.STATES
)


def _span(symbol, ticker, a, b=None):
    return md.TickerSpan(f"{symbol}-{ticker}-{a}", symbol, ticker, a, b)


def _ident(symbol, cik, kind="CS", listed=None):
    return md.SymbolIdentity(symbol, frozenset({cik} if cik else ()), kind, listed)


SPANS = [
    _span("COH", "COH", START, D(2017, 10, 31)),
    _span("COHw", "COHw", START, D(2003, 10, 2)),
    _span("TPR", "TPR", D(2017, 10, 31)),
    _span("TPR~948844", "TPR", START, D(2005, 7, 26)),
    _span("ACE", "ACE", START, D(2016, 1, 15)),
    _span("ACEpC", "ACEpC", START, D(2008, 5, 15)),
    _span("CB~20171", "CB", START, D(2016, 1, 1)),
    _span("CB", "CB", D(2016, 1, 29)),
    _span("MHP", "MHP", START, D(2013, 5, 14)),
    _span("MHFI", "MHFI", D(2013, 5, 31), D(2016, 4, 28)),
    _span("SPGI", "SPGI", D(2016, 4, 28)),
    _span("SLW", "SLW", D(2005, 7, 29), D(2017, 5, 16)),
    _span("WPM", "WPM", D(2017, 5, 31)),
    _span("LG", "LG", START, D(2016, 4, 29)),
    _span("SR~93456", "SR", START, D(2015, 3, 4)),
    _span("SR", "SR", D(2016, 4, 29)),
]
IDENTITIES = [
    _ident("COH", "1116132"),
    _ident("COHw", "1116132", "WARRANT"),
    _ident("TPR", "1116132", listed=D(2000, 10, 5)),
    _ident("TPR~948844", "948844"),
    _ident("ACE", "896159"),
    _ident("ACEpC", "896159", "PFD"),
    _ident("CB~20171", "20171"),
    _ident("CB", "896159", listed=D(1984, 2, 29)),
    _ident("MHP", "64040"),
    _ident("MHFI", "64040"),
    _ident("SPGI", "64040", listed=D(1929, 2, 14)),
    _ident("SLW", "1323404"),
    _ident("WPM", "1323404", listed=D(2004, 12, 29)),
    _ident("LG", "57183"),
    _ident("SR~93456", "93456"),
    _ident("SR", "1126956", listed=D(1950, 4, 3)),
]


def _index(spans=SPANS, identities=IDENTITIES):
    return md.CompanyIndex(spans, identities, CAP)


def _rec(i, ticker, ex, amount=0.5, kind="recurring", pay="2020-01-01", declared=None, cur="USD"):
    return v1.DividendRecord(f"r{i}", ticker, ex, amount, cur, kind, declared, 1, pay)


@pytest.mark.parametrize(
    ("ticker", "day", "owner"),
    [
        ("TPR", D(2015, 6, 3), "COH"),
        ("TPR", D(2004, 6, 3), "COH"),  # TPR~948844 held the ticker: refused
        ("CB", D(2015, 6, 26), "ACE"),  # not CB~20171, not the preferred ACEpC
        ("CB", D(2007, 6, 27), "ACE"),
        ("SPGI", D(2015, 8, 24), "MHFI"),
        ("SPGI", D(2010, 8, 24), "MHP"),  # two renames back
        ("WPM", D(2012, 8, 24), "SLW"),
        ("WPM", D(2020, 8, 24), "WPM"),
        ("COH", D(2015, 6, 3), "COH"),
    ],
)
def test_a_renamed_company_keeps_its_old_dividends(ticker, day, owner):
    assert _index().owner(ticker, day).symbol == owner


def test_a_reused_ticker_whose_later_company_was_listed_is_refused_not_guessed():
    # Spire (SR) was listed in 2012 but its CIK names no symbol of ours then: not SR~93456's,
    # and LG carries another CIK, so nothing captured links it.
    got = _index().owner("SR", D(2012, 12, 7))
    assert (got.symbol, got.reason) == (None, md.DROP_AMBIGUOUS)
    assert got.involved == ("SR~93456",)


def test_the_day_between_two_spans_has_no_owner():
    got = _index().owner("CB", D(2016, 1, 20))
    assert (got.symbol, got.reason) == (None, v1.DROP_UNMAPPED)


def _reuse(listed, cik="2", kind="CS", extra_spans=(), extra=()):
    spans = [_span("OLD", "X", START, D(2010, 1, 1)), _span("NEW", "X", D(2015, 1, 1))]
    return _index(
        [*spans, *extra_spans], [_ident("OLD", "1"), _ident("NEW", cik, kind, listed), *extra]
    )


def test_a_later_company_listed_after_the_ex_date_leaves_the_holder_its_record():
    assert _reuse(D(2014, 12, 1)).owner("X", D(2008, 1, 2)).symbol == "OLD"


@pytest.mark.parametrize(("listed", "cik"), [(None, "2"), (D(2001, 1, 1), "2"), (None, None)])
def test_no_evidence_against_the_later_holder_means_unknown(listed, cik):
    assert _reuse(listed, cik).owner("X", D(2008, 1, 2)).reason == md.DROP_AMBIGUOUS


def test_a_fund_trust_cik_is_never_a_rename_link():
    index = _reuse(
        None,
        kind="ETF",
        extra_spans=[_span("SIB", "SIB", START, D(2015, 1, 1))],
        extra=[_ident("SIB", "2", "ETF")],
    )
    assert index.owner("X", D(2008, 1, 2)).symbol is None
    assert index.owner("X", D(2012, 1, 2)).symbol is None


def test_one_fund_under_two_symbols_keeps_its_own_ticker():
    spans = [_span("PCY", "PCY", START, D(2018, 6, 1)), _span("PCY~2", "PCY", D(2018, 6, 29))]
    ids = [_ident("PCY", "7", "ETF"), _ident("PCY~2", "7", "ETF", D(2007, 10, 11))]
    assert _index(spans, ids).owner("PCY", D(2015, 1, 15)).symbol == "PCY"
    ids[1] = _ident("PCY~2", "8", "ETF", D(2007, 10, 11))  # another trust: undecided
    assert _index(spans, ids).owner("PCY", D(2015, 1, 15)).symbol is None


def test_two_share_classes_of_the_later_company_are_ambiguous():
    index = _reuse(
        None,
        extra_spans=[_span(s, s, START, D(2015, 1, 1)) for s in ("KA", "KB")],
        extra=[_ident("KA", "2"), _ident("KB", "2")],
    )
    got = index.owner("X", D(2012, 1, 2))
    assert got.reason == md.DROP_AMBIGUOUS and got.involved == ("KA", "KB")


def test_a_company_mate_that_did_not_hand_over_the_listing_is_ambiguous():
    index = _reuse(
        None,
        extra_spans=[_span("K", "K", START, D(2013, 1, 1))],
        extra=[_ident("K", "2")],
    )
    assert index.owner("X", D(2012, 1, 2)).reason == md.DROP_AMBIGUOUS


# --- collapse -------------------------------------------------------------------------------

ACME = [_span("ACME", "ACME", START)]


def _collapse(records, spans=ACME, identities=(_ident("ACME", "9"),)):
    return md.collapse_events(records, _index(spans, identities), CAP)


def test_same_size_payments_of_two_known_types_are_both_kept():
    ex = D(2025, 2, 18)
    out = _collapse([_rec(1, "ACME", ex, 0.15), _rec(2, "ACME", ex, 0.15, "supplemental")])
    assert out.events["ACME"][0].amount == pytest.approx(0.30)


@pytest.mark.parametrize("kind", ["recurring", "unknown", None])
def test_a_repeat_or_an_untyped_copy_is_one_payment(kind):
    ex = D(2025, 2, 18)
    out = _collapse([_rec(1, "ACME", ex, 0.15), _rec(2, "ACME", ex, 0.15, kind)])
    assert out.events["ACME"][0].amount == 0.15
    assert out.events["ACME"][0].record_ids == ("r1", "r2")


@pytest.mark.parametrize(
    ("other", "reason"),
    [
        (dict(amount=0.151), v1.DROP_CONFLICTING),
        (dict(amount=0.15, pay="2020-02-01"), v1.DROP_CONFLICTING),
        (dict(cur="CAD"), v1.DROP_NON_USD),
        (dict(amount=None), v1.DROP_BAD_AMOUNT),
    ],
)
def test_an_unsettled_date_is_dropped_whole(other, reason):
    ex = D(2025, 2, 18)
    out = _collapse([_rec(1, "ACME", ex, 0.15), _rec(2, "ACME", ex, **other)])
    assert out.events == {} and out.drops[reason] == 2 and out.dropped_dates["ACME"] == {ex}


def test_one_dividend_filed_under_both_tickers_is_never_summed():
    ex = D(2015, 6, 3)
    same = [_rec(1, "COH", ex, 0.3375), _rec(2, "TPR", ex, 0.3375, "special")]
    out = _collapse(same, SPANS, IDENTITIES)
    assert out.events["COH"][0].amount == 0.3375
    out = _collapse([same[0], _rec(2, "TPR", ex, 0.4)], SPANS, IDENTITIES)
    assert out.events == {} and out.drops[v1.DROP_CONFLICTING] == 2


def test_an_ambiguous_record_marks_everyone_it_could_belong_to():
    ex = D(2012, 12, 7)
    out = _collapse([_rec(1, "SR", ex)], SPANS, IDENTITIES)
    assert out.events == {} and out.drops[md.DROP_AMBIGUOUS] == 1
    assert out.ambiguous_dates == {"SR~93456": {ex}}


def test_a_refused_owner_is_counted():
    out = _collapse([_rec(1, "CB", D(2015, 6, 26), 0.67)], SPANS, IDENTITIES)
    assert list(out.events) == ["ACE"] and out.reassigned == {("CB~20171", "ACE"): 1}
    assert out.recovered == {}
    out = _collapse([_rec(1, "TPR", D(2015, 6, 3))], SPANS, IDENTITIES)
    assert out.recovered == {"COH": 1} and out.reassigned == {}


# --- coverage rule v2 -----------------------------------------------------------------------


def _cover(facts=None, spans=ACME, claimed=ALL_GROUPS, kind="CS", capture=D(2025, 12, 31)):
    return md.coverage(facts or md.NameFacts(), spans, kind, capture, claimed)


def _facts(days=(), **kw):
    return md.NameFacts(reported=frozenset(days), **kw)


def _reasons(cov, day):
    return {r for h in cov.holes if h.gap_from <= day <= h.gap_to for r in h.reasons}


def test_a_name_with_no_event_is_a_known_zero_in_a_claimed_group_only():
    cov = _cover()
    assert (cov.covered_from, cov.covered_to, cov.holes) == (START, D(2025, 12, 31), ())
    assert _cover(claimed=frozenset()) is None
    assert _cover(kind="PFD") is None and _cover(kind=None) is None


def test_without_a_claimed_group_only_the_event_days_are_known():
    days = [D(2010, 1, 4), D(2010, 4, 5)]
    cov = _cover(_facts(days), claimed=frozenset())
    known = [d for d in _days(START, CAP) if cov.covers(d)]
    assert known == days
    assert _reasons(cov, D(2010, 2, 1)) == {md.GAP_UNPROVEN}


def test_groups_split_by_era_and_by_state():
    first = D(2010, 1, 4)
    only = frozenset({md.Group("CS", "2007-2012", md.AFTER_EVENT)})
    cov = _cover(_facts([first]), claimed=only)
    assert not cov.covers(first - ONE) and cov.covers(first) and cov.covers(first + ONE)
    assert cov.covers(D(2012, 12, 31)) and not cov.covers(D(2013, 1, 1))


def test_no_era_reaches_2026():
    cov = _cover(capture=CAP)
    assert cov.covers(D(2025, 12, 31)) and not cov.covers(D(2026, 1, 1))


def test_the_overdue_window_is_1_25_to_2_25_past_intervals():
    days = [D(2010, 1, 1) + timedelta(days=100 * i) for i in range(3)]
    cov, last = _cover(_facts(days)), days[-1]
    assert cov.covers(last + 124 * ONE) and not cov.covers(last + 125 * ONE)
    assert not cov.covers(last + 225 * ONE) and cov.covers(last + 226 * ONE)
    assert _reasons(cov, last + 200 * ONE) == {md.GAP_OVERDUE}


def test_one_gap_is_no_interval_and_the_median_reads_the_last_eight():
    assert _cover(_facts([D(2010, 1, 1), D(2010, 4, 1)])).holes == ()
    days = [D(2004, 1, 1)]
    for gap in [30] * 9 + [100] * 8:
        days.append(days[-1] + gap * ONE)
    cov = _cover(_facts(days))
    assert cov.covers(days[-1] + 124 * ONE) and not cov.covers(days[-1] + 125 * ONE)


def test_a_payment_inside_the_window_ends_it_and_does_not_repair_it():
    days = [D(2010, 1, 1) + timedelta(days=100 * i) for i in range(3)]
    late = days[-1] + 150 * ONE
    cov = _cover(_facts([*days, late]))
    assert not cov.covers(late - ONE) and cov.covers(late) and cov.covers(late + ONE)


def test_dropped_late_ambiguous_and_span_days_are_unknown():
    spans = [_span("A", "A", D(2008, 1, 1), D(2010, 1, 1)), _span("A", "B", D(2010, 2, 1))]
    d1, d2, d3 = D(2008, 5, 1), D(2008, 9, 1), D(2009, 5, 1)
    cov = _cover(
        _facts([d1, d2], dropped=frozenset({d1}), late=frozenset({d2}), ambiguous=frozenset({d3})),
        spans,
    )
    assert cov.covered_from == D(2008, 1, 1)
    assert _reasons(cov, d1) == {v1.GAP_DROPPED} and _reasons(cov, d2) == {md.GAP_LATE}
    assert _reasons(cov, d3) == {md.GAP_AMBIGUOUS}
    assert _reasons(cov, D(2010, 1, 1)) == _reasons(cov, D(2010, 1, 31)) == {v1.GAP_SPAN}
    assert cov.covers(D(2009, 12, 31)) and cov.covers(D(2010, 2, 1))


def test_the_claim_stops_at_the_last_ticker_span():
    cov = _cover(spans=[_span("A", "A", D(2008, 1, 1), D(2010, 1, 1))])
    assert cov.covered_to == D(2009, 12, 31)


def test_the_veto_starts_at_the_filing_date_and_needs_a_year_without_a_listed_event():
    year = md.StatementYear(D(2012, 12, 31), D(2013, 2, 20))
    cov = _cover(_facts(statements=(year,)))
    assert cov.covers(D(2013, 2, 19)) and not cov.covers(D(2013, 2, 20))
    assert _reasons(cov, D(2020, 1, 2)) == {md.GAP_VETO}
    listed = _facts(statements=(year,), company_reported=frozenset({D(2012, 6, 1)}))
    assert _cover(listed).holes == ()
    young = [_span("A", "A", D(2012, 6, 1))]  # the year began before the listing
    assert _cover(_facts(statements=(year,)), young).holes == ()


def _days(a, b):
    return [a + i * ONE for i in range((b - a).days + 1)]


CUTS = [D(2008, 12, 31), D(2012, 12, 31), D(2016, 12, 30), D(2020, 12, 31), D(2024, 12, 31)]


def _random_name(rng):
    """Records (one ticker per span), statements and spans of one synthetic company."""
    turn = D(2011, 1, 1) + rng.randrange(1500) * ONE
    spans = [_span("S", "A", START, turn), _span("S", "B", turn + rng.choice([0, 40]) * ONE)]
    records, day, i = [], START + rng.randrange(900) * ONE, 0
    step = rng.choice([30, 91, 182])
    while day < D(2025, 12, 1):
        ticker = "A" if day < turn else "B"
        declared = day + rng.choice([-20, -20, -20, 5]) * ONE
        records.append(
            _rec(
                i,
                ticker,
                day,
                0.5,
                "recurring",
                str(day),
                declared,
                rng.choice(["USD"] * 9 + ["CAD"]),
            )
        )
        if rng.random() < 0.05:
            step = rng.choice([30, 91, 182])
        jump = rng.choices([1.0, 1.6, 2.0, 6.0], [90, 4, 3, 3])[0]
        day, i = day + max(1, int(step * jump) + rng.randrange(-4, 5)) * ONE, i + 1
    statements = tuple(
        md.StatementYear(D(y, 12, 31), D(y + 1, 2, 1) + rng.randrange(700) * ONE)
        for y in range(2009, 2024)
        if rng.random() < 0.8
    )
    return spans, records, statements


def _states(spans, records, statements, cut):
    index = md.CompanyIndex(spans, [_ident("S", "1")], CAP)
    out = md.collapse_events([r for r in records if r.ex_date <= cut], index, cut)
    facts = md.name_facts(out, "S", [s for s in statements if s.filed_on <= cut])
    cov = md.coverage(facts, spans, "CS", cut, ALL_GROUPS)
    events = {e.ex_date for e in out.events.get("S", [])}
    return lambda d: (cov is not None and cov.covers(d), d in events)


def _flips(n=25):
    rng = random.Random(442)
    flips, unknown = 0, 0
    for _ in range(n):
        name = _random_name(rng)
        full = _states(*name, D(2025, 12, 31))
        for cut in CUTS:
            then = _states(*name, cut)
            for d in _days(START, cut)[::3] + _days(cut - 400 * ONE, cut):
                flips += then(d) != full(d)
                unknown += not full(d)[0]
    return flips, unknown


def test_v3_cutting_the_records_changes_no_earlier_state():
    flips, unknown = _flips()
    assert flips == 0 and unknown > 1000


def test_v3_catches_a_whole_history_median(monkeypatch):
    monkeypatch.setattr(
        md, "past_interval", lambda days, i: float(v1.payment_interval(days) or 0) or None
    )
    assert _flips(8)[0] > 0


# --- contracts ------------------------------------------------------------------------------

ROOT = Path(__file__).resolve().parents[3]


def test_the_rule_constants_are_the_frozen_ones():
    r = md.RULE
    assert (md.RULE_ID, md.RULE_START) == ("massive-dividend-coverage-v2", D(2003, 9, 10))
    assert (r.overdue_from, r.overdue_to, r.median_gaps, r.min_gaps) == (1.25, 2.25, 8, 2)
    assert md.CLAIMABLE_TYPES == ("CS", "ETF", "ADRC")


def test_migration_696_accepts_exactly_the_reasons_the_two_rules_write():
    path = next((ROOT / "production/migrations").glob("696_*.sql"))
    sql = path.read_text().split("BEGIN;", 2)[-1]
    allowed = set(re.findall(r"'(\w+)'", re.search(r"ARRAY\[(.*?)\]", sql, re.S).group(1)))
    assert allowed == {
        v1.GAP_CADENCE,
        v1.GAP_SPAN,
        v1.GAP_DROPPED,
        md.GAP_LATE,
        md.GAP_AMBIGUOUS,
        md.GAP_OVERDUE,
        md.GAP_UNPROVEN,
        md.GAP_VETO,
    }
    assert md.RULE_ID in sql


def test_only_the_writer_imports_the_module():
    users = []
    for root in ("src", "services", "scripts"):
        for path in (ROOT / root).rglob("*.py"):
            text = path.read_text()
            if "massive_dividends_v2" in text and path.name != "massive_dividends_v2.py":
                ast.parse(text)
                users.append(str(path.relative_to(ROOT)))
    assert users == ["services/dividend_event_writer.py"]

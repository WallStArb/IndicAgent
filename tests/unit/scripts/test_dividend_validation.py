"""Scorers of the dividend validation (docs/plans/2026-12-24-dividend-data-fix.md)."""

from datetime import date, timedelta

import pytest

from scripts.research.dividend_validation import halves, population, score, yahoo_pull
from src.intelligence.bars import massive_dividends as v1
from src.intelligence.bars import massive_dividends_v2 as v2
from src.intelligence.bars.massive_symbol_map import TickerSpan

_EVEN = next(s for s in ("A", "B", "C", "D", "E", "F", "G") if halves.half_of(s) == "even")
_ODD = next(s for s in ("A", "B", "C", "D", "E", "F", "G") if halves.half_of(s) == "odd")
_CAPTURE = date(2026, 11, 10)
_GROUP = v2.Group("CS", "2013-2025", v2.NO_EVENT_YET)


def _claim(reported=(), holes=(), start=date(2013, 1, 1), end=date(2025, 12, 31), name="X"):
    return score.NameClaim(
        name,
        start,
        end,
        tuple(v1.Hole(a, b, ("cadence_gap",)) for a, b in holes),
        tuple(reported),
    )


def test_held_out_names_cannot_reach_a_scorer():
    halves.require_development([_EVEN])
    with pytest.raises(RuntimeError):
        halves.require_development([_EVEN, _ODD])


def test_sampled_and_odd_names_are_sealed():
    assert yahoo_pull.folder(_EVEN, set()) == yahoo_pull.OPEN
    assert yahoo_pull.folder(_EVEN, {_EVEN}) == yahoo_pull.SEALED
    assert yahoo_pull.folder(_ODD, set()) == yahoo_pull.SEALED


def test_v1_sample_is_capped_per_type_and_ordered_by_hash():
    names = [f"N{i}" for i in range(10)]
    types = {n: "CS" for n in names} | {"N0": "ETN"}
    got = population.v1_sample(names, types, per_type=3)
    assert len(got) == 3 and "N0" not in got
    assert got == population.v1_sample(list(reversed(names)), types, per_type=3)


def _row(endpoint, filed, dividends=None, preferred=None, cik="1", end="2015-12-31"):
    return {
        "endpoint": endpoint,
        "cik": cik,
        "period_end": end,
        "filed_on": filed,
        "dividends": dividends,
        "preferred": preferred,
    }


def test_statement_year_shows_common_dividends_only_above_preferred_filed_by_then():
    cash, income = "cash_flow_statements", "income_statements"
    rows = [
        _row(income, "2016-02-01", preferred="10"),
        _row(cash, "2016-02-01", dividends="-10"),
        _row(cash, "2017-02-01", dividends="-25"),
        _row(cash, "2016-02-01", dividends="0", cik="2"),
        _row(cash, "2016-02-01", dividends=None, cik="3"),
    ]
    got = score.fiscal_years(rows)
    assert got["1"] == [score.FiscalYear(date(2015, 12, 31), date(2016, 2, 1), date(2017, 2, 1))]
    assert got["2"][0].paid_from is None
    assert "3" not in got  # a missing value is not a zero
    assert score.veto_years(got["2"]) == []


def test_v1_counts_only_zero_years_the_witness_covers():
    claim = _claim(reported=[date(2015, 3, 1)], holes=[(date(2016, 5, 1), date(2016, 5, 2))])
    witness = score.Witness(
        date(2013, 1, 2),
        date(2020, 12, 31),
        ((date(2014, 3, 1), 0.01), (date(2014, 6, 1), 0.01), (date(2015, 3, 1), 0.01)),
    )
    years = score.v1_name_years(claim, "CS", witness)
    by_year = dict(zip([2013, 2014, 2017, 2018, 2019, 2020], years, strict=True))
    assert by_year[2014].missed == 2
    assert by_year[2014].missed_yield == pytest.approx(0.02)
    assert by_year[2014].group.state == v2.NO_EVENT_YET
    assert by_year[2017].group.state == v2.AFTER_EVENT


def test_v1_needs_two_hundred_name_years():
    rows = [score.NameYear(f"N{i}", _GROUP, 0, 0.0) for i in range(199)]
    assert score.v1_score(rows)[_GROUP]["pass"] is False
    rows.append(score.NameYear("N199", _GROUP, 0, 0.0))
    assert score.v1_score(rows)[_GROUP]["pass"] is True


def test_v1_fails_on_missed_yield_alone():
    rows = [score.NameYear(f"N{i}", _GROUP, 0, 0.0) for i in range(999)]
    rows.append(score.NameYear("Z", _GROUP, 1, 1.0))
    got = score.v1_score(rows)[_GROUP]
    assert got["agreement"] == 0.999 and got["pass"] is False


def test_v2_dead_minus_live():
    def obs(name, live, paid):
        return score.StatementObservation(name, _GROUP, live, paid)

    rows = [obs(f"L{i}", True, False) for i in range(100)]
    rows += [obs(f"D{i}", False, i < 5) for i in range(100)]
    got = score.v2_score(rows)[_GROUP]
    assert got["diff"] == pytest.approx(0.05) and got["pass"] is False
    assert score.v2_score(rows[:100])[_GROUP]["scorable"] is False


def test_v2_skips_years_that_are_not_zero():
    years = [score.FiscalYear(date(y, 12, 31), date(y + 1, 2, 1), None) for y in (2014, 2015)]
    claim = _claim(reported=[date(2015, 6, 1)])
    got = score.v2_observations(claim, "CS", True, years)
    assert [o.group.state for o in got] == [v2.NO_EVENT_YET]


def test_zero_stretches_exclude_holes_events_and_days_after_the_cut():
    claim = _claim(reported=[date(2013, 1, 3)], holes=[(date(2013, 1, 5), date(2013, 1, 6))])
    assert score.zero_stretches(claim, date(2013, 1, 8)) == [
        (date(2013, 1, 1), date(2013, 1, 2)),
        (date(2013, 1, 4), date(2013, 1, 4)),
        (date(2013, 1, 7), date(2013, 1, 8)),
    ]
    assert score.zero_stretches(None, date(2013, 1, 8)) == []
    a = [(date(2013, 1, 1), date(2013, 1, 4))]
    assert score.changed_days(a, [(date(2013, 1, 1), date(2013, 1, 2))]) == 2


def test_v4_tolerance_and_split_ratio():
    day = date(2015, 3, 2)
    massive = [(day, 0.010, 50.0), (day + timedelta(91), 0.005, 50.0)]
    witness = [(day + timedelta(3), 0.0101), (day + timedelta(91), 0.010), (day, 0.010)]
    pairs = score.match_events(massive, witness)
    assert [p[2] for p in pairs] == [0.010, 0.010]  # nearest first, one to one
    got = score.v4_score([score.Pair("X", *p) for p in pairs])
    assert got["disagree"] == 1 and got["split_ratio_cases"] == 1 and got["pass"] is False


def test_v5_known_share_and_dead_minus_live():
    cells = [score.Cell(f"L{i}", date(2015, 1, 31), _GROUP, True) for i in range(50)]
    cells += [score.Cell(f"D{i}", date(2015, 1, 31), _GROUP, False) for i in range(50)]
    got = score.v5_score(cells, lambda c: c.symbol != "D0", [_GROUP])
    assert got["known"] == pytest.approx(0.99)
    assert got["gap"] == pytest.approx(-0.02)
    assert got["pass"] is True
    worse = score.v5_score(cells, lambda c: c.symbol not in ("D0", "D1"), [_GROUP])
    assert worse["pass"] is False and list(worse["outside"]) == [_GROUP]


def test_live_means_the_last_span_is_open():
    spans = [
        TickerSpan("1", "X", "OLD", date(2003, 9, 10), date(2010, 1, 1)),
        TickerSpan("2", "X", "NEW", date(2010, 1, 1), None),
    ]
    assert population.is_live(spans) and population.current_ticker(spans) == "NEW"
    assert not population.is_live(spans[:1])


def test_v3_is_unchanged_by_later_records():
    spans = [TickerSpan("1", _EVEN, "T", date(2003, 9, 10), None)]
    identity = v2.SymbolIdentity(_EVEN, frozenset({"9"}), "CS", None)
    index = v2.CompanyIndex(spans, [identity], _CAPTURE)
    records = [
        v1.DividendRecord(str(i), "T", date(y, 3, 1), 0.1, "USD", None, None, "CD", 1)
        for i, y in enumerate((2006, 2007, 2008, 2014))
    ]
    inputs = population.Inputs(
        capture_date=_CAPTURE,
        index=index,
        collapsed=v2.collapse_events(records, index, _CAPTURE),
        records=records,
        spans=spans,
        identities=[identity],
        instruments={_EVEN: True},
        membership=[],
        prev_close={_EVEN: {r.ex_date: 10.0 for r in records}},
        yahoo_coverage={},
        yahoo_events=[],
    )
    got = score.v3_changes(inputs, {}, [_EVEN])
    assert {v["days_changed"] for v in got.values()} == {0}


def test_funds_and_the_first_era_can_never_be_claimed():
    got = {(g.security_type, g.era) for g in score.STATEMENT_SCORABLE_GROUPS}
    assert got == {(t, e) for t in ("CS", "ADRC") for e in ("2007-2012", "2013-2025")}


def test_a_year_whose_preferred_is_only_null_is_marked():
    cash, income = "cash_flow_statements", "income_statements"
    rows = [
        _row(income, "2016-02-01"),
        _row(cash, "2016-02-01", dividends="-10"),
        _row(income, "2016-02-01", preferred="0", cik="2"),
        _row(cash, "2016-02-01", dividends="-10", cik="2"),
        _row(cash, "2016-02-01", dividends="-10", cik="3"),
    ]
    got = score.fiscal_years(rows)
    assert [got[c][0].preferred_null for c in ("1", "2", "3")] == [True, False, False]

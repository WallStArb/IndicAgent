"""Statement pages: usable lines, excluded shares and EPS, hashes (fundamentals lane)."""

from datetime import date

import pytest

from services.statement_fact_writer import capture_rows
from src.intelligence.statements import NO_FISCAL, parse_statement_page


def _item(**extra):
    base = {
        "tickers": ["AA"],
        "cik": "0000004281",
        "period_end": "2024-03-31",
        "filing_date": "2024-05-01",
        "timeframe": "quarterly",
        "fiscal_year": 2024,
        "fiscal_quarter": 1,
        "revenue": 100.0,
        "net_income_loss_attributable_common_shareholders": 10.0,
        "basic_shares_outstanding": 1000.0,
        "diluted_earnings_per_share": 0.01,
    }
    return {**base, **extra}


def _parse(**extra):
    return parse_statement_page("income", {"results": [_item(**extra)]})[0]


def test_shares_and_eps_are_carried_but_not_usable_lines():
    r = _parse()
    assert set(r.lines) == {"revenue", "net_income_loss_attributable_common_shareholders"}
    assert set(r.excluded_lines) == {"basic_shares_outstanding", "diluted_earnings_per_share"}
    assert r.labels == {"tickers": ["AA"]}


def test_a_restated_share_count_changes_lines_hash_but_not_usable_hash():
    a, b = _parse(), _parse(basic_shares_outstanding=1100.0)
    assert a.lines_hash != b.lines_hash
    assert a.usable_hash == b.usable_hash
    assert _parse(revenue=101.0).usable_hash != a.usable_hash


def test_float_noise_below_1e9_relative_is_not_a_restatement():
    assert _parse(revenue=100.0).usable_hash == _parse(revenue=100.0 * (1 + 1e-12)).usable_hash
    assert _parse(revenue=100.0).usable_hash != _parse(revenue=100.0 * (1 + 1e-6)).usable_hash


def test_a_filing_date_change_is_a_restatement():
    assert _parse().usable_hash != _parse(filing_date="2024-05-02").usable_hash


def test_missing_fiscal_fields_are_minus_one_not_zero():
    r = _parse(fiscal_year=None, fiscal_quarter=None)
    assert (r.fiscal_year, r.fiscal_quarter) == (NO_FISCAL, NO_FISCAL)
    assert r.period_end == date(2024, 3, 31)


def test_a_non_numeric_field_or_missing_key_field_raises():
    with pytest.raises(ValueError, match="non-numeric"):
        _parse(revenue="n/a")
    with pytest.raises(ValueError, match="without"):
        _parse(cik="")


def test_capture_rows_dedupes_a_key_listed_twice_and_refuses_two_value_sets():
    one = parse_statement_page("income", {"results": [_item(), _item()]})
    facts, seen, duplicates, fields = capture_rows(iter(one), "20261204")
    assert (len(facts), len(seen), duplicates) == (1, 1, 1)
    assert "revenue" in fields and "basic_shares_outstanding" in fields
    clash = parse_statement_page("income", {"results": [_item(), _item(revenue=5.0)]})
    with pytest.raises(RuntimeError, match="two value sets"):
        capture_rows(iter(clash), "20261204")

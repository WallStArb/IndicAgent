"""Migration 669 contract: leveraged and inverse ETF tags for the pair legs (todo 766 part 2).

Reads the .sql text only (no DB), SQL line comments stripped.
"""

from __future__ import annotations

import re

from tests.unit._source_grep_helpers import read_source

_RAW = read_source("production", "migrations", "669_leveraged_inverse_etf_tags.sql")
_CODE = re.sub(r"--[^\n]*", "", _RAW)
_FLAT = re.sub(r"\s+", " ", _CODE)


def test_one_transaction_pure_insert_no_ddl():
    assert _CODE.strip().startswith("BEGIN;")
    assert _CODE.rstrip().endswith("COMMIT;")
    for forbidden in ("CREATE ", "ALTER ", "DROP ", "UPDATE ", "DELETE ", "TRUNCATE "):
        assert forbidden not in _CODE


def test_vocabulary_is_definitional_and_idempotent():
    assert "('leveraged', 'exposure'" in _FLAT
    assert "('inverse', 'exposure'" in _FLAT
    assert _FLAT.count("'definitional'") == 2
    assert _FLAT.count("ON CONFLICT (symbol, tag) DO NOTHING") == 1
    assert _FLAT.count("ON CONFLICT (tag) DO NOTHING") == 1


def test_rows_are_human_and_cover_every_instrument_of_a_fund():
    assert "'human'" in _FLAT
    assert "split_part(i.symbol, '~', 1) = f.ticker" in _FLAT
    assert "f.include_bare OR i.symbol <> f.ticker" in _FLAT


def test_symbol_reuse_bare_symbols_are_excluded():
    assert re.search(r"\('SDS',\s+false,", _CODE)
    assert re.search(r"\('TZA',\s+false,", _CODE)


def test_every_fund_row_states_factor_partner_and_source():
    rows = re.findall(r"\('([A-Z]+)',\s+(?:true|false),\s+(-?\d\.\d),\s+'([A-Z]+)',", _CODE)
    assert len(rows) == 19
    tickers = {ticker for ticker, _, _ in rows}
    assert {partner for _, _, partner in rows} <= tickers
    assert "'leverage_factor'" in _CODE and "'source'" in _CODE and "'partner'" in _CODE


def test_valid_from_is_per_instrument_not_blanket():
    assert "2000-01-01" not in _CODE
    assert "c.valid_from::timestamptz" in _FLAT
    starts = re.findall(
        r"\('([A-Z]+(?:~\w+)?)', DATE '[\d-]+', DATE '[\d-]+', '(first_bar_1d|verified_launch_date)'\)",
        _CODE,
    )
    assert len(starts) == 32
    assert len({symbol for symbol, _ in starts}) == 32
    assert "JOIN start s ON s.symbol = i.symbol" in _FLAT
    for field in ("'date_source'", "'first_bar'", "'launch_date'", "'verified'", "'index'"):
        assert field in _CODE


def test_unverified_rows_never_claim_a_prospectus():
    funds = re.search(r"WITH fund\(.*?\n\),\nstart", _CODE, re.S).group(0)
    rows = re.findall(r"\('([A-Z]+)',.*?, (true|false), '([^']*)'\)", funds)
    assert len(rows) == 19
    unverified = {t for t, v, _ in rows if v == "false"}
    assert unverified == {"SPXS", "SOXS", "FAS", "FAZ", "TNA", "TZA", "LABD", "TMV"}
    for ticker, verified, source in rows:
        if verified == "false":
            assert source.startswith("fund name only, prospectus not read")
        else:
            assert "prospectus not read" not in source


def test_tag_descriptions_state_the_multiple_rule():
    assert "absolute value above 1" in _CODE
    assert "SVXY at -0.5" in _CODE and "deliberate, not an omission" in _CODE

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

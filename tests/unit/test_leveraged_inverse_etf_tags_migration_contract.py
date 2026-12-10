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


_FACTORS = {
    "TQQQ": (3.0, "SQQQ"),
    "SQQQ": (-3.0, "TQQQ"),
    "UPRO": (3.0, "SPXU"),
    "SPXU": (-3.0, "UPRO"),
    "SPXS": (-3.0, "UPRO"),
    "SDS": (-2.0, "SSO"),
    "SSO": (2.0, "SDS"),
    "SOXL": (3.0, "SOXS"),
    "SOXS": (-3.0, "SOXL"),
    "FAS": (3.0, "FAZ"),
    "FAZ": (-3.0, "FAS"),
    "TNA": (3.0, "TZA"),
    "TZA": (-3.0, "TNA"),
    "LABU": (3.0, "LABD"),
    "LABD": (-3.0, "LABU"),
    "TMF": (3.0, "TMV"),
    "TMV": (-3.0, "TMF"),
    "UVXY": (1.5, "SVXY"),
    "SVXY": (-0.5, "UVXY"),
}


def _funds() -> str:
    return re.search(r"WITH fund\(.*?\n\),\nstart", _CODE, re.S).group(0)


def test_every_row_is_verified_and_names_its_source():
    rows = re.findall(r"\('([A-Z]+)',.*?, (true|false), '([^']*)'\)", _funds())
    assert len(rows) == 19
    assert {v for _, v, _ in rows} == {"true"}
    for ticker, _, source in rows:
        assert "prospectus not read" not in source and "fund name only" not in source, ticker


def test_the_exact_factor_and_partner_map_is_pinned():
    rows = re.findall(r"\('([A-Z]+)', (?:true|false), (-?\d\.\d), '([A-Z]+)',", _funds())
    assert {t: (float(f), p) for t, f, p in rows} == _FACTORS


def test_partners_are_mutual_except_spxs():
    for ticker, (_, partner) in _FACTORS.items():
        if ticker != "SPXS":
            assert _FACTORS[partner][1] == ticker, ticker
    assert _FACTORS["SPXS"][1] == "UPRO" and _FACTORS["UPRO"][1] == "SPXU"


def test_per_tag_row_counts_follow_from_the_factors():
    funds = {t for t in _FACTORS}
    starts = re.findall(r"\('([A-Z]+)(?:~\w+)?', DATE '[\d-]+', DATE '[\d-]+', '\w+'\)", _CODE)
    assert len(starts) == 32 and set(starts) <= funds
    per_fund = {t: starts.count(t) for t in funds}
    leveraged = sum(n for t, n in per_fund.items() if abs(_FACTORS[t][0]) > 1)
    inverse = sum(n for t, n in per_fund.items() if _FACTORS[t][0] < 0)
    assert (leveraged, inverse) == (30, 22)


def test_the_header_does_not_claim_unread_filings_as_facts():
    assert "(secondary only)" in _RAW and "not claimed" in _RAW
    assert "todo 766 pair set only" in _RAW


def test_tag_descriptions_state_the_multiple_rule():
    assert "absolute value above 1" in _CODE
    assert "SVXY at -0.5" in _CODE and "deliberate, not an omission" in _CODE
    assert _CODE.count("Coverage is the todo 766 pair set only (19 funds)") == 2
    assert _CODE.count("about 348 other ProShares and Direxion tickers") == 2

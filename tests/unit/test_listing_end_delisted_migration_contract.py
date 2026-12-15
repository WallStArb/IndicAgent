"""Migration 678 writes a gate input: its literal rows must satisfy the ruling they claim.

Lead ruling 2026-12-13 (todo 770): a vendor delisted date 0 to 7 days after the last traded
canonical 1d bar, identity-matched by CIK or composite FIGI; last_session is that bar.
"""

import re
from datetime import date
from pathlib import Path

_SQL = (
    Path(__file__).resolve().parents[2]
    / "production/migrations/678_listing_end_vendor_confirmed_delisted.sql"
).read_text()

_ROW = re.compile(
    r"^    \('(?P<symbol>[^']+)', '(?P<last>[\d-]{10})', '(?P<vendor>\w+)', "
    r"'(?P<delisted>[^']+)', (?P<capture>\d+), '(?P<cik>\d*)', '(?P<figi>[^']*)', "
    r"'(?P<ticker>[^']+)'\),?$",
    re.MULTILINE,
)
_ROWS = [m.groupdict() for m in _ROW.finditer(_SQL)]


def test_every_row_parses_and_names_are_unique() -> None:
    literal_rows = _SQL.split("proven (symbol,")[1].split("INSERT INTO listing_end")[0]
    assert len(_ROWS) == sum(line.startswith("    ('") for line in literal_rows.splitlines())
    assert len({r["symbol"] for r in _ROWS}) == len(_ROWS) == 3141


def test_every_row_meets_the_ruling() -> None:
    for row in _ROWS:
        gap = date.fromisoformat(row["delisted"][:10]) - date.fromisoformat(row["last"])
        assert 0 <= gap.days <= 7, row
        assert row["cik"] or row["figi"], row


def test_insert_is_idempotent_and_reason_is_delisted() -> None:
    assert "WHERE NOT EXISTS (SELECT 1 FROM listing_end le WHERE le.symbol = p.symbol)" in _SQL
    assert "p.last_session::date, 'delisted'" in _SQL


def test_names_that_traded_after_their_last_bar_are_not_certified() -> None:
    assert not {"IQW", "BIOD"} & {r["symbol"] for r in _ROWS}


def test_renamed_names_are_not_recorded_as_delisted() -> None:
    assert not {"GIG~2023730", "MNGA"} & {r["symbol"] for r in _ROWS}


def test_names_with_a_possible_successor_are_held_back() -> None:
    renamed = {
        "ACXM",
        "AACQ",
        "CCIV",
        "RDS.A",
        "APY~0KX90HW6",
        "STA",
        "COH",
        "ACE",
        "IGT~1619762",
        "WAG",
        "CMG.B",
        "GME.B~1326380",
        "IT.B",
        "MWA.B",
        "EXP.B",
        "WWAV.B",
        "CHFS~0YYB7ZV4",
        "PRIS.B",
        "FULL",
        "NETE~1499961",
        "LSXMA~1HLM8W28",
        "LSXMK~1HLMB6H5",
        "ELP~00BHMXD8",
        "FNFV",
        "MHLD",
        "BBU",
        "AXB",
        "IDT.C",
        "DSW",
        "ABV.C",
        "VTL",
        "ANFI",
    }
    assert not renamed & {r["symbol"] for r in _ROWS}

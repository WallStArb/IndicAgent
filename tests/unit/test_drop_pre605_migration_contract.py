"""Migration 650 contract: drop the stage 2 pre-reset record copies (todo 711 item 3; no database).

Reads the .sql text only, SQL line comments stripped. The tables are not hypertables, so no VACUUM
clause is owed (CLAUDE.md, compressed-hypertable column type changes).
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.unit._source_grep_helpers import read_source

_DIR = Path(__file__).resolve().parents[2] / "production" / "migrations"
_RAW = read_source("production", "migrations", "650_drop_universe_membership_pre605.sql")
_CODE = re.sub(r"--[^\n]*", "", _RAW)
_FLAT = re.sub(r"\s+", " ", _CODE)


def _number(path: Path) -> int:
    return int(path.name.split("_", 1)[0])


def test_the_number_is_unique_and_ordered_after_the_held_system_events_drop():
    mine = [p for p in _DIR.glob("650_*.sql")]
    assert len(mine) == 1
    held = [p for p in _DIR.glob("642_*.sql")]
    assert len(held) == 1 and _number(held[0]) < _number(mine[0])


def test_it_is_one_transaction():
    assert _CODE.strip().startswith("BEGIN;") and _CODE.rstrip().endswith("COMMIT;")
    assert _FLAT.count("BEGIN;") == 1 and _FLAT.count("COMMIT;") == 1


def test_it_aborts_unless_the_copies_hold_the_verified_dump_counts():
    """counts.txt of data/backups/stage2-membership-pre605-20261121 reads 858454|278|0|0."""
    check = _FLAT.index("IF (SELECT count(*) FROM universe_membership_pre605) <> 858454")
    assert "OR (SELECT count(*) FROM universe_membership_build_pre605) <> 278" in _FLAT
    assert "RAISE EXCEPTION" in _FLAT[check:]
    assert check < _FLAT.index("DROP TABLE")


def test_the_check_precedes_every_drop_and_only_the_two_copies_are_dropped():
    drops = re.findall(r"DROP TABLE (?:IF EXISTS )?(\w+)", _FLAT)
    assert drops == ["universe_membership_pre605", "universe_membership_build_pre605"]
    assert "CASCADE" not in _FLAT


def test_it_leaves_the_live_membership_alone():
    assert not re.search(r"\b(TRUNCATE|DELETE|UPDATE|ALTER)\b", _FLAT)


def test_both_copies_are_locked_before_they_are_counted():
    lock = _FLAT.index(
        "LOCK TABLE universe_membership_pre605, universe_membership_build_pre605 "
        "IN ACCESS EXCLUSIVE MODE;"
    )
    assert lock < _FLAT.index("SELECT count(*) FROM universe_membership_pre605")


def test_the_header_names_the_second_copy_and_the_restore_hazard():
    assert "/home/bg/backups/indicagent/stage2-membership-pre605-20261121" in _RAW
    assert "scratch database only" in _RAW

"""Source-level contract for migration 664: the segment disclosure APR keys (todo 747, Task 4).

One transaction seeds each alpha.research.segment.* key in config_schema, config_history and
config_state at version 1 with the same value, so the migration 632 guard (a state row is its
key's newest history row) holds at commit. Provenance and no learning target are in each
description. CI-clean: reads the file only.
"""

from __future__ import annotations

import re

from tests.unit._source_grep_helpers import read_source

_FILE = "664_segment_disclosure_apr.sql"
_SEEDS = {
    "alpha.research.segment.liquidity_window_sessions": ("60", "[conventional]"),
    "alpha.research.segment.idio_vol_window_sessions": ("60", "[conventional]"),
    "alpha.research.segment.min_names": ("30", "[initial_estimate]"),
    "alpha.research.segment.min_tested_sessions": ("60", "[initial_estimate]"),
}


# A statement runs to the next `;` outside a string literal ('' is an escaped quote).
_STATEMENT = re.compile(r"(?:[^;']|'(?:[^']|'')*')+")


def _statements() -> list[str]:
    sql = re.sub(r"--[^\n]*", "", read_source("production", "migrations", _FILE))
    return [" ".join(m.group(0).split()) for m in _STATEMENT.finditer(sql) if m.group(0).strip()]


def test_one_transaction_schema_then_history_then_state():
    statements = _statements()
    assert statements[0] == "BEGIN" and statements[-1] == "COMMIT"
    body = statements[1:-1]
    assert [s.split()[2] for s in body] == ["config_schema", "config_history", "config_state"]
    for statement in body:
        assert statement.startswith("INSERT INTO ")
        for key in _SEEDS:
            assert f"'{key}'" in statement


def test_each_key_is_an_int_with_its_value_and_provenance_and_no_learning_target():
    schema = _statements()[1]
    for key, (value, provenance) in _SEEDS.items():
        row = re.search(
            rf"\('{re.escape(key)}', 'int', '{value}', (\d+), (\d+), '((?:[^']|'')*)'", schema
        )
        assert row, key
        low, high, description = int(row.group(1)), int(row.group(2)), row.group(3)
        assert low <= int(value) <= high
        assert description.startswith(provenance) and "Not a learning target" in description


def test_state_is_the_newest_history_row_of_each_key():
    history, state = _statements()[2], _statements()[3]
    for key, (value, _) in _SEEDS.items():
        assert re.search(rf"'{re.escape(key)}', 1, '{value}', 'migration_664'", history), key
        assert f"('{key}', '{value}', 1)" in state

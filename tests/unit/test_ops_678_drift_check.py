"""The 678 drift check parses the migration's literal rows."""

from __future__ import annotations

from datetime import date

from scripts.ops.ops_678_drift_check import EXPECTED_ROWS, MIGRATION, parse_rows


def test_parses_a_row_line_and_ignores_others() -> None:
    text = "-- comment ('X', '2020-01-01', 'a', 'b')\n    ('AABA', '2019-10-02', 'massive', '2019-10-07T04:00:00Z', 8, '1', 'F', 'AABA'),\n)"
    assert parse_rows(text) == {"AABA": date(2019, 10, 2)}


def test_the_migration_file_yields_the_stated_row_count() -> None:
    assert len(parse_rows(MIGRATION.read_text())) == EXPECTED_ROWS

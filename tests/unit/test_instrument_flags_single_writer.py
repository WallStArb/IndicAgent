"""CI guard: one module updates the flags of an existing `instruments` row (todo 650).

A second writer would fight the derivation from membership and leave no `instrument_flag_change`
row. Any UPDATE of `instruments` in code is refused, so a column name built at run time cannot
hide one.
"""

from __future__ import annotations

import re
from pathlib import Path

from tests.unit._source_grep_helpers import find_pattern_references

_REPO_ROOT = Path(__file__).resolve().parents[2]
_UPDATE = re.compile(r"\bUPDATE\s+(?:ONLY\s+)?(?:public\.)?instruments\b", re.IGNORECASE)
_UPSERT = re.compile(r"INSERT INTO instruments\b[^;\x22]*?DO UPDATE", re.IGNORECASE | re.DOTALL)
_DIRS = ("src", "services", "scripts", "tools")


def test_only_the_flags_writer_updates_instruments():
    found = find_pattern_references(_REPO_ROOT, _DIRS, _UPDATE, ("*.py", "*.sh"))
    assert set(found) == {"services/instrument_flags_writer.py"}


def test_no_insert_overwrites_an_existing_row():
    files = [p for d in _DIRS for p in (_REPO_ROOT / d).rglob("*") if p.suffix in (".py", ".sh")]
    assert len(files) > 100
    assert [str(p) for p in files if _UPSERT.search(p.read_text())] == []


def test_the_pattern_catches_the_retired_scripts_statement():
    assert _UPDATE.search('"UPDATE instruments SET {col} = true "')
    assert _UPSERT.search(
        "INSERT INTO instruments (symbol) VALUES (1)\nON CONFLICT DO UPDATE SET x"
    )

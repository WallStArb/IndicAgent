"""Migration 667 (todo 754): the 32 diagnosed new-listing exceptions parse under the auditor's own
validator and the five stale entries are removed; the file runs in one transaction and is guarded.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from services.regime_coverage_auditor import parse_known_exceptions

_SQL = (
    Path(__file__).resolve().parents[2]
    / "production"
    / "migrations"
    / "667_regime_coverage_exceptions_754.sql"
).read_text()
_STALE = {"BIL", "EMLC", "ETHA", "IBIT", "VIXY"}


def _added() -> list[dict]:
    literals = set(re.findall(r"'(\[\{.*?\}\])'::jsonb", _SQL, flags=re.S))
    assert len(literals) == 1, "the 32 entries are one literal used by the guard and the update"
    return json.loads(literals.pop().replace("''", "'"))


def test_the_added_entries_parse_under_the_auditors_validator():
    parsed = parse_known_exceptions(_added())
    assert len(parsed) == 32
    assert {e.kind for e in parsed} == {"rebuild_pending"}
    assert all(e.expires is not None and e.clears_on for e in parsed)


def test_the_stale_entries_are_removed_and_not_added():
    assert not _STALE & {e["symbol"] for e in _added()}
    assert all(f"'{s}'" in _SQL for s in _STALE)


def test_runs_in_one_transaction_with_a_guard_and_a_noop_rerun():
    assert _SQL.count("BEGIN;") == 1 and _SQL.count("COMMIT;") == 1
    assert "migration_667" in _SQL and "RAISE EXCEPTION" in _SQL

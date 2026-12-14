"""Migration 681 (todo 754): the replacement list parses under the auditor's own validator, names no
known data defect, and the file is one guarded transaction.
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
    / "681_regime_coverage_exceptions_754.sql"
).read_text()


def _entries() -> list[dict]:
    (literal,) = re.findall(r"\$json\$(.*?)\$json\$", _SQL, flags=re.S)
    return json.loads(literal)


def test_the_list_parses_and_is_the_diagnosed_degenerate_fits():
    parsed = parse_known_exceptions(_entries())
    assert [e.symbol for e in parsed] == ["ARTV", "BTSG", "EU", "HUT", "MBX", "VIK", "VLTO", "VSTS"]
    assert all(e.expires is not None and e.clears_on for e in parsed)


def test_the_real_defects_are_not_excused():
    assert not {"KDP", "SW", "SSB"} & {e["symbol"] for e in _entries()}


def test_runs_in_one_transaction_with_a_guard_and_a_noop_rerun():
    assert _SQL.count("BEGIN;") == 1 and _SQL.count("COMMIT;") == 1
    assert "migration_681" in _SQL and "RAISE EXCEPTION" in _SQL

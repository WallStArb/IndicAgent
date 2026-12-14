"""Migration 677 contract: the slot_coverage end grace, partial-session share and end evidence
date keys (todo 770).

services/bar_reconciliation_audit.py reads the keys at init. Reads the .sql text only (no DB),
SQL line comments stripped.
"""

from __future__ import annotations

import re

from tests.unit._source_grep_helpers import read_source

_FILE = "677_bar_integrity_slot_coverage_end_and_tail_apr.sql"
_RAW = read_source("production", "migrations", _FILE)
_CODE = re.sub(r"--[^\n]*", "", _RAW)
_FLAT = re.sub(r"\s+", " ", _CODE)

_KEYS = (
    ("threshold.bar_integrity.intraday_end_grace_sessions", "int", "5"),
    ("threshold.bar_integrity.partial_session_share", "float", "0.25"),
    ("threshold.bar_integrity.intraday_end_evidence_before", "str", "2026-11-13"),
)


def test_migration_677_runs_in_one_transaction():
    assert _CODE.strip().startswith("BEGIN;")
    assert _CODE.rstrip().endswith("COMMIT;")


def test_keys_seeded_in_all_three_tables_with_provenance_and_not_ml_targets():
    for key, value_type, value in _KEYS:
        assert f"('{key}', '{value_type}', '{value}'" in _FLAT, key
        description = _FLAT.split(f"('{key}', '{value_type}'")[1].split("'),")[0]
        assert (
            "[initial_estimate]" in description or "[rca_analysis]" in description
        ) and "Not an ML learning target" in description
        assert f"('{key}', '{value}', 1)" in _FLAT, key
        assert f"'{key}'" in _FLAT.split("INSERT INTO config_history")[1], key


def test_only_these_keys_are_seeded_and_the_seed_is_idempotent():
    seeded = set(re.findall(r"\('(threshold\.[a-z_.0-9]+|infra\.[a-z_.0-9]+)', '", _FLAT))
    assert seeded == {key for key, *_ in _KEYS}
    assert _FLAT.count("ON CONFLICT (config_key) DO NOTHING") == 2
    assert "NOT EXISTS (SELECT 1 FROM config_history h" in _FLAT


def test_the_audit_reads_the_keys_and_the_seeds_equal_the_module_defaults():
    from services.bar_integrity_intraday import SlotCoveragePolicy

    source = read_source("services", "bar_reconciliation_audit.py")
    for key, *_ in _KEYS:
        assert f'"{key}"' in source, key
    policy = SlotCoveragePolicy()
    assert (policy.end_grace_sessions, policy.partial_session_share) == (5, 0.25)
    assert policy.end_evidence_before.isoformat() == "2026-11-13"

"""Migration 700 contract: the two D7 thresholds of the deleted IBKR checks are retired (todo 650).

Reads the .sql text only (no DB), SQL line comments stripped.
"""

from __future__ import annotations

import re

from tests.unit._source_grep_helpers import read_source

_CODE = re.sub(
    r"--[^\n]*", "", read_source("production", "migrations", "700_retire_dead_feed_audit_keys.sql")
)
_KEYS = {
    "threshold.bar_reconciliation.adjusted_ratio_step_rel",
    "threshold.bar_reconciliation.venue_close_tolerance_rel",
}


def test_state_and_schema_go_in_one_transaction_and_history_stays():
    assert _CODE.strip().startswith("BEGIN;") and _CODE.rstrip().endswith("COMMIT;")
    assert re.findall(r"DELETE FROM (\w+)", _CODE) == ["config_state", "config_schema"]


def test_each_delete_names_exactly_the_two_keys():
    for statement in _CODE.split("DELETE FROM")[1:]:
        assert set(re.findall(r"'([^']+)'", statement)) == _KEYS


def test_the_audit_no_longer_reads_them():
    source = read_source("services", "bar_reconciliation_audit.py")
    for key in _KEYS:
        assert key.rsplit(".", 1)[1] not in source, key

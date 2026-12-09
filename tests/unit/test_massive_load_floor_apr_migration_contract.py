"""Migration 654 contract: the Massive loader's throughput floor is two APR keys (todo 741).

Reads the .sql text only (no DB), SQL line comments stripped. The loader that reads the keys is
wip/loader-throughput-floor (4b972300d); its defaults must equal these seeds.
"""

from __future__ import annotations

import re

from tests.unit._source_grep_helpers import read_source

_RAW = read_source("production", "migrations", "654_massive_load_throughput_floor_apr.sql")
_CODE = re.sub(r"--[^\n]*", "", _RAW)
_FLAT = re.sub(r"\(\s+", "(", re.sub(r"\s+\)", ")", re.sub(r"\s+", " ", _CODE)))
_KEYS = (
    ("infra.massive_load.min_bars_per_s", "1000"),
    ("infra.massive_load.floor_grace_s", "900"),
)


def test_floor_apr_migration_runs_in_one_transaction():
    assert _CODE.strip().startswith("BEGIN;")
    assert _CODE.rstrip().endswith("COMMIT;")


def test_each_key_is_seeded_in_schema_state_and_history_with_provenance():
    for key, default in _KEYS:
        assert f"('{key}', 'float', '{default}'" in _FLAT
        description = _FLAT.split(f"('{key}', 'float'")[1].split("')")[0]
        assert "[initial_estimate]" in description
        assert "Not an ML learning target" in description
        assert f"('{key}', '{default}', 1)" in _FLAT
    assert "changed_by" in _FLAT and "'migration:654'" in _FLAT
    # history is written from the state rows (the migration 632 guard: a current value needs its row)
    assert "FROM config_state s" in _FLAT and "h.version = s.version" in _FLAT


def test_every_insert_is_idempotent():
    assert _FLAT.count("ON CONFLICT (config_key) DO NOTHING") == 2
    assert "NOT EXISTS" in _FLAT

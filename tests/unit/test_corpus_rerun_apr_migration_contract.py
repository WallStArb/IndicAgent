"""Migration 579 contract: the corpus rerun's APR seeds (plan 186-32 Task 1).

Reads the .sql text only (no DB), SQL line comments stripped, plus the one loader every rerun step
shares (services/corpus_rerun_apr.py).
"""

from __future__ import annotations

import json
import math
import re
from datetime import UTC, datetime

import numpy as np
import pytest

from services.backfill_feature_factory import _spool_line
from services.corpus_rerun_apr import (
    HELD_NAME_YEARS_KEY,
    HELD_NAMES_KEY,
    CorpusRerunApr,
    HeldName,
    HeldNameYear,
    load_corpus_rerun_apr,
    load_held_name_years,
    load_held_names,
)
from src.config.config_schema import decode_value
from src.config.config_service import ConfigService
from src.intelligence.features.feature_vector_persistence import (
    feature_vector_row_values,
    feature_vectors_numeric_columns,
)
from tests.unit._source_grep_helpers import read_source

_FILE = "579_corpus_rerun_apr.sql"
_RAW = read_source("production", "migrations", _FILE)
_CODE = re.sub(r"--[^\n]*", "", _RAW)
_FLAT = re.sub(r"\s+", " ", _CODE)

_TIMERS = (
    '["indicagent-ibkr-history-fetcher.timer", "indicagent-alpaca-nightly.timer", '
    '"indicagent-bar-derivation-daily.timer", "indicagent-bar-derivation-grid.timer"]'
)
_KEYS = (
    ("infra.corpus_rerun.max_disk_fraction", "float", "0.70", "[user_preference, lead 2026-11-05]"),
    ("infra.corpus_rerun.disk_reserve_bytes", "int", "50000000000", "[user_preference]"),
    ("infra.corpus_rerun.bytes_per_row_uncompressed", "int", "1379", "[rca_analysis]"),
    ("infra.corpus_rerun.compression_ratio", "float", "6.0", "[rca_analysis]"),
    ("infra.corpus_rerun.stored_bytes_per_spool_byte", "float", "0.37", "[initial_estimate]"),
    (
        "infra.corpus_rerun.data_gate.max_missing_session_fraction",
        "float",
        "0.01",
        "[initial_estimate]",
    ),
    (
        "infra.corpus_rerun.data_gate.max_missing_1d_session_fraction",
        "float",
        "0.01",
        "[initial_estimate]",
    ),
    ("infra.corpus_rerun.data_gate.min_session_bar_fraction", "float", "0.9", "[initial_estimate]"),
    ("infra.corpus_rerun.blocking_timers", "str", _TIMERS, "[user_preference]"),
)


def test_migration_579_runs_in_one_transaction():
    assert _CODE.strip().startswith("BEGIN;")
    assert _CODE.rstrip().endswith("COMMIT;")


def test_every_key_seeded_with_its_value_type_provenance_and_state():
    for key, value_type, value, provenance in _KEYS:
        assert f"('{key}', '{value_type}', '{value}'" in _FLAT, key
        description = _FLAT.split(f"('{key}', '{value_type}'")[1].split("'),")[0]
        assert provenance in description, key
        assert "Not an ML learning target" in description, key
        assert f"('{key}', '{value}', 1)" in _FLAT, key


def test_only_the_rerun_keys_are_seeded():
    seeded = set(re.findall(r"\('(infra\.[a-z_.0-9]+)', '", _FLAT))
    assert seeded == {key for key, *_ in _KEYS}


def test_rerun_seed_is_idempotent_and_history_written_once():
    assert _FLAT.count("ON CONFLICT (config_key) DO NOTHING") == 2
    assert "'migration_579'" in _FLAT
    assert "NOT EXISTS (SELECT 1 FROM config_history h" in _FLAT


def test_blocking_timers_seed_is_a_json_list_of_timer_units():
    timers = json.loads(_TIMERS)
    assert timers and all(t.startswith("indicagent-") and t.endswith(".timer") for t in timers)


def test_spool_ratio_seed_is_the_pilot_row_bytes_over_one_spool_row_rounded_up():
    """1379 stored bytes per row over the spool bytes of one fully populated row, rounded up to
    two decimals (the guard takes the larger of the seed and every measured ratio)."""
    n = len(feature_vectors_numeric_columns())
    values = np.random.default_rng(0).standard_normal(n).astype(np.float32).tolist()
    row = feature_vector_row_values(
        "SPY", "5m", datetime(2024, 1, 2, 14, 30, tzinfo=UTC), "bull", "low", values
    )
    spool_bytes = len(_spool_line(row).encode())
    assert math.ceil(1379 / spool_bytes * 100) / 100 == 0.37


def test_loader_reads_every_key_and_refuses_an_unseeded_one():
    cfg = ConfigService(database_url="")
    for key, value_type, value, _ in _KEYS:
        cfg._cache[key] = decode_value(value, value_type)
    cfg._cache["infra.corpus_rerun.max_null_fraction"] = 0.05  # migration 582
    apr = load_corpus_rerun_apr(cfg)
    assert apr == CorpusRerunApr(
        max_disk_fraction=0.70,
        disk_reserve_bytes=50_000_000_000,
        bytes_per_row_uncompressed=1379,
        compression_ratio=6.0,
        stored_bytes_per_spool_byte=0.37,
        max_missing_session_fraction=0.01,
        max_missing_1d_session_fraction=0.01,
        min_session_bar_fraction=0.9,
        blocking_timers=tuple(json.loads(_TIMERS)),
        max_null_fraction=0.05,
    )
    del cfg._cache["infra.corpus_rerun.compression_ratio"]
    with pytest.raises(KeyError, match="compression_ratio"):
        load_corpus_rerun_apr(cfg)


def test_migration_582_seeds_the_null_share_gate_once():
    code = re.sub(
        r"--[^\n]*",
        "",
        read_source("production", "migrations", "582_corpus_rerun_max_null_fraction.sql"),
    )
    flat = " ".join(code.split())
    assert "('infra.corpus_rerun.max_null_fraction', 'float', '0.05', 0, 1," in flat
    assert "[conventional]" in flat and "Not an ML learning target" in flat
    assert "('infra.corpus_rerun.max_null_fraction', '0.05', 1)" in flat
    assert flat.count("ON CONFLICT (config_key) DO NOTHING") == 2 and "'migration_582'" in flat


_HELD_FLAT = " ".join(
    re.sub(
        r"--[^\n]*",
        "",
        read_source("production", "migrations", "607_corpus_rerun_held_name_years.sql"),
    ).split()
)


def _seeded_held_json() -> str:
    seed = _HELD_FLAT.split(f"('{HELD_NAME_YEARS_KEY}', 'json', '", 1)[1]
    return seed.split("', NULL, NULL,", 1)[0]


def test_migration_607_seeds_the_held_list_once_as_json_with_provenance():
    assert HELD_NAME_YEARS_KEY == "infra.corpus_rerun.data_gate.held_name_years"
    assert _HELD_FLAT.startswith("BEGIN;") and _HELD_FLAT.rstrip().endswith("COMMIT;")
    assert _HELD_FLAT.count("ON CONFLICT (config_key) DO NOTHING") == 2
    assert "'migration_607'" in _HELD_FLAT
    assert "NOT EXISTS (SELECT 1 FROM config_history h" in _HELD_FLAT
    description = _HELD_FLAT.split("NULL, NULL, '", 1)[1].split("')", 1)[0]
    assert "[user_preference]" in description and "Not an ML learning target" in description
    assert "2026-11-21b" in description
    assert _seeded_held_json() in _HELD_FLAT.split("INSERT INTO config_state")[1]


def test_the_seeded_held_list_is_the_two_powi_years_with_evidence():
    held = load_held_name_years(_seeded_held_json())
    assert [(h.symbol, h.year) for h in held] == [("POWI", 2006), ("POWI", 2007)]
    assert all("Massive" in h.evidence for h in held)


def test_held_list_is_pinned_in_the_run_apr_keys():
    from services.corpus_rerun import pinned_apr_keys
    from services.corpus_rerun_apr import APR_KEYS

    assert HELD_NAME_YEARS_KEY in APR_KEYS and HELD_NAME_YEARS_KEY in pinned_apr_keys([])


def test_held_list_loader_accepts_text_or_a_parsed_list_and_refuses_a_bad_entry():
    entry = {"symbol": "X", "year": 2006, "evidence": "why"}
    assert load_held_name_years(json.dumps([entry])) == (HeldNameYear("X", 2006, "why"),)
    assert load_held_name_years([entry]) == (HeldNameYear("X", 2006, "why"),)
    assert load_held_name_years("[]") == ()
    for bad in (
        [{"symbol": "X", "year": "2006", "evidence": "why"}],
        [{"symbol": "X", "year": True, "evidence": "why"}],
        [{"symbol": "X"}],
        {},
    ):
        with pytest.raises(ValueError, match="held_name_years"):
            load_held_name_years(bad)


def test_an_unseeded_held_list_loads_empty_the_strict_side():
    cfg = ConfigService(database_url="")
    for key, value_type, value, _ in _KEYS:
        cfg._cache[key] = decode_value(value, value_type)
    cfg._cache["infra.corpus_rerun.max_null_fraction"] = 0.05
    assert load_corpus_rerun_apr(cfg).held_name_years == ()
    cfg._cache[HELD_NAME_YEARS_KEY] = decode_value(_seeded_held_json(), "json")
    assert len(load_corpus_rerun_apr(cfg).held_name_years) == 2


_HOLDS_610 = " ".join(
    re.sub(
        r"--[^\n]*",
        "",
        read_source("production", "migrations", "610_corpus_rerun_data_gate_holds.sql"),
    ).split()
)


def _json_after(marker: str) -> str:
    return _HOLDS_610.split(marker, 1)[1].split("'", 1)[0]


def test_migration_610_extends_the_held_years_to_23_and_seeds_the_held_names():
    assert _HOLDS_610.startswith("BEGIN;") and _HOLDS_610.rstrip().endswith("COMMIT;")
    years = load_held_name_years(_json_after("SET config_value = '"))
    assert len(years) == 23 and len({(h.symbol, h.year) for h in years}) == 23
    assert [(h.symbol, h.year) for h in years[:2]] == [("POWI", 2006), ("POWI", 2007)]
    assert all(h.evidence for h in years)
    assert "AND version = 1" in _HOLDS_610 and "version = 2" in _HOLDS_610
    assert _HOLDS_610.count("'migration_610'") == 4
    names = load_held_names(_json_after(f"('{HELD_NAMES_KEY}', 'json', '"))
    assert [h.symbol for h in names] == [
        "ACQR",
        "CEP",
        "DKA",
        "ENGN",
        "GGOV",
        "KWT",
        "PACQ~1726293",
        "PRE",
        "RRF",
        "STNL",
        "WTRE",
    ]
    assert "[user_preference]" in _HOLDS_610 and "2026-11-21g" in _HOLDS_610
    assert _HOLDS_610.count("ON CONFLICT (config_key) DO NOTHING") == 2


def test_held_names_are_pinned_and_the_loader_refuses_a_bad_entry():
    from services.corpus_rerun import pinned_apr_keys
    from services.corpus_rerun_apr import APR_KEYS

    assert HELD_NAMES_KEY == "infra.corpus_rerun.data_gate.held_names"
    assert HELD_NAMES_KEY in APR_KEYS and HELD_NAMES_KEY in pinned_apr_keys([])
    assert load_held_names("[]") == ()
    assert load_held_names([{"symbol": "X", "evidence": "why"}]) == (HeldName("X", "why"),)
    for bad in ([{"symbol": "X"}], [{"symbol": "X", "evidence": ""}], {}):
        with pytest.raises(ValueError, match="held_names"):
            load_held_names(bad)

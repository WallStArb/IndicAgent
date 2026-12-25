"""Migration 702 contract: the append-only record of a whole vendor load (todo 650).

Reads the .sql text only (no DB), SQL line comments stripped.
"""

from __future__ import annotations

import re

from tests.unit._source_grep_helpers import read_source

_CODE = re.sub(r"--[^\n]*", "", read_source("production", "migrations", "702_ohlcv_feed_load.sql"))
_FLAT = re.sub(r"\s+", " ", _CODE)


def test_a_record_names_its_day_files_and_its_unresolved_names():
    assert _CODE.strip().startswith("BEGIN;") and _CODE.rstrip().endswith("COMMIT;")
    assert "file_days date[] NOT NULL CHECK (cardinality(file_days) > 0)" in _FLAT
    assert "unresolved jsonb NOT NULL CHECK (jsonb_typeof(unresolved) = 'object')" in _FLAT
    assert "CHECK (month = date_trunc('month', month)::date)" in _FLAT


def test_records_are_append_only_and_the_newest_one_of_a_month_is_current():
    assert "BEFORE UPDATE OR DELETE ON ohlcv_feed_load" in _FLAT
    assert "BEFORE TRUNCATE ON ohlcv_feed_load" in _FLAT
    view = _FLAT.split("VIEW ohlcv_feed_load_current AS")[1].split(";")[0]
    assert "DISTINCT ON (vendor, timeframe, month)" in view
    assert "ORDER BY vendor, timeframe, month, recorded_at DESC" in view

"""The segment disclosure's APR keys and its record block (todo 747, Task 4).

The four alpha.research.segment.* keys are read by the caller and handed in as a SegmentConfig
(no default in src/: a missing key refuses); the record block keeps each table's scalars and the
series each t is of, never the per-session arrays, and goes through evidence_record JSON-clean.
Synthetic arrays only.
"""

import dataclasses
import json

import numpy as np
import pytest

from src.intelligence.research.evidence import evidence_record, segments_of
from src.intelligence.research.segments import (
    SEGMENT_KEYS,
    HacRule,
    SegmentConfig,
    SegmentRow,
    overlap_matrix,
    segment_table,
    segments_record,
)
from src.intelligence.research.spec import CostSpec
from src.intelligence.research.timing import TimingResult
from src.intelligence.statistics.hac import HacTestResult
from tests.unit._apr_value_types import migration_value_types

_APR = {
    "alpha.research.segment.liquidity_window_sessions": 60,
    "alpha.research.segment.idio_vol_window_sessions": 60,
    "alpha.research.segment.min_names": 30,
    "alpha.research.segment.min_tested_sessions": 60,
}


def test_keys_are_the_four_the_migration_seeds_as_int():
    assert set(SEGMENT_KEYS.values()) == set(_APR)
    types = migration_value_types()
    assert {key: types.get(key) for key in _APR} == dict.fromkeys(_APR, "int")


def test_config_reads_every_key_from_the_apr_mapping():
    config = SegmentConfig.from_apr(_APR | {"unrelated.key": 1})
    assert config == SegmentConfig(
        liquidity_window_sessions=60,
        idio_vol_window_sessions=60,
        min_names=30,
        min_tested_sessions=60,
    )


@pytest.mark.parametrize("key", sorted(_APR))
def test_a_missing_or_null_key_refuses(key):
    with pytest.raises(KeyError, match=key):
        SegmentConfig.from_apr({k: v for k, v in _APR.items() if k != key})
    with pytest.raises(KeyError, match=key):
        SegmentConfig.from_apr(_APR | {key: None})


@pytest.mark.parametrize("value", [0, -1, 2.5, True, "60"])
def test_a_value_that_is_not_a_positive_int_refuses(value):
    with pytest.raises(ValueError):
        SegmentConfig.from_apr(_APR | {"alpha.research.segment.min_names": value})


def _tables():
    rng = np.random.default_rng(3)
    s_n, m = 120, 12
    weights = rng.normal(size=(s_n, m))
    fwd = rng.normal(0, 0.01, (s_n, m))
    has = np.ones(s_n, dtype=bool)
    trade = np.ones(s_n, dtype=bool)
    labels = rng.integers(-1, 3, (s_n, m)).astype(np.int8)
    table = segment_table(
        weights,
        fwd,
        has,
        trade,
        labels,
        axis="liquidity",
        rule=HacRule("timing"),
        bars_per_session=1,
        warmup_sessions=5,
        memory_sessions=5,
        min_tested_sessions=1000,  # every t is None: the block must still serialize
        min_history_sessions=20,
    )
    return table, overlap_matrix(labels, labels[:, ::-1])


def test_the_record_block_keeps_scalars_and_the_series_name_not_the_arrays():
    table, overlap = _tables()
    block = segments_record(SegmentConfig.from_apr(_APR), [table], overlap)
    assert block["config"] == {
        "liquidity_window_sessions": 60,
        "idio_vol_window_sessions": 60,
        "min_names": 30,
        "min_tested_sessions": 60,
    }
    (axis,) = block["axes"]
    assert axis["axis"] == "liquidity" and axis["series"] == "timing"
    assert axis["tested_sessions"] == table.tested_sessions
    assert [row["label"] for row in axis["rows"]] == [0, 1, 2, -1]
    assert {"series", "influence"}.isdisjoint(axis["rows"][0])
    assert all(row["t"] is None for row in axis["rows"])
    assert block["overlap"]["labels"] == [0, 1, 2, -1]
    assert np.asarray(block["overlap"]["shares"]).shape == (4, 4)


def test_the_block_goes_through_the_evidence_record_json_clean():
    table, overlap = _tables()
    block = segments_record(SegmentConfig.from_apr(_APR), [table], overlap)
    timing = TimingResult(HacTestResult(0.001, 0.0004, 2.5, 0.006, 8, 3000), 0.9, 252, 40, 60)
    rec = evidence_record(
        timing,
        None,
        kind="evidence",
        subject="s",
        n_shifts=0,
        power=None,
        static_sizes={},
        coverage={},
        turnover=1.0,
        costs=CostSpec(bps_low=1.0, bps_high=5.0),
        hashes={},
        guards={},
        sub_periods=(),
        segments=block,
    )
    text = json.dumps(rec, allow_nan=False)
    assert segments_of(json.loads(text))["axes"][0]["axis"] == "liquidity"


def test_an_axis_appears_once():
    table, overlap = _tables()
    with pytest.raises(ValueError, match="liquidity"):
        segments_record(SegmentConfig.from_apr(_APR), [table, table], overlap)


def test_a_row_record_holds_every_field_but_the_arrays():
    table, _ = _tables()
    fields = {f.name for f in dataclasses.fields(SegmentRow)} - {"series", "influence"}
    assert set(table.rows[0].as_record()) == fields

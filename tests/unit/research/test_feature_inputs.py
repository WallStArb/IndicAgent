"""S0's pure feature-read decisions (184-04, todo 435): each refusal names its rule id."""

from __future__ import annotations

import dataclasses
import json
import typing
from datetime import UTC, datetime, timedelta

import numpy as np
import pytest

from src.intelligence.features.contract.registry import default_registry, feature_memory_bars
from src.intelligence.features.feature_factory_config import FeatureFactoryConfig
from src.intelligence.features.kernels._hmm import HmmConfig
from src.intelligence.research import feature_inputs as fi
from src.intelligence.research import store
from src.intelligence.research.feature_inputs import FeatureInputRefused

REG = default_registry()
T0 = datetime(2024, 1, 1, tzinfo=UTC)
T1 = datetime(2024, 7, 1, tzinfo=UTC)
T2 = datetime(2025, 1, 1, tzinfo=UTC)
PLAIN = next(c for c in REG.feature_columns() if not REG.is_path_dependent(c))
PATH_DEP = next(
    c for c in REG.feature_columns() if REG.is_path_dependent(c) and not REG.is_anchored_member(c)
)
ANCHORED = "va_position"


# ---------------------------------------------------------------------------
# fixtures: a real config from a complete value set, never defaults
# ---------------------------------------------------------------------------


def _fixture_value(hint: object, i: int) -> object:
    if hint is int:
        return 7 + i
    if hint is float:
        return 0.25 + i / 64
    if hint is str:
        return "diag"
    raise AssertionError(f"no fixture value for {hint}")


def _hmm() -> HmmConfig:
    hints = typing.get_type_hints(HmmConfig)
    values = {
        f.metadata["apr_key"]: _fixture_value(hints[f.name], i)
        for i, f in enumerate(dataclasses.fields(HmmConfig))
    }
    return HmmConfig.from_values(lambda key, default: values.get(key, default))


def _real_config(*, hmm: bool = True) -> FeatureFactoryConfig:
    hints = typing.get_type_hints(FeatureFactoryConfig)
    values: dict[str, object] = {}
    for i, f in enumerate(dataclasses.fields(FeatureFactoryConfig)):
        if f.name == "hmm":
            continue
        if f.default is dataclasses.MISSING and f.default_factory is dataclasses.MISSING:
            values[f.name] = _fixture_value(hints[f.name], i)
    return FeatureFactoryConfig(**values, hmm=_hmm() if hmm else None)


def _as_stored(config: FeatureFactoryConfig) -> dict:
    """asdict as the database returns jsonb: through JSON."""
    return json.loads(json.dumps(dataclasses.asdict(config)))


SNAP = _as_stored(_real_config())
SNAP_HASH = fi.config_projection_hash(fi.config_projection(SNAP))


def _batch(
    key: str = "b1",
    *,
    symbols: tuple[str, ...] = ("AAA", "BBB"),
    start: datetime = T0,
    end: datetime = T2,
    code_key: str = "c" * 40,
    snapshot: dict | None = None,
    status: str = "completed",
    writer: str = fi.REBUILD_WRITER,
    target_table: str = fi.FEATURE_TABLE,
) -> dict:
    return {
        "batch_key": key,
        "writer": writer,
        "target_table": target_table,
        "tf": "1d",
        "range_start": start,
        "range_end": end,
        "symbols": list(symbols),
        "code_key": code_key,
        "apr_hash": "apr-" + key,
        "apr_snapshot": SNAP if snapshot is None else snapshot,
        "input_digest": "dig-" + key,
        "generation": 1,
        "status": status,
    }


def _pin(batches, *, pin: str = SNAP_HASH, symbols=("AAA", "BBB"), start=T0, end=T2) -> dict:
    return fi.provenance_pin(
        batches,
        symbols=list(symbols),
        span_start=start,
        span_end=end,
        pinned_config_projection_hash=pin,
    )


# ---------------------------------------------------------------------------
# columns and SQL (B1e)
# ---------------------------------------------------------------------------


def test_columns_unknown_refuses():
    with pytest.raises(FeatureInputRefused, match="B1e"):
        fi.check_columns(["not_a_feature"], REG, "1d")


def test_columns_quote_refuses_before_sql():
    with pytest.raises(FeatureInputRefused, match="B1e"):
        fi.feature_select_sql([PLAIN + '"; DROP TABLE x; --'], REG, tf="1d")


def test_columns_select_sql_text():
    a, b = sorted(REG.applicable_outputs("1d"))[:2]
    sql = fi.feature_select_sql([a, b], REG, tf="1d")
    for part in (f'"{a}"', f'"{b}"', "symbol", "bar_ts", "ORDER BY bar_ts, symbol"):
        assert part in sql
    for n in range(1, 5):
        assert f"${n}" in sql
    assert "*" not in sql


def test_columns_not_applicable_on_tf_refused_with_rule_id():
    column = next(c for c in REG.feature_columns() if c in REG.not_applicable_outputs("1d"))
    with pytest.raises(FeatureInputRefused, match="B1e") as error:
        fi.check_columns([column], REG, "1d")
    assert column in str(error.value) and "1d" in str(error.value)
    other = next(tf for tf in ("5m", "15m", "1h") if column not in REG.not_applicable_outputs(tf))
    assert fi.check_columns([column], REG, other) == (column,)


def test_columns_retired_column_refused():
    kept = REG.feature_columns()[0]
    with pytest.raises(FeatureInputRefused, match="B1e"):
        fi.check_columns(["retired_column_xyz", kept], REG, "1h")


def test_columns_read_registry_at_call_time():
    class Fake:
        def __init__(self, cols):
            self.cols = cols

        def feature_columns(self):
            return self.cols

        def not_applicable_outputs(self, tf):
            return frozenset()

    assert fi.check_columns(["x"], Fake(("x",)), "1d") == ("x",)
    with pytest.raises(FeatureInputRefused, match="B1e"):
        fi.check_columns(["x"], Fake(("y",)), "1d")


def test_columns_kernel_only_column_in_registry_accepted():
    # a column present in the registry is accepted whatever the live table holds (the table swap
    # is 186-27; real reads wait for it)
    v2 = next(c for c in REG.applicable_outputs("1d") if c not in {PLAIN})
    assert fi.check_columns([v2], REG, "1d") == (v2,)


# ---------------------------------------------------------------------------
# scatter (B1e)
# ---------------------------------------------------------------------------

GRID_TS = np.array(
    [np.datetime64("2024-01-02T21:00", "ns"), np.datetime64("2024-01-03T21:00", "ns")]
)
DAY0 = datetime(2024, 1, 2, 21, tzinfo=UTC)
DAY1 = datetime(2024, 1, 3, 21, tzinfo=UTC)


def test_scatter_exact_match_float32():
    rows = [("AAA", DAY0, 1.5, None), ("BBB", DAY1, 2.5, 3.0)]
    arrays, unmatched = fi.scatter_rows(rows, GRID_TS, ["AAA", "BBB"], ["x", "y"])
    assert unmatched == 0
    assert arrays["x"].dtype == np.float32
    assert arrays["x"][0, 0] == np.float32(1.5) and arrays["x"][1, 1] == np.float32(2.5)
    assert np.isnan(arrays["x"][0, 1]) and np.isnan(arrays["x"][1, 0])
    assert np.isnan(arrays["y"][0, 0]) and arrays["y"][1, 1] == np.float32(3.0)
    present = fi.present_mask(rows, GRID_TS, ["AAA", "BBB"])
    assert present.tolist() == [[True, False], [False, True]]


def test_scatter_duplicate_raises():
    rows = [("AAA", DAY0, 1.0), ("AAA", DAY0, 2.0)]
    with pytest.raises(FeatureInputRefused, match="duplicate"):
        fi.scatter_rows(rows, GRID_TS, ["AAA"], ["x"])


def test_scatter_unmatched_counted():
    off_grid = DAY0 + timedelta(minutes=1)
    rows = [("AAA", DAY0, 1.0), ("AAA", off_grid, 2.0), ("ZZZ", DAY1, 3.0)]
    arrays, unmatched = fi.scatter_rows(rows, GRID_TS, ["AAA"], ["x"])
    assert unmatched == 2
    assert int(np.isfinite(arrays["x"]).sum()) == 1


# ---------------------------------------------------------------------------
# provenance pin (B1f)
# ---------------------------------------------------------------------------


def test_provenance_uncovered_symbol_refuses():
    with pytest.raises(FeatureInputRefused, match="B1f"):
        _pin([_batch(symbols=("AAA",))])


def test_provenance_gap_in_union_refuses():
    batches = [_batch("b1", end=T1), _batch("b2", start=T1 + timedelta(days=1))]
    with pytest.raises(FeatureInputRefused, match="no completed provenance"):
        _pin(batches)


def test_provenance_union_of_ranges_covers():
    block = _pin([_batch("b2", start=T1), _batch("b1", end=T1)])
    assert block["batch_keys"] == ["b1", "b2"]


def test_provenance_superseded_does_not_cover():
    batches = [_batch("b1", end=T1), _batch("b2", start=T1, status="superseded")]
    with pytest.raises(FeatureInputRefused, match="B1f"):
        _pin(batches)


def test_provenance_hash_pin_mismatch_names_both():
    wrong = "0" * 64
    with pytest.raises(FeatureInputRefused, match="B1f") as caught:
        _pin([_batch()], pin=wrong)
    assert wrong in str(caught.value) and SNAP_HASH in str(caught.value)


def test_provenance_unpinned_field_disagreement_refuses():
    """Two batches agree on every window a spec author would look at but differ on one other
    field; the pin equals one batch's projection hash and the read still refuses."""
    other = dict(SNAP)
    other["canary_rng_seed"] = SNAP["canary_rng_seed"] + 1
    batches = [_batch("b1", end=T1), _batch("b2", start=T1, snapshot=other)]
    with pytest.raises(FeatureInputRefused, match="canary_rng_seed") as caught:
        _pin(batches, pin=SNAP_HASH)
    assert "B1f" in str(caught.value)


def test_provenance_mixed_code_keys_refuse():
    batches = [_batch("b1", end=T1), _batch("b2", start=T1, code_key="d" * 40)]
    with pytest.raises(FeatureInputRefused, match="code keys"):
        _pin(batches)


def test_provenance_missing_config_field_refuses():
    partial = {k: v for k, v in SNAP.items() if k != "hma_period"}
    with pytest.raises(FeatureInputRefused, match="hma_period"):
        _pin([_batch(snapshot=partial)])


def test_provenance_passing_block():
    block = _pin([_batch("b2", start=T1), _batch("b1", end=T1)])
    assert block["batch_keys"] == ["b1", "b2"]
    assert block["code_key"] == "c" * 40
    assert block["apr_hashes"] == ["apr-b1", "apr-b2"]
    assert block["input_digests"] == {"b1": "dig-b1", "b2": "dig-b2"}
    assert block["projection"] == fi.config_projection(SNAP)
    assert block["projection_hash"] == SNAP_HASH
    json.dumps(block)  # JSON-able


def test_provenance_prefix_before_every_batch_covers_from_symbol_floors():
    """R19: a warmup prefix that starts before every batch passes; each symbol is covered from
    max(span start, its earliest covering batch start), and only later floors are recorded."""
    early = T0 - timedelta(days=3650)
    batches = [_batch("b1", symbols=("AAA",)), _batch("b2", symbols=("BBB",), start=T1)]
    block = _pin(batches, start=early)
    assert block["symbol_floors"] == {"AAA": T0.isoformat(), "BBB": T1.isoformat()}
    assert _pin([_batch()])["symbol_floors"] == {}  # floor at the span start: not recorded


def test_provenance_late_lister_covers_from_its_own_floor():
    """A 2012 batch start inside a 1999 span passes with coverage from 2012 (R19)."""
    start, end = datetime(1999, 5, 17, tzinfo=UTC), datetime(2026, 1, 1, tzinfo=UTC)
    y2003, y2012 = datetime(2003, 1, 1, tzinfo=UTC), datetime(2012, 1, 1, tzinfo=UTC)
    batches = [
        _batch("b03", symbols=("AAA",), start=y2003, end=end),
        _batch("b12", symbols=("BBB",), start=y2012, end=end),
    ]
    block = _pin(batches, start=start, end=end)
    assert block["symbol_floors"] == {"AAA": y2003.isoformat(), "BBB": y2012.isoformat()}


def test_provenance_symbol_without_batch_refuses_even_with_a_late_floor_rule():
    early = T0 - timedelta(days=3650)
    with pytest.raises(FeatureInputRefused, match="no completed provenance holds 1 symbols"):
        _pin([_batch(symbols=("AAA",))], start=early)


def test_provenance_gap_after_the_floor_and_short_end_refuse():
    early = T0 - timedelta(days=3650)
    gap = [_batch("b1", end=T1), _batch("b2", start=T1 + timedelta(days=1))]
    with pytest.raises(FeatureInputRefused, match="no completed provenance covers"):
        _pin(gap, start=early)
    with pytest.raises(FeatureInputRefused, match="no completed provenance covers"):
        _pin([_batch(end=T1)], start=early)


def test_rows_inside_provenance():
    floors = {"BBB": T1.isoformat()}
    fi.check_rows_inside_provenance([("BBB", T1, 1.0), ("AAA", T0, 1.0)], floors)
    fi.check_rows_inside_provenance([("BBB", np.datetime64("2024-07-01T00:00:00"), 1.0)], floors)
    with pytest.raises(FeatureInputRefused, match="precede their symbol's provenance") as caught:
        fi.check_rows_inside_provenance([("BBB", T1 - timedelta(days=1), 1.0)], floors)
    assert "B1f" in str(caught.value)


def test_provenance_snapshot_as_json_text():
    batch = _batch()
    batch["apr_snapshot"] = json.dumps(SNAP)
    assert _pin([batch])["projection_hash"] == SNAP_HASH


# ---------------------------------------------------------------------------
# the one config (B1f)
# ---------------------------------------------------------------------------


def test_config_from_block_and_memory():
    block = _pin([_batch()])
    config = fi.feature_config(block)
    assert isinstance(config, FeatureFactoryConfig)
    for name, value in block["projection"].items():
        got = getattr(config, name)
        got = dataclasses.asdict(got) if dataclasses.is_dataclass(got) else got
        assert got == value, name
    assert fi.column_memory_bars(PLAIN, config, REG) == feature_memory_bars(PLAIN, config, REG)


def test_config_tampered_block_refuses():
    block = _pin([_batch()])
    block["projection"] = dict(block["projection"], hma_period=999)
    with pytest.raises(FeatureInputRefused, match="B1f"):
        fi.feature_config(block)


def test_round_trip_real_config():
    cfg = _real_config()
    stored = _as_stored(cfg)
    block = _pin([_batch(snapshot=stored)], pin=fi.config_projection_hash(stored))
    rebuilt = fi.feature_config(block)
    assert rebuilt == cfg
    assert isinstance(rebuilt.hmm, HmmConfig)
    assert fi.config_projection_hash(dataclasses.asdict(rebuilt)) == block["projection_hash"]


def test_round_trip_hmm_none():
    cfg = _real_config(hmm=False)
    stored = _as_stored(cfg)
    block = _pin([_batch(snapshot=stored)], pin=fi.config_projection_hash(stored))
    rebuilt = fi.feature_config(block)
    assert rebuilt == cfg and rebuilt.hmm is None
    assert fi.config_projection_hash(dataclasses.asdict(rebuilt)) == block["projection_hash"]


@dataclasses.dataclass(frozen=True)
class _Inner:
    a: int
    b: tuple[int, ...]


@dataclasses.dataclass(frozen=True)
class _Outer:
    inner: _Inner
    pairs: tuple[tuple[int, int], ...]
    fixed: tuple[str, float]
    maybe: _Inner | None
    plain: dict


def test_round_trip_container_coercion():
    obj = _Outer(
        inner=_Inner(1, (2, 3)),
        pairs=((1, 2), (3, 4)),
        fixed=("x", 1.5),
        maybe=_Inner(4, ()),
        plain={"1h": 3},
    )
    stored = json.loads(json.dumps(dataclasses.asdict(obj)))
    assert fi._build(_Outer, stored) == obj


# ---------------------------------------------------------------------------
# warmup (B1g)
# ---------------------------------------------------------------------------


def test_warmup_mask_per_symbol_from_first_present_row():
    values = np.arange(12, dtype=np.float32).reshape(6, 2)
    present = np.ones((6, 2), dtype=bool)
    present[:2, 1] = False  # symbol 1 starts at row 2
    present[3, 0] = False  # a gap: not a present row
    values[~present] = np.nan
    out, counts = fi.warmup_mask(values, 2, present=present)
    assert np.isnan(out[[0, 1], 0]).all() and np.isfinite(out[2:3, 0]).all()
    assert np.isnan(out[[2, 3], 1]).all() and np.isfinite(out[4:, 1]).all()
    assert counts["masked_rows"] == 4 and counts["memory_bars"] == 2
    assert np.isfinite(values[0, 0])  # input not modified


def test_warmup_mask_idempotent():
    values = np.arange(20, dtype=np.float32).reshape(10, 2)
    present = np.ones_like(values, dtype=bool)
    once, _ = fi.warmup_mask(values, 3, present=present)
    twice, counts = fi.warmup_mask(once, 3, present=present)
    np.testing.assert_array_equal(once, twice)
    assert counts["masked_finite"] == 0


def test_warmup_mask_path_dependent_refuses():
    config = fi.feature_config(_pin([_batch()]))
    with pytest.raises(FeatureInputRefused, match="B1g"):
        fi.column_memory_bars(PATH_DEP, config, REG)
    with pytest.raises(FeatureInputRefused, match="B1g"):
        fi.refuse_path_dependent(PATH_DEP, REG)


def test_a_certified_anchored_column_is_admitted_with_its_declared_reach():
    config = fi.feature_config(_pin([_batch()]))
    assert REG.is_path_dependent(ANCHORED) and REG.is_anchored_member(ANCHORED)
    fi.refuse_path_dependent(ANCHORED, REG)
    assert fi.column_memory_bars(ANCHORED, config, REG, "5m") == REG.anchored_reach(
        ANCHORED, config, "5m"
    )


# ---------------------------------------------------------------------------
# coverage (B1h)
# ---------------------------------------------------------------------------


def _coverage_case():
    values = np.full((4, 4), np.nan, dtype=np.float32)
    values[:, 0] = 1.0
    values[:, 1] = 2.0
    values[2, 2] = 3.0
    present = np.ones_like(values, dtype=bool)
    present[:, 3] = False  # no rows: not in the denominator
    return values, present, ["A", "B", "C", "D"]


def test_coverage_records_block():
    values, present, symbols = _coverage_case()
    block = fi.coverage_check(values, symbols, present=present, feature="f", tf="1d", floor=0.9)
    assert block["symbol_coverage"] == 1.0 and block["floor"] == 0.9
    assert block["n_symbols_with_rows"] == 3


def test_coverage_below_floor_refuses():
    values, present, symbols = _coverage_case()
    values[2, 2] = np.nan
    with pytest.raises(FeatureInputRefused, match="B1h"):
        fi.coverage_check(values, symbols, present=present, feature="f", tf="1d", floor=0.9)


def test_coverage_no_rows_refuses():
    values = np.full((2, 1), np.nan, dtype=np.float32)
    present = np.zeros_like(values, dtype=bool)
    with pytest.raises(FeatureInputRefused, match="B1h"):
        fi.coverage_check(values, ["A"], present=present, feature="f", tf="1d", floor=0.5)


# ---------------------------------------------------------------------------
# HMM regime columns (B1j)
# ---------------------------------------------------------------------------

HMM_COL = next(c for c in REG.feature_columns() if REG.by_output(c).origin == "regime")


def test_hmm_column_refused_on_old_writer():
    batches = [_batch("b1"), _batch("b2", writer="feature-vector-writer")]
    with pytest.raises(FeatureInputRefused, match="B1j"):
        fi.refuse_regime_columns([HMM_COL], REG, batches)


def test_hmm_column_refused_on_wrong_target():
    # The pre-migration-570 name: its records are superseded history, never a covering batch.
    with pytest.raises(FeatureInputRefused, match="B1j"):
        fi.refuse_regime_columns([HMM_COL], REG, [_batch(target_table="feature_vectors_v2")])


def test_hmm_column_refused_without_batches():
    with pytest.raises(FeatureInputRefused, match="B1j"):
        fi.refuse_regime_columns([HMM_COL], REG, [])


def test_hmm_column_passes_on_rebuild():
    fi.refuse_regime_columns([HMM_COL, PLAIN], REG, [_batch("b1"), _batch("b2")])


def test_hmm_non_regime_columns_ignore_writer():
    fi.refuse_regime_columns([PLAIN], REG, [_batch(writer="feature-vector-writer")])


# ---------------------------------------------------------------------------
# intraday vendors (B1d)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("tf", ["15m", "1h"])
def test_vendor_intraday_non_derived_refuses(tf):
    with pytest.raises(FeatureInputRefused, match="B1d"):
        fi.check_intraday_vendors(tf, [("derived", "5m_grid"), ("ibkr", "trades")])


@pytest.mark.parametrize("tf", ["15m", "1h"])
def test_vendor_intraday_derived_passes(tf):
    assert fi.check_intraday_vendors(tf, [("derived", "5m_grid")] * 2) == [["derived", "5m_grid"]]


@pytest.mark.parametrize("tf", ["1d", "5m"])
def test_vendor_other_tfs_return_set(tf):
    pairs = [("ibkr", "trades"), ("alpaca", "sip"), ("ibkr", "trades")]
    assert fi.check_intraday_vendors(tf, pairs) == [["alpaca", "sip"], ["ibkr", "trades"]]


# ---------------------------------------------------------------------------
# content hash
# ---------------------------------------------------------------------------


def test_hash_feature_arrays_verify(tmp_path):
    name = fi.feature_array_name("1h", PLAIN)
    assert name == f"feature__1h__{PLAIN}"
    arrays = {name: np.arange(6, dtype=np.float32).reshape(3, 2)}
    path = store.write(tmp_path, "snap", arrays, {"k": 1})
    assert len(store.verify(path)) == 64
    raw = bytearray((path / f"{name}.npy").read_bytes())
    raw[-1] ^= 0xFF
    (path / f"{name}.npy").write_bytes(bytes(raw))
    with pytest.raises(ValueError, match="hash mismatch"):
        store.verify(path)

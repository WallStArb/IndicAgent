"""StepM battery driver (phase 187 plan 05): one cell end to end, and the size rule."""

import pytest

from scripts.research.stepm_null_battery import (
    _POOLED_TOLERANCE,
    cell_code_identity,
    cell_expectation,
    cell_result,
    pooled_rate,
    resolve_block_mean,
    simulate_stepm,
    summarize,
)
from src.intelligence.research.null_battery import scenarios


def test_one_null_simulation_runs_through_stepm():
    sc = scenarios()[0]
    name, hit, p = simulate_stepm(
        ("src.intelligence.research.null_battery", sc, 1, 50, 20.0, 0.05, "draw")
    )
    assert name == "gaussian" and isinstance(hit, bool) and 0.0 <= p <= 1.0


def test_size_rule_uses_the_bonferroni_binomial_quantile():
    ok = summarize("gaussian", [True] * 70 + [False] * 930, 0.05, frozenset())
    bad = summarize("gaussian", [True] * 80 + [False] * 920, 0.05, frozenset())
    assert ok["bound"] == 74
    diag = summarize(
        "hostile_stress", [True] * 80 + [False] * 920, 0.05, frozenset({"hostile_stress"})
    )
    assert ok["holds"] and not bad["holds"] and not diag["gating"]


def test_pooled_rate_counts_gating_cells_only():
    rows = [
        summarize("a", [True] * 50 + [False] * 950, 0.05, frozenset({"c"})),
        summarize("b", [True] * 70 + [False] * 930, 0.05, frozenset({"c"})),
        summarize("c", [True] * 900 + [False] * 100, 0.05, frozenset({"c"})),
    ]
    assert pooled_rate(rows) == 0.06
    assert _POOLED_TOLERANCE == 0.06


def test_the_block_mean_defaults_to_the_apr_and_a_flag_overrides_it():
    reads = []

    def read_apr():
        reads.append(1)
        return "126"

    assert resolve_block_mean(None, read_apr) == (126.0, "apr")
    assert resolve_block_mean(20.0, read_apr) == (20.0, "flag")
    assert reads == [1]  # an explicit flag never reads the database


def _expect(**over):
    base = {
        "schema": "stepm_null_cell_v1",
        "cell": "mix_gaussian",
        "k": 0,
        "n_cells": 2,
        "battery": "b",
        "studentize": "persistent_overlap_kappa",
        "seed_base": 25_000_000,
        "sims": 1000,
        "reps": 500,
        "block_mean": 126.0,
        "fwer": 0.05,
        "sessions": 4000,
        "stepm_sha256": "a" * 64,
        "scenario": {"name": "mix_gaussian"},
    }
    return {**base, **over}


def _compute(calls):
    def compute():
        calls.append(1)
        return {"cell": "mix_gaussian", "rate": 0.04}, [{"attempts": 3, "overlaps": [1, 2]}]

    return compute


def test_cell_result_without_a_cell_dir_just_computes():
    calls = []
    assert cell_result(None, _expect(), _compute(calls)) == (
        {"cell": "mix_gaussian", "rate": 0.04},
        [{"attempts": 3, "overlaps": [1, 2]}],
    )
    assert calls == [1]


def test_a_finished_cell_is_read_back_and_equals_the_fresh_result(tmp_path):
    calls = []
    fresh = cell_result(tmp_path, _expect(), _compute(calls))
    resumed = cell_result(tmp_path, _expect(), _compute(calls))
    assert resumed == fresh
    assert calls == [1]  # the second call computed nothing


@pytest.mark.parametrize(
    "change",
    [
        {"seed_base": 26_000_000},
        {"sims": 20},
        {"reps": 100},
        {"block_mean": 100.0},
        {"fwer": 0.01},
        {"sessions": 3000},
        {"studentize": "persistent"},
        {"stepm_sha256": "b" * 64},
        {"k": 1},
        {"scenario": {"name": "mix_gaussian", "extra": 1}},
    ],
)
def test_a_changed_seed_or_setting_refuses_a_finished_cell(tmp_path, change):
    cell_result(tmp_path, _expect(), _compute([]))
    calls = []
    with pytest.raises(SystemExit, match="fresh --cell-dir"):
        cell_result(tmp_path, _expect(**change), _compute(calls))
    assert calls == []


def test_a_tuple_in_the_scenario_still_matches_its_file(tmp_path):
    expect = _expect(scenario={"name": "mix_gaussian", "plain_horizons": (1, 5, 21, 63)})
    calls = []
    cell_result(tmp_path, expect, _compute(calls))
    cell_result(tmp_path, expect, _compute(calls))
    assert calls == [1]


def test_the_cell_expectation_carries_every_field_that_decides_a_cell():
    import argparse

    from src.intelligence.research.null_battery_persistent_h5_stepm import scenarios as persistent

    args = argparse.Namespace(
        battery="src.intelligence.research.null_battery_persistent_h5_stepm",
        studentize="persistent_overlap_kappa",
        seed_base=25_000_000,
        sims=1000,
        reps=500,
        block_mean=126.0,
        fwer=0.05,
        sessions=4000,
    )
    sc = persistent()[0]
    expect = cell_expectation(args, sc, 3, 20, "h" * 64, "c" * 64)
    assert set(expect) == {
        "schema", "cell", "k", "n_cells", "battery", "studentize", "seed_base", "sims", "reps",
        "block_mean", "fwer", "sessions", "stepm_sha256", "code_identity", "scenario",
    }  # fmt: skip
    assert expect["k"] == 3 and expect["seed_base"] == 25_000_000


def test_the_cell_code_identity_covers_the_battery_module():
    one = cell_code_identity("src.intelligence.research.null_battery_persistent_h5_stepm")
    other = cell_code_identity("src.intelligence.research.null_battery")
    assert len(one) == 64 and one != other

"""Key-group specs and declared-memory accessors of the VP/SR and SMC kernels (186-15 review)."""

from __future__ import annotations

import dataclasses
from types import SimpleNamespace

import numpy as np
import pytest

from src.intelligence.features.kernels import smc, vp_sr
from src.intelligence.features.kernels._primitives import (
    KeyGroup,
    none_mask_name,
    nullable_keys,
    row_dict_columns,
    row_dict_outputs,
    window_start,
)


def test_nullable_keys_are_the_fallback_none_entries():
    assert nullable_keys({"a": 0.0, "b": None, "c": None}) == {"b", "c"}


def test_group_outputs_are_exactly_the_columns_row_dict_columns_returns():
    group = KeyGroup.from_fallback({"a": 0.0, "b": None, "c": 1.0}, {"c": "_c"})
    columns = group.columns(3, lambda i: {"a": 1.0, "b": None, "c": 2.0})
    assert set(columns) == set(group.outputs) == {"a", "b", "_c", none_mask_name("b")}
    assert group.public_keys == ("a", "b")
    assert row_dict_outputs(group.keys, group.nullable, group.names) == group.outputs
    assert set(columns) == set(
        row_dict_columns(
            3, group.keys, group.nullable, lambda i: {"a": 1.0, "b": None, "c": 2.0}, group.names
        )
    )


def test_window_start_is_the_causal_lookback_window():
    assert [window_start(i, 3) for i in range(5)] == [0, 0, 0, 1, 2]


@pytest.mark.parametrize("kernel_name", [k.name for k in smc.KERNELS])
def test_smc_stateless_memory_reads_the_lookback_the_compute_reads(kernel_name):
    lookbacks = {
        "order_blocks": smc._OB_LOOKBACK,
        "fair_value_gaps": smc._FVG_LOOKBACK,
        "liquidity_sweeps": smc._SWEEP_LOOKBACK,
        "liquidity_pools": smc._POOL_LOOKBACK,
        "supply_demand_zones": smc._ZONE_LOOKBACK,
        "bos_choch": smc._BOS_LOOKBACK,
    }
    kernel = next(k for k in smc.KERNELS if k.name == kernel_name)
    config = SimpleNamespace(
        **{
            "smc_order_blocks_lookback": 11,
            "smc_fvg_lookback": 12,
            "smc_liquidity_sweeps_lookback": 13,
            "smc_liquidity_pools_lookback": 14,
            "smc_zones_lookback": 15,
            "smc_bos_choch_lookback": 16,
        }
    )
    assert kernel.memory(config) == lookbacks[kernel_name](config) - 1


def test_sr_memory_follows_the_default_lookback_the_compute_uses():
    kernel = next(k for k in vp_sr.KERNELS if k.name == "support_resistance")
    config = SimpleNamespace(sr_lookback_by_tf={"5m": 50}, sr_default_lookback=120)
    assert vp_sr._sr_lookback(config, "5m") == 50
    assert vp_sr._sr_lookback(config, "1h") == 120
    assert kernel.memory(config) == 120 - 1
    config = SimpleNamespace(sr_lookback_by_tf={"5m": 50}, sr_default_lookback=200)
    assert vp_sr._sr_lookback(config, "1h") == 200
    assert kernel.memory(config) == 199
    config = SimpleNamespace(sr_lookback_by_tf={"5m": 300}, sr_default_lookback=120)
    assert kernel.memory(config) == 299


def test_none_free_groups_stay_non_nullable():
    # every group that graduated to nullable did so key-by-key under D1 rule 2 (todo 584
    # 4b-2 group 4: object-absent outputs are None); the flags/counts/intermediates that
    # remain none-free are pinned exactly here
    assert smc.OB.nullable == frozenset(
        {
            "ob_bull_dist_atr",
            "ob_bear_dist_atr",
            "ob_strength",
            "breaker_dist_atr",
            "ob_mitigation_pct",
        }
    )
    assert smc.FVG.nullable == frozenset({"fvg_dist_atr", "fvg_size_atr"})
    assert smc.SWEEP.nullable == frozenset(
        {"sweep_strength", "reclaim_velocity", "bars_since_last_sweep"}
    )
    assert smc.POOL.nullable == frozenset({"bsl_dist_atr", "ssl_dist_atr"})
    assert smc.ZONE.nullable == frozenset(
        {
            "demand_dist_atr",
            "supply_dist_atr",
            "demand_freshness",
            "supply_freshness",
            "zone_friction_score",
        }
    )
    assert smc.BOS.nullable == frozenset(
        {"bos_strength", "choch_strength", "bars_since_last_shift"}
    )
    assert vp_sr.SR.nullable == frozenset(
        {
            "sr_support_dist",
            "sr_resist_dist",
            "resistance_strength",
            "support_strength",
            "resistance_age_bars",
            "support_age_bars",
        }
    )
    assert len(np.unique(vp_sr.SWING_STRUCTURE.keys)) == len(vp_sr.SWING_STRUCTURE.keys)


def test_sr_strength_cap_is_the_apr_cap_and_seeds_at_the_old_literal():
    """Todo 472: the cap on one pivot's volume weight is `feature.sr.strength_cap`, seeded at 2.0
    (the literal the kernel used), and the two lookback keys seed at their old values."""
    import numpy as np

    from src.intelligence.features.feature_factory_config import FeatureFactoryConfig

    defaults = {f.name: f.default for f in dataclasses.fields(FeatureFactoryConfig)}
    config = SimpleNamespace(
        sr_strength_cap=defaults["sr_strength_cap"],
        sr_default_lookback=defaults["sr_default_lookback"],
    )
    assert (config.sr_strength_cap, config.sr_default_lookback) == (2.0, 120)
    volume = np.array([10.0, 1.0, 1.0, 1.0])
    members = [(100.0, 0), (101.0, 1)]
    mean_volume = 1.0
    seeded = vp_sr._finalize_cluster(members, volume, mean_volume, config.sr_strength_cap)
    assert seeded["strength"] == 2.0 + 1.0  # 10x capped to 2x, plus 1x
    assert vp_sr._finalize_cluster(members, volume, mean_volume, 5.0)["strength"] == 5.0 + 1.0

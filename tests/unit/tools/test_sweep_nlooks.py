"""tools/sweep_nlooks.py (todo 732): the declared n_looks per tf, from the record's own admission.

The fixture is a read of the live inputs on 2026-12-04 (stored feature_vectors columns, feature
concept rows, the APR the record reads). The kernel registry is the code's own, so a change to
the registry or to the recorder's `_inadmissible` moves these counts and fails here first.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))

import sweep_nlooks as tool  # noqa: E402

from services.ic_measure import horizons_for  # noqa: E402
from src.intelligence.features.contract.registry import default_registry  # noqa: E402

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "sweep_nlooks_inputs.json").read_text())

# Ledger 2026-12-03i (the 1d record's batch) and the intraday ledger draft (68, 2026-12-03).
# The 26 certified anchored columns (session_vp, session_levels, above_wk_vwap; todo 44 group 1) are
# admitted since: +26 at each intraday tf, +12 at 1d (the 14 session_vp columns are not applicable on
# a daily bar). Group 2 (todo 44) admits 11 more everywhere: ret_autocorr_1, ret_autocorr_5,
# abs_ret_autocorr_1, variance_ratio_fast and slow, streak_z, vwap_dev_sigma and its velocity, and
# the three products of those. Before group 1: 1d (203, 1624), 1h (205, 820), 15m (204, 1224),
# 5m (205, 1230).
# The nine builder pass-through columns of group A (892e25c72) and group 3's seven (the five daily-
# source bar statistics and their two products) add 16 more: this branch carries both.
# Pinned 2026-12-09 on the live tree after migration 656 added flight_quality_trailing: 1d (245, 1960), 1h (261, 1044), 15m (260, 1560), 5m (261, 1566), measured with tools/sweep_nlooks.py.
EXPECTED = {"1d": (245, 1960), "1h": (261, 1044), "15m": (260, 1560), "5m": (261, 1566)}

# Ledger 2026-12-04a: the 33 admitted 1d columns that recorded nothing, plus the 14 session_vp
# columns the certified anchored admission makes not applicable on a daily bar.
UNMEASURED_1D = {
    *("poc_dist_atr", "va_position", "va_width_atr", "distance_to_vah_atr", "distance_to_val_atr"),
    *("price_in_value_area", "in_lvn", "nearest_hvn_dist_atr", "nearest_hvn_above_dist_atr"),
    *("nearest_hvn_below_dist_atr", "nearest_lvn_above_dist_atr", "nearest_lvn_below_dist_atr"),
    *("poc_rolling_dist_atr", "poc_session_rolling_divergence_atr"),
    *("day_of_month_sin", "day_of_month_cos", "days_since_quarter_end", "dow_sin", "dow_cos"),
    *("earnings_season_flag", "month_sin", "month_cos", "month_position", "opex_flag"),
    *("quad_witching_flag", "quarter_cycle_sin", "quarter_cycle_cos", "quarter_position"),
    *("tdom_sin", "tdom_cos", "week_of_month_sin", "week_of_month_cos", "week_of_year_sin"),
    "week_of_year_cos",
    *("hour_of_day_sin", "hour_of_day_cos", "minute_of_hour_sin", "minute_of_hour_cos"),
    *("in_ny_session", "in_overlap", "power_hour", "opening_range", "session_time_pos"),
    "canary_constant",
    *("ret_div_1h_1d", "ret_div_5m_1h", "structure_integrity"),
}


def _derive(tf: str) -> tool.Derivation:
    return tool.derive(
        tf,
        horizons_for(FIXTURE["apr"], tf),
        FIXTURE["stored"],
        set(FIXTURE["concepts"]),
        default_registry(),
    )


@pytest.mark.parametrize("tf", sorted(EXPECTED))
def test_each_tf_declares_the_count_its_record_measures(tf):
    measurable, n_looks = EXPECTED[tf]
    derivation = _derive(tf)
    assert len(derivation.measurable) == measurable
    assert derivation.n_looks == n_looks


def test_the_1d_exclusions_beyond_admission_are_the_33_the_ledger_names_and_the_14_vp():
    derivation = _derive("1d")
    beyond = {
        name
        for name, reasons in derivation.excluded.items()
        if set(reasons) & {tool.NOT_APPLICABLE, tool.TIMESTAMP_ONLY}
    }
    assert beyond == UNMEASURED_1D


def test_admission_is_the_recorders_own():
    # the tool must not carry a second copy of the record's rule (the 2026-12-03 4 h lesson)
    from services import ic_sweep_recorder

    assert tool._inadmissible is ic_sweep_recorder._inadmissible
    assert tool._concept_names is ic_sweep_recorder._concept_names
    assert tool.DIRECTIONS is ic_sweep_recorder.DIRECTIONS


def test_a_column_without_a_concept_and_one_the_recorder_refuses_are_excluded_by_reason():
    stored = ["rsi_14", "no_concept_col", "hmm_churn"]
    derivation = tool.derive("1d", (1,), stored, {"rsi_14", "hmm_churn"}, default_registry())
    assert derivation.excluded["no_concept_col"] == (tool.NO_CONCEPT,)
    assert derivation.excluded["hmm_churn"] == (tool.INADMISSIBLE,)
    assert derivation.measurable == ("rsi_14",)
    assert derivation.n_looks == 2


def test_a_timestamp_only_column_is_found_through_its_kernel_closure():
    clock = tool.timestamp_only(["dow_sin", "canary_constant", "rsi_14"], default_registry())
    assert clock == {"dow_sin", "canary_constant"}


def test_an_empty_plan_is_refused_and_horizons_need_one_tf():
    import pytest

    from tools.sweep_nlooks import resolve_plan

    with pytest.raises(ValueError):
        resolve_plan(None, None, {})
    with pytest.raises(ValueError):
        resolve_plan(["1d", "1h"], [1], {})
    assert resolve_plan(["1d"], [1], {}) == [("1d", [1])]

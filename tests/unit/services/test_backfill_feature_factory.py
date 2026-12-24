"""Unit tests for BackfillFeatureFactory: the fetch stage's helpers, the rebuild unit design
(186-25, D-32a, D-26) and the feature_vectors rebuild writer (D-28, todo 339).

CI-clean: no live IBKR, no live DB. All DB interactions are faked; the rebuild-writer tests
run the stage's group flow over stub workers and spool files, never the real compute pool.
"""

from __future__ import annotations

import bisect
import dataclasses
import inspect
import math
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

# Ensure project root on sys.path for direct import
sys.path.insert(0, str(Path(__file__).parents[3]))

# Import only the pure-function helpers — no network, no DB
from services import backfill_feature_factory as module
from services.backfill_feature_factory import (
    _TARGET_TIMEFRAMES_DEFAULT,
    get_target_timeframes,
)
from src.config.config_service import ConfigService
from src.intelligence.features.contract.registry import (
    compute_kernels,
    constant_volume_basis,
    default_registry,
)
from src.intelligence.features.feature_factory_config import FeatureFactoryConfig
from src.intelligence.features.feature_vector import FeatureVector
from src.intelligence.features.feature_vector_persistence import (
    feature_vector_row_values,
    feature_vectors_numeric_columns,
    feature_vectors_output_columns,
)
from src.intelligence.features.kernels._cache_state import FeatureCache
from src.intelligence.features.kernels.macro import (
    CrossAssetRecord,
    bar_ts_ns,
    build_cross_asset_series,
    build_symbol_beta_series,
)
from tests.unit.intelligence import test_macro_alignment as tma
from tests.unit.intelligence.bar_builders import synthetic_daily_bars
from tests.unit.intelligence.macro_basket_fixture import (
    BETA_SYMBOLS,
    CROSS_ASSET_SYMBOLS,
    SEEDED_BASKET,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


BASKET_KEY = "equity=SPY|long_rate=TLT"  # the unit-identity form is opaque to these tests


@pytest.fixture(autouse=True)
def _reset_worker_externals():
    """Keep the initializer-not-run guard meaningful in-process: no test inherits another's
    installed macro externals (the pool initializer would set them in a real worker)."""
    yield
    module._WORKER_EXTERNALS = None


def _make_config() -> FeatureFactoryConfig:
    """Minimal FeatureFactoryConfig with all fields for testing."""
    return FeatureFactoryConfig(
        momentum_window_fast=5,
        momentum_window_mid=20,
        momentum_window_slow=60,
        momentum_zscore_window=30,
        volume_zscore_window=20,
        ofi_zscore_window=20,
        cvd_slope_bars=5,
        cmf_period=20,
        vol_short_bars=5,
        vol_long_bars=20,
        hma_period=20,
        adx_period=14,
        hurst_window=64,
        garch_window=50,
        vix_zscore_window=30,
        yield_curve_zscore_window=30,
        rsi_fast_period=7,
        rsi_mid_period=14,
        rsi_slow_period=28,
        cci_fast_period=10,
        cci_mid_period=20,
        cci_slow_period=40,
        aroon_fast_period=14,
        aroon_slow_period=25,
        amihud_zscore_window=30,
        ret_skew_window=20,
        ret_skew_zscore_window=30,
        ret_acf_window=20,
        ret_acf_zscore_window=30,
        high_52w_window=30,
        cross_asset_rv_window=20,
        ny_session_start_utc_hour=13,
        ny_session_start_utc_minute=30,
        ny_session_end_utc_hour=20,
        overlap_start_utc_hour=12,
        overlap_end_utc_hour=15,
        power_hour_start_utc_hour=19,
        power_hour_end_utc_hour=21,
        opening_range_start_minute=810,
        opening_range_end_minute=900,
        ret_lag_fast=5,
        ret_lag_mid=20,
        ret_lag_slow=60,
        overnight_gap_window=20,
        dollar_vol_window=20,
        vol_range_ratio_window=20,
        vol_trend_fast=5,
        vol_trend_slow=20,
        up_vol_ratio_fast=5,
        up_vol_ratio_slow=20,
        vol_percentile_window=20,
        vol_persistence_window=20,
        vol_std_window=20,
        mfi_fast=7,
        mfi_slow=14,
        obv_window=20,
        dist_window_fast=20,
        dist_window_slow=50,
        range_window_fast=20,
        range_window_slow=50,
        stoch_window_fast=14,
        stoch_window_slow=50,
        percentile_window_fast=50,
        percentile_window_slow=200,
        efficiency_window_fast=10,
        efficiency_window_slow=50,
        ret_kurtosis_fast=10,
        ret_kurtosis_slow=40,
        ret_kurtosis_zscore_window=20,
        updown_ratio_fast=5,
        updown_ratio_slow=20,
        streak_window=20,
        realized_var_fast=5,
        realized_var_slow=20,
        vol_of_vol_window=20,
        high_low_corr_window=20,
        variance_ratio_fast=5,
        variance_ratio_slow=20,
        variance_ratio_window=252,
        ret_autocorr_window=63,
        vwap_dev_window=20,
        vol_asymmetry_window=20,
        bb_pct_b_fast=20,
        bb_pct_b_slow=50,
        hv_fast=10,
        hv_slow=30,
        hv_ratio_window=20,
        parkinson_vol_window=10,
        parkinson_vol_zscore_window=20,
        garman_klass_vol_window=10,
        garman_klass_vol_zscore_window=20,
        yang_zhang_vol_window=20,
        yang_zhang_vol_zscore_window=20,
        vol_velocity_window=20,
        intraday_noise_window=20,
        price_vol_corr_fast=10,
        price_vol_corr_slow=30,
        momentum_velocity_window=20,
        rsi_velocity_window=20,
        ofi_velocity_window=20,
        cvd_velocity_window=20,
        volume_velocity_window=20,
        vwap_velocity_window=20,
        extreme_move_sigma_threshold=2.0,
        vol_spike_threshold=2.0,
        tip_tlt_zscore_window=20,
        hyg_lqd_zscore_window=20,
        sb_corr_window_fast=10,
        sb_corr_window_slow=20,
        sb_corr_zscore_window=20,
        flight_quality_window=60,
        factor_beta_window=20,
        factor_beta_zscore_window=20,
    )


def _make_bars(n: int = 50) -> list[dict]:
    """Generate synthetic OHLCV bars with a UTC timestamp."""
    from datetime import timedelta

    base_ts = datetime(2025, 1, 2, 14, 30, 0, tzinfo=UTC)
    bars = []
    for i in range(n):
        ts = base_ts + timedelta(minutes=i * 5)
        bars.append(
            {
                "ts": ts,
                "open": 100.0 + i * 0.01,
                "high": 101.0 + i * 0.01,
                "low": 99.0 + i * 0.01,
                "close": 100.5 + i * 0.01,
                "volume": 1000.0 + i,
            }
        )
    return bars


def _make_zero_vector() -> FeatureVector:
    """Return an all-zero FeatureVector for testing."""
    return FeatureVector(
        momentum_z_fast=0.0,
        momentum_z_mid=0.0,
        range_position=0.5,
        bar_close_pos=0.5,
        gap_z=0.0,
        momentum_z_slow=0.0,
        momentum_reversal_z=0.0,
        informed_flow=0.0,
        volume_z=0.0,
        ofi_z=0.0,
        ofi_div=0.0,
        cvd_slope_z=0.0,
        cmf=0.0,
        rel_volume=1.0,
        vwap_dev_sigma=0.0,
        atr_z=0.0,
        vol_ratio=1.0,
        poc_dist_atr=0.0,
        va_position=0.5,
        sr_support_dist=0.0,
        sr_resist_dist=0.0,
        # Structural VP/SR (Phase 163 Plan 01) — construction requires these
        # non-optional fields; nullable so None is valid.
        nearest_hvn_above_dist_atr=None,
        nearest_hvn_below_dist_atr=None,
        nearest_lvn_above_dist_atr=None,
        nearest_lvn_below_dist_atr=None,
        price_in_value_area=None,
        in_lvn=None,
        va_width_atr=None,
        distance_to_vah_atr=None,
        distance_to_val_atr=None,
        nearest_hvn_dist_atr=None,
        poc_rolling_dist_atr=None,
        poc_session_rolling_divergence_atr=None,
        resistance_strength=None,
        support_strength=None,
        resistance_age_bars=None,
        support_age_bars=None,
        sr_level_count=None,
        hmm_regime_prob=0.0,
        hmm_entropy=0.0,
        hmm_duration=0.0,
        hurst=0.5,
        shannon=1.0,
        garch_ratio=1.0,
        hma_slope_z=0.0,
        adx=0.0,
        aroon_fast=0.0,
        aroon_slow=0.0,
        rsi_fast=50.0,
        rsi_mid=50.0,
        rsi_slow=50.0,
        cci_fast=0.0,
        cci_mid=0.0,
        cci_slow=0.0,
        vix_z=0.0,
        flight_quality=0.0,
        yield_slope_z=0.0,
        in_ny_session=0.0,
        in_overlap=0.0,
        power_hour=0.0,
        opening_range=0.0,
        above_wk_vwap=0.0,
        dow_sin=0.0,
        dow_cos=1.0,
        month_position=1.0,
        quarter_position=0.0,
        quarter_cycle_sin=0.0,
        quarter_cycle_cos=1.0,
        tdom_sin=0.0,
        tdom_cos=1.0,
        minute_of_hour_sin=0.0,
        minute_of_hour_cos=1.0,
        momentum_z_velocity_fast=0.0,
        momentum_z_velocity_mid=0.0,
        momentum_z_velocity_slow=0.0,
        vwap_dev_sigma_velocity=0.0,
        rsi_velocity_fast=0.0,
        rsi_velocity_mid=0.0,
        rsi_velocity_slow=0.0,
        ofi_z_velocity=0.0,
        cvd_slope_z_velocity=0.0,
        volume_z_velocity=0.0,
        earnings_season_flag=0.0,
        days_since_quarter_end=0.0,
        bars_since_high_fast=0.0,
        bars_since_high_slow=0.0,
        bars_since_low_fast=0.0,
        bars_since_low_slow=0.0,
        bars_since_52w_high=0.0,
        bars_since_52w_low=0.0,
        bars_since_extreme_move_fast=0.0,
        bars_since_extreme_move_slow=0.0,
        bars_since_vol_spike_fast=0.0,
        bars_since_vol_spike_slow=0.0,
        abs_ret_autocorr_1=0.0,
        tip_tlt_ret_z=0.0,
        hyg_lqd_ret_z=0.0,
        sb_corr_fast=0.0,
        sb_corr_slow=0.0,
        sb_corr_z=0.0,
        equity_beta_z=0.0,
        rate_beta_z=0.0,
        ret_div_5m_1h=None,
        ret_div_1h_1d=None,
        opex_flag=0.0,
        quad_witching_flag=0.0,
        momentum_vol_regime_product=0.0,
        momentum_trend_product=0.0,
        breakout_volume_product=0.0,
        reversion_hurst_product=0.0,
        quarter_momentum_product=0.0,
        variance_ratio_momentum_product=0.0,
        illiquidity_momentum_product=0.0,
        yield_slope_momentum_product=0.0,
        vix_reversion_product=0.0,
        efficiency_volume_product=0.0,
        ctf_momentum=0.0,
        ctf_vwap_align=0.0,
        amihud_illiq_z=0.0,
        high_52w_dist=0.0,
        ret_skew_z=0.0,
        ret_acf1_z=0.0,
        # Renaissance Primitives (Phase 142.5 Plan 01) — not yet in the persisted
        # tuple (migration 206 / writer wiring land in a later plan); construction
        # requires these non-optional fields.
        body_ratio=0.0,
        upper_wick_ratio=0.5,
        lower_wick_ratio=0.5,
        range_vs_atr=0.0,
        close_vs_open_direction=0.0,
        overnight_gap=0.0,
        overnight_gap_z=0.0,
        range_efficiency=0.0,
        ret_lag_1=0.0,
        ret_lag_2=0.0,
        ret_lag_3=0.0,
        ret_lag_fast=0.0,
        ret_lag_mid=0.0,
        ret_lag_slow=0.0,
        open_ret=0.0,
        intraday_ret=0.0,
        open_vs_intraday=0.0,
        session_time_pos=0.0,
        # Renaissance Primitives (Phase 142.5 Plan 02) — not yet in the persisted
        # tuple (migration 206 / writer wiring land in a later plan); construction
        # requires these non-optional fields.
        hour_of_day_sin=0.0,
        hour_of_day_cos=1.0,
        week_of_month_sin=0.0,
        week_of_month_cos=1.0,
        day_of_month_sin=0.0,
        day_of_month_cos=1.0,
        week_of_year_sin=0.0,
        week_of_year_cos=1.0,
        month_sin=0.0,
        month_cos=1.0,
        vol_acceleration=1.0,
        dollar_vol_z=0.0,
        vol_range_ratio=0.0,
        vol_trend_ratio=1.0,
        up_vol_ratio_fast=0.5,
        up_vol_ratio_slow=0.5,
        vol_percentile=0.5,
        vol_persistence=0.0,
        vol_std_z=0.0,
        mfi_fast=50.0,
        mfi_slow=50.0,
        obv_z=0.0,
        # Renaissance Primitives (Phase 142.5 Plan 05) — not yet in the persisted
        # tuple (migration 206 / writer wiring land in a later plan); construction
        # requires these non-optional fields.
        dist_from_high_fast=0.0,
        dist_from_high_slow=0.0,
        dist_from_low_fast=0.0,
        dist_from_low_slow=0.0,
        range_pct_fast=0.0,
        range_pct_slow=0.0,
        stoch_k_fast=0.5,
        stoch_k_slow=0.5,
        price_percentile_fast=0.5,
        price_percentile_slow=0.5,
        efficiency_ratio_fast=0.0,
        efficiency_ratio_slow=0.0,
        # Renaissance Primitives (Phase 142.5 Plan 03) — not yet in the persisted
        # tuple (migration 206 / writer wiring land in a later plan); construction
        # requires these non-optional fields.
        ret_kurtosis_z_fast=0.0,
        ret_kurtosis_z_slow=0.0,
        ret_autocorr_1=0.0,
        ret_autocorr_5=0.0,
        updown_ratio_fast=1.0,
        updown_ratio_slow=1.0,
        streak_z=0.0,
        realized_var_ratio_fast=1.0,
        realized_var_ratio_slow=1.0,
        range_to_close=0.0,
        true_range_pct=0.0,
        vol_of_vol=0.0,
        high_low_corr=0.0,
        variance_ratio_fast=1.0,
        variance_ratio_slow=1.0,
        vol_asymmetry_z=0.0,
        bb_pct_b_fast=0.5,
        bb_pct_b_slow=0.5,
        hv_z_fast=0.0,
        hv_z_slow=0.0,
        hv_ratio=1.0,
        # Renaissance Primitives (Phase 142.5 Plan 04) — not yet in the persisted
        # tuple (migration 206 / writer wiring land in a later plan); construction
        # requires these non-optional fields.
        parkinson_vol_z=0.0,
        garman_klass_vol_z=0.0,
        yang_zhang_vol_z=0.0,
        parkinson_vol_velocity=0.0,
        garman_klass_vol_velocity=0.0,
        yang_zhang_vol_velocity=0.0,
        vol_velocity_z=0.0,
        intraday_noise_ratio=1.0,
        # Renaissance Primitives (Phase 142.5 Plan 05.5) — not yet in the
        # persisted tuple (migration 206 / writer wiring land in a later
        # plan); construction requires these non-optional fields.
        vol_body_product=0.0,
        ret_vol_product_fast=0.0,
        price_vol_corr_fast=0.0,
        price_vol_corr_slow=0.0,
        range_vol_product=0.0,
        up_vol_body_diff=0.0,
        ret_vol_ratio_fast=0.0,
        vol_skew_product=0.0,
        # Swing/Fib/Trend/Session Structure (Phase 165 Plan 01) — construction
        # requires these non-optional fields; nullable so None is valid.
        swing_high_dist_atr=None,
        swing_low_dist_atr=None,
        swing_high_type=None,
        swing_low_type=None,
        swing_pattern=None,
        swing_high_age_bars=None,
        swing_low_age_bars=None,
        trend_direction=None,
        trend_strength=None,
        trend_leg_count=None,
        structure_integrity=None,
        price_position=None,
        trend_duration_bars=None,
        swing_amplitude_ratio=None,
        swing_amplitude_expanding=None,
        swing_amplitude_intensity=None,
        swing_velocity_bars=None,
        swing_velocity_bias=None,
        struct_energy=None,
        struct_accel_bias=None,
        swing_volume_confirmation=None,
        nearest_fib_ratio=None,
        nearest_fib_dist_atr=None,
        fib_cluster_strength=None,
        in_fib_discount_zone=None,
        prior_session_high_dist_atr=None,
        prior_session_low_dist_atr=None,
        prior_session_close_dist_atr=None,
        opening_gap_pct=None,
        weekly_pivot_dist_atr=None,
        weekly_r1_dist_atr=None,
        weekly_r2_dist_atr=None,
        weekly_s1_dist_atr=None,
        weekly_s2_dist_atr=None,
        nearest_level_dist_atr=None,
        gap_filled=None,
    )


# Test 1: Default client-id is 40
# ---------------------------------------------------------------------------


def test_a_run_with_failed_units_is_not_a_success() -> None:
    """The job status label and the exit code must not report a clean run when units failed."""
    assert module._completion_status({"units_failed": 0}) == "success"
    assert module._completion_status({"units_failed": 3}) == "partial"


# ---------------------------------------------------------------------------
# Fetch resume: run_fetch_stage skips IBKR download for fetch_complete=true pairs
# ---------------------------------------------------------------------------
# Fetch stage writes through the ingress write contract (plan 185-42)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Test 7: target TFs are exactly 5m, 15m, 1h, 1d (no 1m)
# ---------------------------------------------------------------------------


def test_target_tfs_excludes_1m() -> None:
    """1m is NOT a backfill target — live pipeline owns 1m."""
    assert "1m" not in _TARGET_TIMEFRAMES_DEFAULT
    assert set(_TARGET_TIMEFRAMES_DEFAULT) == {"5m", "15m", "1h", "1d"}


def test_get_target_timeframes_defaults_when_apr_key_absent() -> None:
    """todo 199: feature.factory.target_timeframes must fall back to the exact prior
    hardcoded _TARGET_TIMEFRAMES value when the APR key is unset in config_state --
    a bare ConfigService with an empty cache (no DB load) reproduces that "key absent"
    condition, since ConfigService.get_sync() is a plain cache.get(key, default)."""
    cfg = ConfigService(database_url="")
    assert get_target_timeframes(cfg) == ["5m", "15m", "1h", "1d"]
    assert get_target_timeframes(cfg) == _TARGET_TIMEFRAMES_DEFAULT


def test_get_target_timeframes_honors_apr_override() -> None:
    """An explicit config_state value must win over the hardcoded default -- this is
    the entire point of the APR migration (todo 199): an operator can reconfigure
    which timeframes get processed without a code change."""
    cfg = ConfigService(database_url="")
    cfg._cache["feature.factory.target_timeframes"] = ["5m", "1h"]
    assert get_target_timeframes(cfg) == ["5m", "1h"]


def test_get_target_timeframes_refuses_an_unknown_timeframe_at_load() -> None:
    cfg = ConfigService(database_url="")
    cfg._cache["feature.factory.target_timeframes"] = ["5m", "4h"]
    with pytest.raises(AssertionError, match="4h"):
        get_target_timeframes(cfg)


# ---------------------------------------------------------------------------
# Test 8: kernel-path integration with synthetic bars (no network/DB)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Test 9: build_cross_asset_series — O(D) incremental parity
# ---------------------------------------------------------------------------


_make_daily_bars = synthetic_daily_bars


def _reference_cross_asset_series(
    spy_bars, tlt_bars, shy_bars, tip_bars, hyg_bars, lqd_bars, config
) -> dict:
    """Original O(D×N) implementation — reference for parity testing.

    Only asserts on the 3 pre-existing macro fields (vix_z/flight_quality/
    yield_slope_z); tip/hyg/lqd bars are required by update_cross_asset()'s
    Phase 151 Plan 04 signature but not checked here (no regression on the
    3 legacy fields is this reference's entire purpose).
    """
    spy_dates = [b["ts"].date() for b in spy_bars]
    tlt_dates = [b["ts"].date() for b in tlt_bars]
    shy_dates = [b["ts"].date() for b in shy_bars]
    all_dates = sorted(set(spy_dates) | set(tlt_dates) | set(shy_dates))
    cache = FeatureCache()
    result = {}
    for d in all_dates:
        spy_end = bisect.bisect_right(spy_dates, d)
        tlt_end = bisect.bisect_right(tlt_dates, d)
        shy_end = bisect.bisect_right(shy_dates, d)
        if spy_end < 2 or tlt_end < 2 or shy_end < 2:
            continue
        cache.update_cross_asset(
            spy_bars[:spy_end],
            tlt_bars[:tlt_end],
            shy_bars[:shy_end],
            tip_bars,
            hyg_bars,
            lqd_bars,
            config,
        )
        result[d] = (cache.vix_z, cache.flight_quality, cache.yield_slope_z)
    return result


class TestBuildCrossAssetSeries:
    def test_parity_with_reference_implementation(self) -> None:
        """New incremental O(D) implementation must produce identical values to O(D×N)
        reference on the 3 pre-existing macro fields -- no regression from Phase 151
        Plan 04's 5-field extension. Also asserts the return type is CrossAssetRecord."""
        from src.intelligence.features.kernels.macro import build_cross_asset_series

        config = _make_config()
        spy = _make_daily_bars(300, seed=1, start_close=450.0)
        tlt = _make_daily_bars(300, seed=2, start_close=95.0)
        shy = _make_daily_bars(300, seed=3, start_close=86.0)
        tip = _make_daily_bars(300, seed=4, start_close=110.0)
        hyg = _make_daily_bars(300, seed=5, start_close=78.0)
        lqd = _make_daily_bars(300, seed=6, start_close=112.0)

        reference = _reference_cross_asset_series(spy, tlt, shy, tip, hyg, lqd, config)
        result = build_cross_asset_series(spy, tlt, shy, tip, hyg, lqd, config)

        assert set(result.keys()) == set(reference.keys()), "date keys differ"
        for d in reference:
            ref_vix, ref_fq, ref_ys = reference[d]
            res = result[d]
            assert isinstance(
                res, CrossAssetRecord
            ), f"{d}: result is {type(res)}, not CrossAssetRecord"
            # a z-score is NaN on both sides until its history fills (todo 564); the builder and
            # the cache admit a realized vol over a full cross_asset_rv_window alike (todo 463)
            checks = [
                ("vix_z", res.vix_z, ref_vix),
                ("flight_quality", res.flight_quality, ref_fq),
                ("yield_slope_z", res.yield_slope_z, ref_ys),
            ]
            for name, got, want in checks:
                assert got == pytest.approx(want, rel=0, abs=1e-10, nan_ok=True), (d, name)
        assert sum(math.isfinite(r.vix_z) for r in result.values()) > len(result) // 2

    def test_z_scores_missing_until_their_window_fills_then_every_value_finite(self) -> None:
        from src.intelligence.features.kernels.macro import build_cross_asset_series

        config = _make_config()
        n = 200  # past the vix warmup: rv_window returns, then vix_zscore_window vols
        spy = _make_daily_bars(n, seed=10)
        tlt = _make_daily_bars(n, seed=11)
        shy = _make_daily_bars(n, seed=12)
        tip = _make_daily_bars(n, seed=13)
        hyg = _make_daily_bars(n, seed=14)
        lqd = _make_daily_bars(n, seed=15)
        result = build_cross_asset_series(spy, tlt, shy, tip, hyg, lqd, config)
        z_fields = {
            "vix_z",
            "yield_slope_z",
            "tip_tlt_ret_z",
            "hyg_lqd_ret_z",
            "sb_corr_z",
            "flight_quality_trailing",  # NaN until its window of dates precedes the row
        }
        first, last = result[min(result)], result[max(result)]
        for field_name in CrossAssetRecord._fields:
            if field_name in z_fields:
                # one observation is not a z-score (todo 564): missing, never 0.0
                assert math.isnan(getattr(first, field_name)), field_name
            else:
                # flight_quality is a measurement from the first record; the correlations are
                # NaN until their windows hold that many returns (D1 rule 5)
                assert math.isfinite(first.flight_quality)
            assert math.isfinite(getattr(last, field_name)), field_name

    def test_tip_hyg_lqd_partial_coverage_emits_nan_not_zero_and_not_skip(self) -> None:
        """Dates with SPY/TLT/SHY coverage but no TIP/HYG/LQD coverage (pre-listing
        dates) must still emit vix_z/yield_slope_z -- TIP/HYG/LQD unavailability
        must NOT skip the whole date, and the affected spread fields are missing (NaN,
        no_fill), never a fabricated 0.0 z-score."""
        from src.intelligence.features.kernels.macro import build_cross_asset_series

        config = _make_config()
        n = 200
        spy = _make_daily_bars(n, seed=20)
        tlt = _make_daily_bars(n, seed=21)
        shy = _make_daily_bars(n, seed=22)
        # TIP/HYG/LQD only have bars for the LAST 20 days (simulating late listing).
        tip = _make_daily_bars(n, seed=23)[-20:]
        hyg = _make_daily_bars(n, seed=24)[-20:]
        lqd = _make_daily_bars(n, seed=25)[-20:]

        result = build_cross_asset_series(spy, tlt, shy, tip, hyg, lqd, config)
        assert len(result) == n - 1, "a TIP/HYG/LQD gap must not skip a date"
        # dates past the vix/yield z-score warmups (todo 564, D1 rule 5) and before TIP/HYG/LQD
        # list
        window = config.cross_asset_rv_window + max(
            config.vix_zscore_window, config.yield_curve_zscore_window
        )
        early_dates = sorted(result.keys())[window : n - 21]
        assert early_dates, "expected early dates with SPY/TLT/SHY-only coverage"
        for d in early_dates:
            values = result[d]
            assert math.isnan(values.tip_tlt_ret_z)
            assert math.isnan(values.hyg_lqd_ret_z)
            # vix_z/yield_slope_z are NOT forced to 0.0 -- SPY/TLT/SHY coverage
            # is unaffected by TIP/HYG/LQD's absence.
            assert math.isfinite(values.vix_z)
            assert math.isfinite(values.yield_slope_z)


# ---------------------------------------------------------------------------
# Test 10: external input injection
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Test 11: build_symbol_beta_series (Phase 151 Plan 04, todo 180)
# ---------------------------------------------------------------------------


class TestBuildSymbolBetaSeries:
    def test_spy_equity_beta_z_always_none(self) -> None:
        """symbol='SPY' must yield equity_beta_z=None at every date (self-regression
        against itself is degenerate -- beta identically 1)."""
        from src.intelligence.features.kernels.macro import build_symbol_beta_series

        config = _make_config()
        spy = _make_daily_bars(120, seed=1, start_close=450.0)
        tlt = _make_daily_bars(120, seed=2, start_close=95.0)

        result = build_symbol_beta_series(spy, spy, tlt, "SPY", config, *BETA_SYMBOLS)
        assert result, "expected at least one date"
        for _d, (equity_beta_z, _rate_beta_z) in result.items():
            assert equity_beta_z is None

    def test_tlt_rate_beta_z_always_none(self) -> None:
        """symbol='TLT' must yield rate_beta_z=None at every date."""
        from src.intelligence.features.kernels.macro import build_symbol_beta_series

        config = _make_config()
        spy = _make_daily_bars(120, seed=1, start_close=450.0)
        tlt = _make_daily_bars(120, seed=2, start_close=95.0)

        result = build_symbol_beta_series(tlt, spy, tlt, "TLT", config, *BETA_SYMBOLS)
        assert result, "expected at least one date"
        for _d, (_equity_beta_z, rate_beta_z) in result.items():
            assert rate_beta_z is None

    def test_non_proxy_symbol_yields_finite_betas(self) -> None:
        """A symbol that is neither SPY nor TLT gets finite (non-None) betas for
        both factors once enough history has accumulated."""
        from src.intelligence.features.kernels.macro import build_symbol_beta_series

        config = _make_config()
        sym = _make_daily_bars(120, seed=3, start_close=200.0)
        spy = _make_daily_bars(120, seed=1, start_close=450.0)
        tlt = _make_daily_bars(120, seed=2, start_close=95.0)

        result = build_symbol_beta_series(sym, spy, tlt, "XYZ", config, *BETA_SYMBOLS)
        assert result, "expected at least one date"
        last_date = sorted(result.keys())[-1]
        equity_beta_z, rate_beta_z = result[last_date]
        assert equity_beta_z is not None and math.isfinite(equity_beta_z)
        assert rate_beta_z is not None and math.isfinite(rate_beta_z)


class TestRestrictTimeframes:
    """Todo 421: --tf narrows the APR timeframe set; an unknown tf is an error."""

    def test_none_keeps_the_configured_set(self):
        from services.backfill_feature_factory import _restrict_timeframes

        assert _restrict_timeframes(["5m", "15m", "1h", "1d"], None) == ["5m", "15m", "1h", "1d"]

    def test_unknown_tf_raises(self):
        import pytest

        from services.backfill_feature_factory import _restrict_timeframes

        with pytest.raises(ValueError, match="1m"):
            _restrict_timeframes(["5m", "1d"], ["1m"])


# ---------------------------------------------------------------------------
# Rebuild unit design (186-25, D-32a, D-26)
# ---------------------------------------------------------------------------


class TestRebuildUnitDesign:
    def test_split_symbol_chunks_is_sorted_deterministic_and_covers_all(self) -> None:
        from services.backfill_feature_factory import split_symbol_chunks

        symbols = ["QQQ", "SPY", "AAPL", "TLT", "IWM", "SPY"]
        chunks = split_symbol_chunks(symbols, 2)
        assert chunks == [("AAPL", "IWM"), ("QQQ", "SPY"), ("TLT",)]
        assert split_symbol_chunks(list(reversed(symbols)), 2) == chunks
        assert [s for chunk in chunks for s in chunk] == sorted(set(symbols))
        with pytest.raises(ValueError, match="at least 1"):
            split_symbol_chunks(symbols, 0)

    def test_intraday_ranges_are_calendar_years_without_gaps_or_overlaps(self) -> None:
        from services.backfill_feature_factory import rebuild_unit_ranges

        first = datetime(2018, 6, 4, 13, 30, tzinfo=UTC)
        horizon = datetime(2021, 3, 1, tzinfo=UTC)
        ranges = rebuild_unit_ranges("5m", first, horizon)
        assert ranges == [
            (datetime(2018, 1, 1, tzinfo=UTC), datetime(2019, 1, 1, tzinfo=UTC)),
            (datetime(2019, 1, 1, tzinfo=UTC), datetime(2020, 1, 1, tzinfo=UTC)),
            (datetime(2020, 1, 1, tzinfo=UTC), datetime(2021, 1, 1, tzinfo=UTC)),
            (datetime(2021, 1, 1, tzinfo=UTC), horizon),
        ]
        for (_, end), (start, _) in zip(ranges, ranges[1:], strict=False):
            assert end == start
        assert all(s.tzinfo is not None and e.tzinfo is not None for s, e in ranges)

    def test_daily_is_one_range_per_chunk(self) -> None:
        from services.backfill_feature_factory import rebuild_unit_ranges

        first = datetime(2006, 6, 2, tzinfo=UTC)
        horizon = datetime(2026, 10, 1, tzinfo=UTC)
        assert rebuild_unit_ranges("1d", first, horizon) == [
            (datetime(2006, 1, 1, tzinfo=UTC), horizon)
        ]

    def test_ranges_empty_when_first_bar_is_at_or_after_the_horizon(self) -> None:
        from services.backfill_feature_factory import rebuild_unit_ranges

        ts = datetime(2026, 10, 1, tzinfo=UTC)
        assert rebuild_unit_ranges("5m", ts, ts) == []

    def test_ranges_refuse_naive_datetimes(self) -> None:
        from services.backfill_feature_factory import rebuild_unit_ranges

        with pytest.raises(ValueError, match="tz-aware"):
            rebuild_unit_ranges("5m", datetime(2020, 1, 1), datetime(2021, 1, 1, tzinfo=UTC))

    def test_every_externally_fed_kernel_declares_memory_in_the_consuming_tf(self) -> None:
        # D-26 denomination: a kernel reading a caller-supplied series (daily macro records, HTF
        # values) is a pass-through on the row grid, so its declared memory is in the consuming
        # tf's own bars (0, plus the lag chain it reads); the source-tf warmup lives in the
        # external builders, which the writer feeds from the full source history. A kernel that
        # computes from such a series is a daily-grid or HTF-source kernel and is not a v2 column
        # contributor, or it is path dependent. A new kernel breaking this fails here.
        from src.intelligence.features.contract.registry import default_registry

        registry = default_registry()
        config = _make_config()
        grid_only = {
            "cross_asset_daily",
            "factor_beta_daily",
            "ctf_rsi_source",
            "ctf_window_source",
            "market_residual_daily",
            "distribution_daily",
            "dividend_yield_daily",
        }
        for kernel in registry.kernels:
            externals = [n for n in kernel.inputs if n.startswith(("ext_", "ref_"))]
            if not externals or kernel.name in grid_only:
                continue
            assert not kernel.path_dependent, kernel.name
            assert kernel.memory(config) <= 3, (kernel.name, kernel.memory(config))

    def test_unit_code_key_is_stable_hex_and_moves_with_a_contributing_kernel(
        self, monkeypatch
    ) -> None:
        import re

        from services import backfill_feature_factory as module
        from src.intelligence.features.contract.registry import default_registry

        registry = default_registry()
        columns = ["atr_z", "rsi_fast"]
        first = module.unit_code_key(registry, columns)
        assert re.fullmatch(r"[0-9a-f]{64}", first)
        assert module.unit_code_key(registry, columns) == first

        real = module._kernel_module_key
        target = registry.by_output("atr_z").module
        monkeypatch.setattr(
            module, "_kernel_module_key", lambda m: "changed" if m == target else real(m)
        )
        assert module.unit_code_key(registry, columns) != first
        # A kernel that does not contribute to the columns does not move the key.
        unrelated = "cmf"
        assert registry.by_output(unrelated).module != target
        monkeypatch.setattr(module, "_kernel_module_key", real)
        before = module.unit_code_key(registry, ["atr_z"])
        monkeypatch.setattr(
            module,
            "_kernel_module_key",
            lambda m: "changed" if m == registry.by_output(unrelated).module else real(m),
        )
        assert module.unit_code_key(registry, ["atr_z"]) == before

    def test_every_runtime_import_of_the_writer_is_hashed_or_reviewed(self) -> None:
        """The writer line of the rebuild key is the import closure of the writer module, so every
        first-party module it imports at run time (inside functions too) is hashed by source,
        unless it is on IO_BOUNDARY_MODULES or the reviewed WRITER_UNHASHED_IMPORTS map, where it
        registers by name. Computed from source on every run (`import_closure` is not cached),
        never from a memoized key."""
        import ast

        from src.core.code_identity import (
            FIRST_PARTY_PACKAGES,
            IO_BOUNDARY_MODULES,
            _imported_modules,
            source_path,
        )

        writer = module._WRITER_MODULE
        imported = set(
            _imported_modules(
                ast.parse(source_path(writer).read_bytes()), writer, FIRST_PARTY_PACKAGES
            )
        )
        hashed = set(module.writer_code_modules())
        assert imported <= hashed, sorted(imported - hashed)
        opaque = set(IO_BOUNDARY_MODULES) | set(module.WRITER_UNHASHED_IMPORTS)
        assert module._WRITER_OPAQUE == opaque
        # The batch builders and the kernel config are hashed by source; the streaming
        # factory is not in the key at all.
        assert {
            "src.intelligence.features.external_inputs",
            "src.intelligence.features.feature_factory_config",
            "src.intelligence.features.feature_vector_persistence",
            "services.batch_support.bulk_load",
        } <= hashed - opaque
        assert "src.intelligence.feature_factory" not in hashed
        # Every map entry is a real import of the writer (a stale entry would later hide a
        # module that starts to matter) and carries its reason.
        assert set(module.WRITER_UNHASHED_IMPORTS) <= imported
        assert all(reason.strip() for reason in module.WRITER_UNHASHED_IMPORTS.values())

    def test_the_writer_line_moves_with_a_hashed_import_and_not_an_opaque_one(
        self, monkeypatch
    ) -> None:
        from src.core import code_identity

        registry = default_registry()
        columns = ["atr_z"]
        before = module.unit_code_key(registry, columns)
        real = code_identity.normalized_source_for_hash

        def edited(target: str):
            path = str(code_identity.source_path(target))
            return lambda source, _p=path: (
                real(source) + b"#edit" if source == Path(_p).read_bytes() else real(source)
            )

        monkeypatch.setattr(
            code_identity,
            "normalized_source_for_hash",
            edited("src.intelligence.features.external_inputs"),
        )
        assert module.unit_code_key(registry, columns) != before
        monkeypatch.setattr(
            code_identity, "normalized_source_for_hash", edited("src.config.settings")
        )
        assert module.unit_code_key(registry, columns) == before

    def test_apr_reader_uses_the_fallbacks_and_refuses_nonsense(self) -> None:
        from services.backfill_feature_factory import load_rebuild_unit_apr

        class _Cfg:
            def __init__(self, values: dict[str, object]) -> None:
                self._values = values

            def get_sync(self, key: str, default: object = None) -> object:
                return self._values.get(key, default)

        assert load_rebuild_unit_apr(_Cfg({})) == (25, 1_000_000)  # type: ignore[arg-type]
        assert load_rebuild_unit_apr(
            _Cfg(  # type: ignore[arg-type]
                {
                    "infra.feature_factory.rebuild_symbols_per_chunk": 10,
                    "infra.feature_factory.max_unit_rows": 50_000,
                }
            )
        ) == (10, 50_000)
        with pytest.raises(ValueError, match="at least 1"):
            load_rebuild_unit_apr(
                _Cfg({"infra.feature_factory.rebuild_symbols_per_chunk": 0})  # type: ignore[arg-type]
            )


# ---------------------------------------------------------------------------
# The rebuild writer (186-25 Task 2): provenance-keyed units, spool IPC (todo 339),
# bulk_load-only writes, regime in the same pass. DB interactions are stubbed; the
# real compute pool never runs.
# ---------------------------------------------------------------------------


class _StubCfg:
    """get_sync over a dict, falling through to the caller's default (the APR fallbacks)."""

    def __init__(self, values: dict[str, object] | None = None):
        self._values = values or {}

    def get_sync(self, key: str, default: object = None) -> object:
        return self._values.get(key, default)


_NUMERIC_WIDTH = len(feature_vectors_numeric_columns())


def _unit_spec(range_start, range_end, tf="1d", symbols=("AAA", "BBB")):
    from services.batch_support.bulk_load import BulkLoadSpec

    return BulkLoadSpec(
        writer=module._JOB,
        target_table="feature_vectors",
        time_column="bar_ts",
        tf=tf,
        range_start=range_start,
        range_end=range_end,
        symbols=list(symbols),
        code_key="a" * 64,
        apr_snapshot={"feature.momentum.window_fast": 5},
        input_digest="b" * 64,
    )


def _group_plan(tf, specs, chunk=("AAA", "BBB"), chunk_index=0, blind=()):
    return module._GroupPlan(
        chunk_index=chunk_index,
        chunk=tuple(chunk),
        tf=tf,
        units=[module.RebuildUnit(i, s) for i, s in enumerate(specs)],
        blind_symbols=set(blind),
    )


def _write_spool(path: Path, symbol: str, tf: str, times, regime=None) -> int:
    with open(path, "w") as handle:
        for ts in times:
            row = feature_vector_row_values(symbol, tf, ts, regime, None, [0.0] * _NUMERIC_WIDTH)
            handle.write(module._spool_line(row))
    return len(times)


def _stub_contracts(dimension):
    """The rebuild's universe call must name a real dimension; a made-up name raises in prod."""
    from src.config.settings import _ACTIVE_CONTRACTS_DIMENSION_CLAUSES

    assert dimension in _ACTIVE_CONTRACTS_DIMENSION_CLAUSES, dimension
    return [SimpleNamespace(symbol=s) for s in ("AAA", "BBB", "CCC")]


def _stub_worker(times_by_symbol: dict[str, dict[int, list]]):
    """A _rebuild_worker stand-in: writes each (symbol, unit) spool with the row times the
    test prescribes (order preserved, so a test can interleave deliberately)."""

    def worker(args: tuple) -> dict:
        symbol, tf, _dsn, _config, _horizon, unit_ranges, spool_dir, *_ = args
        planned = times_by_symbol.get(symbol, {})
        result: dict = {"symbol": symbol, "units": {}, "error": None}
        for index, (_start, _end) in unit_ranges:
            path = Path(spool_dir) / f"u{index:05d}-{symbol}.csv"
            times = planned.get(index, [])
            result["units"][index] = {
                "path": str(path),
                "rows": _write_spool(path, symbol, tf, times),
            }
        return result

    return worker


class _InlinePool:
    """submit() runs the stub worker in-process and records the dispatch order."""

    def __init__(self, worker):
        self._worker = worker
        self.dispatched: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def shutdown(self, wait=True):
        pass

    def submit(self, _fn, args):
        self.dispatched.append(args[0])
        return SimpleNamespace(result=lambda: self._worker(args), cancel=lambda: False)


class _BulkLoadRecorder:
    """A bulk_load stand-in: consumes the rows iterator (asserting time order), records them
    per batch key, and can fail or miscount on chosen keys."""

    def __init__(self, fail_keys=(), wrong_counts=None):
        self.rows_by_key: dict[str, list[tuple]] = {}
        self.load_order: list[str] = []
        self.specs: list = []
        self.preclamped_by_key: dict[str, bool] = {}
        self._fail_keys = set(fail_keys)
        self._wrong_counts = dict(wrong_counts or {})

    def __call__(self, conn, spec, columns, rows, preclamped_real=False, unit_stats=None):
        rows = list(rows)
        self.unit_stats_by_key = getattr(self, "unit_stats_by_key", {})
        self.unit_stats_by_key[spec.batch_key] = unit_stats
        for prev, curr in zip(rows, rows[1:]):
            assert prev[2] <= curr[2], f"rows out of time order in {spec.batch_key[:12]}"
        self.load_order.append(spec.batch_key)
        self.specs.append(spec)
        self.preclamped_by_key[spec.batch_key] = preclamped_real
        if spec.batch_key in self._fail_keys:
            raise RuntimeError("simulated COPY failure")
        self.rows_by_key[spec.batch_key] = rows
        return SimpleNamespace(
            batch_key=spec.batch_key,
            status="loaded",
            row_count=self._wrong_counts.get(spec.batch_key, len(rows)),
            chunks_compressed=0,
        )


class _FakeWriteConn:
    def __init__(self):
        self.closed = False

    def close(self):
        self.closed = True


_HORIZON_YEAR_START = datetime(2026, 1, 1, tzinfo=UTC)


def _roomy_guard(**overrides):
    """A unit guard with room for anything (10 TB free, nothing grown) unless overridden."""
    from services.corpus_rerun_budget import UnitDiskGuard

    values = {
        "free_bytes_at_launch": 10**13,
        "max_disk_fraction": 0.7,
        "reserve_bytes": 50 * 10**9,
        "wal_bytes": 16 * 10**9,
        "stored_bytes_per_spool_byte": 0.37,
        "free_bytes": lambda: 10**13,
    }
    values.update(overrides)
    return UnitDiskGuard(**values)


def _jan1(year: int) -> datetime:
    return datetime(year, 1, 1, tzinfo=UTC)


class _BoundConn:
    """The two queries `compression_bound` makes for a timeframe the stage did not plan: does the
    writer hold a completed row for the tf under this code key, and the earliest market_data_ohlcv
    chunk. `fail` makes every query raise."""

    def __init__(self, completed_tfs=(), earliest=None, fail=False):
        self.completed_tfs = set(completed_tfs)
        self.earliest = earliest
        self.fail = fail
        self.queries: list[str] = []

    def cursor(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params=None):
        self.queries.append(sql)
        if self.fail:
            raise RuntimeError("provenance_batch unreadable")
        if "FROM provenance_batch" in sql:
            self._row = (1,) if params[2] in self.completed_tfs else None
        else:
            self._row = (self.earliest,)

    def fetchone(self):
        return self._row


def _bound_conn(plans, completed) -> _BoundConn:
    """The conn a stage over canned `plans` and seeded `completed` rows would read: the tfs with
    a completed unit, and the earliest unit start (the planner's own earliest range_start)."""
    units = [(tf, u.spec) for (_i, tf), plan in plans.items() for u in plan.units]
    return _BoundConn(
        completed_tfs={tf for tf, spec in units if spec.batch_key in completed},
        earliest=min((spec.range_start for _tf, spec in units), default=None),
    )


def _run_rebuild_stage(
    monkeypatch,
    tmp_path,
    plans: dict,
    *,
    completed=(),
    worker=None,
    bulk_load=None,
    symbols=("AAA", "BBB"),
    timeframes=("1d",),
    cfg_values=None,
    bound=_HORIZON_YEAR_START,
    bound_calls=None,
    real_bound=False,
    run_id=None,
    span=None,
    chunk_indices=None,
    disk_guard=None,
    table_bytes=None,
    tier=None,
):
    """Run run_rebuild_stage over canned group plans, a stub worker pool and a recording
    bulk_load; `compression_bound` returns `bound` and records its scope in `bound_calls`
    (or, with `real_bound`, runs for real over the canned plans and seeded completions).
    Returns (summary, pool, recorder, compress_calls)."""
    # batch key -> the completed provenance row (a bare key set: rows with no run)
    completed = (
        dict(completed)
        if isinstance(completed, dict)
        else {key: {"status": "completed"} for key in completed}
    )
    worker = worker if worker is not None else _stub_worker({})
    recorder = bulk_load if bulk_load is not None else _BulkLoadRecorder()
    pool = _InlinePool(worker)
    compress_calls: list = []

    monkeypatch.setattr(module, "_load_config_service", lambda conn: _StubCfg(cfg_values))
    monkeypatch.setattr(module, "build_feature_factory_config", lambda cfg: tma.CONFIG)
    monkeypatch.setattr(
        module,
        "corpus_universe",
        lambda conn, intraday=False: [
            c
            for c in _stub_contracts("compute_1d")
            if not intraday or tier is None or c.symbol in tier
        ],
    )
    monkeypatch.setattr(module, "filter_etf_contracts", lambda contracts, symbols: contracts)
    monkeypatch.setattr(module, "_fetch_bars_from_db", lambda *a, **k: [])
    monkeypatch.setattr(module, "build_cross_asset_series", lambda *a, **k: {})
    monkeypatch.setattr(module, "proven_starts", lambda conn, symbols: {})
    monkeypatch.setattr(module, "read_macro_basket", lambda conn, as_of, min_bars: SEEDED_BASKET)
    monkeypatch.setattr(
        module,
        "_plan_group",
        lambda conn, chunk_index, chunk, tf, horizon, code_key, apr, starts, basket_key: (
            None
            if plans.get((chunk_index, tf)) is None or not chunk
            else dataclasses.replace(plans[(chunk_index, tf)], chunk=tuple(chunk))
        ),
    )
    monkeypatch.setattr(
        module,
        "_completed_provenance_batch",
        lambda conn, spec: completed.get(spec.batch_key),
    )
    monkeypatch.setattr(module, "_make_worker_pool", lambda n, blas, **kw: pool)
    monkeypatch.setattr(module, "_bulk_load", recorder)
    monkeypatch.setattr(
        module, "psycopg", SimpleNamespace(connect=lambda url, **kwargs: _FakeWriteConn())
    )
    monkeypatch.setattr(
        module,
        "_compress_completed_chunks",
        lambda conn, table, before: compress_calls.append((table, before)) or 0,
    )
    real_compression_bound = module.compression_bound

    def _bound(conn, chunks, tfs, horizon, code_key, apr, starts, known, *, intraday, basket_key):
        if bound_calls is not None:
            bound_calls.append((list(chunks), list(tfs), dict(known)))
        if real_bound:
            return real_compression_bound(
                conn,
                chunks,
                tfs,
                horizon,
                code_key,
                apr,
                starts,
                known,
                intraday=intraday,
                basket_key=basket_key,
            )
        return bound

    monkeypatch.setattr(module, "compression_bound", _bound)
    monkeypatch.setattr(
        module, "feature_table_bytes", table_bytes if table_bytes is not None else lambda c: 0
    )
    summary = module.run_rebuild_stage(
        settings=SimpleNamespace(database_url="postgresql://fake"),
        symbols=list(symbols) if symbols is not None else None,
        db_conn=_bound_conn(plans, completed),
        n_workers=1,
        timeframes=list(timeframes) if timeframes is not None else None,
        horizon=datetime(2026, 10, 1, tzinfo=UTC),
        spool_root=tmp_path / "spool",
        run_id=run_id,
        span=span,
        chunk_indices=chunk_indices,
        disk_guard=disk_guard if disk_guard is not None else _roomy_guard(),
    )
    return summary, pool, recorder, compress_calls


_YEAR_2020 = (datetime(2020, 1, 1, tzinfo=UTC), datetime(2021, 1, 1, tzinfo=UTC))
_YEAR_2021 = (datetime(2021, 1, 1, tzinfo=UTC), datetime(2022, 1, 1, tzinfo=UTC))
# Distinct units are distinct years: two units of one group never share an identity.
_YEAR = _YEAR_2020


def test_resume_loads_only_the_incomplete_units(monkeypatch, tmp_path):
    """u1 completed in provenance_batch: the group still dispatches (u2 is pending), but only
    u2 is spooled and loaded."""
    u1, u2 = _unit_spec(*_YEAR_2020), _unit_spec(*_YEAR_2021)
    plan = _group_plan("1d", [u1, u2])
    summary, pool, recorder, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, {(0, "1d"): plan}, completed={u1.batch_key}
    )
    assert len(pool.dispatched) == 3  # one worker per symbol of the single chunk
    assert recorder.load_order == [u2.batch_key]
    # The writer clamps whole columns upstream; bulk_load is told and skips its per-row clamp.
    assert recorder.preclamped_by_key[u2.batch_key] is True
    assert summary["units_total"] == 2
    assert summary["units_skipped"] == 1
    assert summary["units_loaded"] == 1
    assert summary["rows_loaded"] == len(recorder.rows_by_key[u2.batch_key])


def test_a_fully_completed_group_dispatches_no_worker_and_issues_no_copy(monkeypatch, tmp_path):
    u1 = _unit_spec(*_YEAR)
    plan = _group_plan("1d", [u1])
    summary, pool, recorder, compress_calls = _run_rebuild_stage(
        monkeypatch, tmp_path, {(0, "1d"): plan}, completed={u1.batch_key}
    )
    assert pool.dispatched == []
    assert recorder.load_order == []
    assert summary["units_skipped"] == 1
    assert summary["units_loaded"] == 0
    assert compress_calls == []  # a --symbols stage defers compression


def test_unit_row_bound_refuses_before_any_write(monkeypatch, tmp_path):
    """A unit whose spooled rows exceed infra.feature_factory.max_unit_rows raises, naming the
    unit and the counts, before any bulk_load (todo 339's guard)."""
    u1 = _unit_spec(*_YEAR)
    plan = _group_plan("1d", [u1])
    worker = _stub_worker({"AAA": {0: [datetime(2020, 3, 1, tzinfo=UTC)] * 11}})
    with pytest.raises(ValueError, match="above"):
        _run_rebuild_stage(
            monkeypatch,
            tmp_path,
            {(0, "1d"): plan},
            worker=worker,
            cfg_values={"infra.feature_factory.max_unit_rows": 10},
        )


def test_multi_symbol_unit_merges_interleaved_spools_in_time_order(monkeypatch, tmp_path):
    """The per-symbol spools are deliberately out of order across symbols; heapq.merge must
    hand bulk_load one non-decreasing stream (the recorder asserts it too)."""
    u1 = _unit_spec(*_YEAR)
    plan = _group_plan("1d", [u1])
    worker = _stub_worker(
        {
            "AAA": {0: [datetime(2020, 3, 2, tzinfo=UTC), datetime(2020, 3, 4, tzinfo=UTC)]},
            "BBB": {0: [datetime(2020, 3, 1, tzinfo=UTC), datetime(2020, 3, 3, tzinfo=UTC)]},
        }
    )
    _summary, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, {(0, "1d"): plan}, worker=worker
    )
    rows = recorder.rows_by_key[u1.batch_key]
    times = [r[2] for r in rows]
    assert times == sorted(times)
    assert len(rows) == 4


def test_one_failed_unit_does_not_block_its_group(monkeypatch, tmp_path):
    """Unit 1's COPY fails: its provenance row is left failed by bulk_load, unit 2 still
    loads, and the summary counts one failed unit."""
    u1, u2 = _unit_spec(*_YEAR_2020), _unit_spec(*_YEAR_2021)
    plan = _group_plan("1d", [u1, u2])
    summary, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        {(0, "1d"): plan},
        bulk_load=_BulkLoadRecorder(fail_keys={u1.batch_key}),
    )
    assert recorder.load_order == [u1.batch_key, u2.batch_key]
    assert summary["units_failed"] == 1
    assert summary["units_loaded"] == 1
    assert summary["failed_units"][0]["batch_key"] == u1.batch_key


def test_spool_row_count_mismatch_raises_loudly(monkeypatch, tmp_path):
    u1 = _unit_spec(*_YEAR)
    plan = _group_plan("1d", [u1])
    recorder = _BulkLoadRecorder(wrong_counts={u1.batch_key: 999})
    with pytest.raises(RuntimeError, match="declared"):
        _run_rebuild_stage(monkeypatch, tmp_path, {(0, "1d"): plan}, bulk_load=recorder)


def test_every_stage_compresses_up_to_the_full_scope_bound(monkeypatch, tmp_path):
    """Compression runs at every stage end, whatever the invocation's scope (todo 584 item 4):
    chunks ending at or before `compression_bound` compress. The bound sees the full universe's
    chunks and every APR target tf, never the --symbols/--tf scope, and receives the stage's own
    groups with each unit's completion so it plans nothing twice."""
    u1, u2 = _unit_spec(*_YEAR_2020), _unit_spec(*_YEAR_2021)
    plan = _group_plan("1d", [u1, u2])

    bound_calls: list = []
    clean, _pool, _rec, calls = _run_rebuild_stage(
        monkeypatch, tmp_path, {(0, "1d"): plan}, symbols=None, bound_calls=bound_calls
    )
    assert calls == [("feature_vectors", _HORIZON_YEAR_START)]
    assert clean["compression"] == "done"
    [(chunks, tfs, known)] = bound_calls
    assert tfs == ["5m", "15m", "1h", "1d"]
    assert [s for chunk in chunks for s in chunk] == ["AAA", "BBB", "CCC"]
    assert list(known.values()) == [[(u1.range_start, True), (u2.range_start, True)]]

    pending = datetime(2019, 3, 4, tzinfo=UTC)
    bound_calls.clear()
    held, _pool, _rec, calls = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        {(0, "1d"): plan},
        symbols=None,
        bulk_load=_BulkLoadRecorder(fail_keys={u1.batch_key}),
        bound=pending,
        bound_calls=bound_calls,
    )
    assert list(bound_calls[0][2].values()) == [[(u1.range_start, False), (u2.range_start, True)]]
    assert calls == [("feature_vectors", pending)]
    assert held["compression"] == "partial: units pending"
    assert held["compressed_before"] == "2019-03-04T00:00:00Z"

    # A failed unit in the horizon year cannot lower the bound, but the stage is not "done".
    failed, _pool, _rec, calls = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        {(0, "1d"): plan},
        symbols=None,
        bulk_load=_BulkLoadRecorder(fail_keys={u1.batch_key}),
    )
    assert calls == [("feature_vectors", _HORIZON_YEAR_START)]
    assert failed["compression"] == "partial: units pending"

    bound_calls.clear()
    scoped, _pool, _rec, calls = _run_rebuild_stage(
        monkeypatch, tmp_path, {(0, "1d"): plan}, symbols=("AAA",), bound_calls=bound_calls
    )
    assert calls == [] and bound_calls == []
    assert scoped["compression"].startswith("deferred: --symbols")


def test_the_apr_switch_turns_stage_compression_off(monkeypatch, tmp_path):
    plan = _group_plan("1d", [_unit_spec(*_YEAR_2020)])
    summary, _pool, _rec, calls = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        {(0, "1d"): plan},
        symbols=None,
        cfg_values={"infra.bulk_load.compress_on_complete": False},
    )
    assert calls == []
    assert summary["compression"].startswith("off")


def test_compression_bound_is_the_earliest_uncompleted_unit_of_the_full_scope(monkeypatch):
    """Known groups are taken as given; an out-of-scope group with a completed unit is planned and
    its units checked by batch_key (the planner's own completion test)."""
    done, open_ = _unit_spec(*_YEAR_2020), _unit_spec(*_YEAR_2021)
    planned_calls: list = []

    def plan_group(conn, chunk_index, chunk, tf, horizon, code_key, apr, starts, basket_key):
        planned_calls.append((chunk, tf))
        return _group_plan(tf, [done, open_]) if tf == "5m" else None

    monkeypatch.setattr(module, "_plan_group", plan_group)
    monkeypatch.setattr(
        module,
        "_completed_provenance_batch",
        lambda conn, spec: {"status": "completed"} if spec.batch_key == done.batch_key else None,
    )
    chunk = ("AAA", "BBB")
    horizon = datetime(2026, 10, 1, tzinfo=UTC)
    known = {(chunk, "1d"): [(datetime(2000, 1, 1, tzinfo=UTC), True)]}
    conn = _BoundConn(completed_tfs={"5m"}, earliest=None)  # 1h: no bars, planned as before
    args = (conn, [chunk], ["1d", "5m", "1h"], horizon, "k" * 64, {}, {})
    assert (
        module.compression_bound(*args, known, intraday=frozenset(chunk), basket_key=BASKET_KEY)
        == open_.range_start
    )
    assert planned_calls == [(chunk, "5m"), (chunk, "1h")]

    known[(chunk, "1d")] = [(datetime(2000, 1, 1, tzinfo=UTC), False)]
    assert module.compression_bound(
        *args, known, intraday=frozenset(chunk), basket_key=BASKET_KEY
    ) == datetime(2000, 1, 1, tzinfo=UTC)

    monkeypatch.setattr(module, "_plan_group", lambda *a: None)
    known[(chunk, "1d")] = [(datetime(2000, 1, 1, tzinfo=UTC), True)]
    assert (
        module.compression_bound(*args, known, intraday=frozenset(chunk), basket_key=BASKET_KEY)
        == _HORIZON_YEAR_START
    )


def _reference_bound(conn, chunks, tfs, horizon, code_key, known):
    """The bound before todo 682: every group outside `known` is planned and each unit's
    completion read. The new shortcut must never return a later instant than this."""
    bound = module.open_chunk_floor(horizon)
    for index, chunk in enumerate(chunks):
        for tf in tfs:
            units = known.get((chunk, tf))
            if units is None:
                plan = module._plan_group(
                    conn, index, chunk, tf, horizon, code_key, {}, {}, BASKET_KEY
                )
                units = (
                    []
                    if plan is None
                    else [
                        (
                            u.spec.range_start,
                            module._completed_provenance_batch(conn, u.spec) is not None,
                        )
                        for u in plan.units
                    ]
                )
            bound = min([bound] + [start for start, completed in units if not completed])
    return bound


_SCOPE_CHUNK = ("AAA", "BBB")


@pytest.mark.parametrize(
    ("name", "completed_tfs", "earliest", "known_1d", "expect_planned", "expect_equal"),
    [
        # a tf with no completed row: not planned; bound is the corpus's first year (never later)
        ("untouched", set(), _jan1(2015), [(_jan1(2010), True)], False, True),
        ("untouched, earlier chunk", set(), _jan1(2003), [(_jan1(2010), True)], False, False),
        # partial completion: the tf is planned exactly as before
        ("partial", {"5m"}, _jan1(2003), [(_jan1(2010), True)], True, True),
        # an in-scope pending unit earlier than the out-of-scope tf's first unit
        ("in-scope pending earlier", set(), _jan1(2015), [(_jan1(2012), False)], False, True),
        (
            "in-scope pending earlier, earlier chunk",
            set(),
            _jan1(2003),
            [(_jan1(2012), False)],
            False,
            False,
        ),
    ],
)
def test_the_untouched_tf_shortcut_is_never_later_than_planning(
    monkeypatch, name, completed_tfs, earliest, known_1d, expect_planned, expect_equal
):
    """Todo 682: new_bound <= old_bound in every case, and equal whenever the tf is planned or the
    earliest chunk is the planner's own first unit."""
    units_5m = [_unit_spec(_jan1(y), _jan1(y + 1), "5m", _SCOPE_CHUNK) for y in (2015, 2016)]
    done_keys = {units_5m[0].batch_key} if "5m" in completed_tfs else set()
    planned: list = []

    def plan_group(conn, chunk_index, chunk, tf, horizon, code_key, apr, starts, basket_key):
        planned.append(tf)
        return _group_plan("5m", units_5m, _SCOPE_CHUNK) if tf == "5m" else None

    monkeypatch.setattr(module, "_plan_group", plan_group)
    monkeypatch.setattr(
        module,
        "_completed_provenance_batch",
        lambda conn, spec: {"status": "completed"} if spec.batch_key in done_keys else None,
    )
    horizon = datetime(2026, 10, 1, tzinfo=UTC)
    known = {(_SCOPE_CHUNK, "1d"): known_1d}
    conn = _BoundConn(completed_tfs=completed_tfs, earliest=earliest)
    args = (conn, [_SCOPE_CHUNK], ["1d", "5m"], horizon, "k" * 64)
    old = _reference_bound(conn, *args[1:], known)
    planned.clear()
    new = module.compression_bound(
        *args, {}, {}, known, intraday=frozenset(_SCOPE_CHUNK), basket_key=BASKET_KEY
    )
    assert new <= old, name
    assert (new == old) is expect_equal, name
    assert ("5m" in planned) is expect_planned, name


def test_a_failed_provenance_query_raises_instead_of_taking_the_shortcut(monkeypatch):
    monkeypatch.setattr(module, "_plan_group", lambda *a: pytest.fail("planned instead of raising"))
    with pytest.raises(RuntimeError, match="provenance_batch unreadable"):
        module.compression_bound(
            _BoundConn(fail=True),
            [_SCOPE_CHUNK],
            ["1d", "5m"],
            datetime(2026, 10, 1, tzinfo=UTC),
            "k" * 64,
            {},
            {},
            {(_SCOPE_CHUNK, "1d"): [(_jan1(2010), True)]},
            intraday=frozenset(_SCOPE_CHUNK),
            basket_key=BASKET_KEY,
        )


# ---------------------------------------------------------------------------
# 186-30: run_id, the intraday span and chunk_indices are execution filters only
# ---------------------------------------------------------------------------

_RUN = "1b4e28ba-2fa1-11d2-883f-0016d3cca427"
_INTRADAY = ("5m", "15m", "1h")
_SPAN_YEARS = range(2010, 2016)  # six yearly intraday units per tf


_SPAN_1 = (_jan1(2010), _jan1(2012))
_SPAN_2 = (_jan1(2012), _jan1(2014))
_SPAN_3 = (_jan1(2014), _jan1(2027))


def _span_plans(chunks=(("AAA", "BBB", "CCC"),)) -> dict:
    """(chunk_index, tf) -> plan: yearly intraday units 2010-2015 and one whole-history 1d unit,
    per symbol chunk."""
    plans = {}
    for index, chunk in enumerate(chunks):
        for tf in _INTRADAY:
            specs = [_unit_spec(_jan1(y), _jan1(y + 1), tf, chunk) for y in _SPAN_YEARS]
            plans[(index, tf)] = _group_plan(tf, specs, chunk, index)
        daily = [_unit_spec(_jan1(2010), datetime(2026, 10, 1, tzinfo=UTC), "1d", chunk)]
        plans[(index, "1d")] = _group_plan("1d", daily, chunk, index)
    return plans


def _keys(plans: dict, tfs, years=None, chunk_index=None) -> set[str]:
    return {
        u.spec.batch_key
        for (index, tf), plan in plans.items()
        if tf in tfs and (chunk_index is None or index == chunk_index)
        for u in plan.units
        if years is None or u.spec.range_start.year in years
    }


def test_spans_partitioning_the_history_execute_every_intraday_unit_exactly_once(
    monkeypatch, tmp_path
):
    plans = _span_plans()
    loaded: list[str] = []
    for span in (_SPAN_1, _SPAN_2, _SPAN_3):
        summary, _pool, recorder, _ = _run_rebuild_stage(
            monkeypatch, tmp_path, plans, timeframes=_INTRADAY, span=span, run_id=_RUN
        )
        in_span = {
            u.spec.batch_key
            for (_i, tf), plan in plans.items()
            if tf in _INTRADAY
            for u in plan.units
            if span[0] <= u.spec.range_start < span[1]
        }
        assert set(recorder.load_order) == in_span
        assert summary["units_total"] == len(in_span)
        assert summary["units_out_of_scope"] == 3 * len(_SPAN_YEARS) - len(in_span)
        assert {spec.run_id for spec in recorder.specs} == {_RUN}
        loaded += recorder.load_order
    assert sorted(loaded) == sorted(_keys(plans, _INTRADAY))
    assert len(loaded) == len(set(loaded))


@pytest.mark.parametrize(
    "span",
    [
        (datetime(2012, 1, 2, tzinfo=UTC), _jan1(2014)),
        (_jan1(2012), datetime(2014, 1, 1, 5, tzinfo=UTC)),
        (datetime(2012, 1, 1), _jan1(2014)),  # naive
        (_jan1(2014), _jan1(2012)),
    ],
)
def test_a_span_off_jan_1_utc_or_reversed_is_refused(monkeypatch, tmp_path, span):
    with pytest.raises(ValueError, match="span"):
        _run_rebuild_stage(monkeypatch, tmp_path, _span_plans(), timeframes=_INTRADAY, span=span)


def test_a_span_on_a_stage_holding_1d_is_refused(monkeypatch, tmp_path):
    for timeframes in (("1d",), ("1h", "1d")):
        with pytest.raises(ValueError, match="intraday"):
            _run_rebuild_stage(
                monkeypatch, tmp_path, _span_plans(), timeframes=timeframes, span=_SPAN_2
            )


def test_span_2_compresses_up_to_its_end_with_span_1_complete_and_span_3_not_started(
    monkeypatch, tmp_path
):
    """Blocker 1: span 1's units for every tf (and the whole-history 1d unit) are completed in
    provenance_batch, span 3 has not started. Running span 2 for every intraday tf moves the
    compression bound to span 2's end: every chunk ending at or before it compresses
    (_CHUNKS_TO_COMPRESS_SQL: range_end <= bound) and the chunk straddling the span 2 / span 3
    boundary waits. The known map holds span 1 and span 3 with their own provenance states."""
    plans = _span_plans()
    span_1_done = _keys(plans, _INTRADAY, years={2010, 2011}) | _keys(plans, ("1d",))
    bound_calls: list = []
    summary, _pool, recorder, calls = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        plans,
        completed=span_1_done,
        symbols=None,
        timeframes=_INTRADAY,
        span=_SPAN_2,
        real_bound=True,
        bound_calls=bound_calls,
    )
    assert set(recorder.load_order) == _keys(plans, _INTRADAY, years={2012, 2013})
    assert calls == [("feature_vectors", _SPAN_2[1])]
    assert summary["compression"] == "partial: units pending"
    [(_chunks, _tfs, known)] = bound_calls
    for (_chunk, tf), units in known.items():
        for range_start, completed in units:
            # span 1 completed because its rows say so, span 2 because this run loaded it,
            # span 3 pending: nothing assumed for the filtered-out spans
            assert completed == (range_start < _SPAN_2[1]), (tf, range_start)


def test_with_span_1_not_completed_nothing_past_its_first_unit_compresses(monkeypatch, tmp_path):
    """The negative case: span 1's rows are seeded failed (not completed), so a span 2 run must
    not treat the filtered-out span 1 as done; the bound stays at span 1's earliest pending
    range_start."""
    plans = _span_plans()
    summary, _pool, _recorder, calls = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        plans,
        completed=_keys(plans, ("1d",)),
        symbols=None,
        timeframes=_INTRADAY,
        span=_SPAN_2,
        real_bound=True,
    )
    assert calls == [("feature_vectors", _SPAN_1[0])]
    assert summary["compressed_before"] == "2010-01-01T00:00:00Z"


def test_chunk_indices_execute_one_chunk_with_the_full_stage_identities(monkeypatch, tmp_path):
    """chunk_indices=[0] (the 186-31 pilot of stage_1d) loads exactly chunk 0's units of the full
    stage, and every other chunk is still planned and consulted: the known map holds each with
    its provenance-derived state."""
    chunks = (("AAA",), ("BBB",), ("CCC",))
    plans = _span_plans(chunks)
    cfg = {"infra.feature_factory.rebuild_symbols_per_chunk": 1}
    chunk_2_done = _keys(plans, ("1d",), chunk_index=2)

    _full, _pool, full_rec, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, plans, symbols=None, timeframes=("1d",), cfg_values=cfg
    )
    bound_calls: list = []
    summary, pool, recorder, _ = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        plans,
        completed=chunk_2_done,
        symbols=None,
        timeframes=("1d",),
        cfg_values=cfg,
        chunk_indices=[0],
        run_id=_RUN,
        bound_calls=bound_calls,
    )
    chunk_0 = _keys(plans, ("1d",), chunk_index=0)
    assert set(recorder.load_order) == chunk_0
    assert chunk_0 <= set(full_rec.load_order)
    assert pool.dispatched == ["AAA"]
    assert [spec.run_id for spec in recorder.specs] == [_RUN]
    assert summary["units_total"] == 1 and summary["units_out_of_scope"] == 2
    [(_chunks, _tfs, known)] = bound_calls
    assert {chunk: units for (chunk, _tf), units in known.items()} == {
        ("AAA",): [(_jan1(2010), True)],  # loaded by this run
        ("BBB",): [(_jan1(2010), False)],  # filtered out, no completed row
        ("CCC",): [(_jan1(2010), True)],  # filtered out, completed by its own row
    }


@pytest.mark.parametrize("indices", [[], [3], [-1]])
def test_chunk_indices_outside_the_chunking_are_refused(monkeypatch, tmp_path, indices):
    with pytest.raises(ValueError, match="chunk_indices"):
        _run_rebuild_stage(
            monkeypatch,
            tmp_path,
            _span_plans(),
            timeframes=("1d",),
            cfg_values={"infra.feature_factory.rebuild_symbols_per_chunk": 1},
            chunk_indices=indices,
        )


def test_without_a_run_the_specs_carry_no_run_id(monkeypatch, tmp_path):
    _summary, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, _span_plans(), timeframes=("1d",)
    )
    assert recorder.specs and {spec.run_id for spec in recorder.specs} == {None}


# ---------------------------------------------------------------------------
# 186-31: the unit disk guard, the measured ratios, the scope and the adopted units
# ---------------------------------------------------------------------------

_GUARD_TFS = ("1h", "15m", "1d")


def _three_groups() -> tuple[dict, list]:
    """One unit per group for (chunk 0, 1h), (chunk 0, 15m) and (chunk 0, 1d)."""
    chunk = ("AAA", "BBB", "CCC")
    specs = {tf: _unit_spec(*_YEAR, tf, chunk) for tf in _GUARD_TFS}
    plans = {(0, tf): _group_plan(tf, [spec], chunk) for tf, spec in specs.items()}
    return plans, [specs[tf] for tf in _GUARD_TFS]


def _rows_worker():
    when = datetime(2020, 3, 1, tzinfo=UTC)
    return _stub_worker({s: {0: [when, when + timedelta(days=1)]} for s in ("AAA", "BBB", "CCC")})


def test_a_unit_past_the_fraction_limit_is_refused_before_any_write_and_resumes_with_room(
    monkeypatch, tmp_path
):
    """Growth since launch 680 GB of a 700 GB limit: a unit projecting more than the 20 GB left
    (less the WAL) is refused before bulk_load (no provenance row), the stage stops dispatching,
    the abandoned group's unit stays pending, compression still runs; a resume with room loads
    every unit."""
    plans, specs = _three_groups()
    tight = _roomy_guard(
        free_bytes_at_launch=10**12,
        wal_bytes=10 * 10**9,
        stored_bytes_per_spool_byte=10**7,  # a few KB of spool projects tens of GB
        free_bytes=lambda: 10**12 - 680 * 10**9,
    )
    summary, pool, recorder, compress_calls = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        plans,
        worker=_rows_worker(),
        symbols=None,
        timeframes=_GUARD_TFS,
        disk_guard=tight,
    )
    assert recorder.load_order == []  # no COPY, so no provenance row for any unit
    assert len(pool.dispatched) == 6  # the third group was never dispatched
    assert summary["units_failed"] == 1 and summary["units_abandoned"] == 1
    refused = summary["failed_units"][0]
    assert refused["reason"] == "disk_guard" and refused["breached"] == "fraction_limit"
    assert refused["batch_key"] in {s.batch_key for s in specs}
    assert summary["disk_refused"]["growth_since_launch_bytes"] == 680 * 10**9
    assert len(compress_calls) == 1  # the stage's compression still ran
    assert summary["compression"] == "partial: units pending"

    resumed, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, plans, worker=_rows_worker(), symbols=None, timeframes=_GUARD_TFS
    )
    assert sorted(recorder.load_order) == sorted(s.batch_key for s in specs)
    assert resumed["units_failed"] == 0 and resumed["disk_refused"] is None


def test_the_reserve_refuses_a_unit_even_inside_the_fraction_limit(monkeypatch, tmp_path):
    plans, _specs = _three_groups()
    low = _roomy_guard(
        free_bytes_at_launch=10**12,
        max_disk_fraction=0.9,
        reserve_bytes=500 * 10**9,
        free_bytes=lambda: 520 * 10**9,  # 480 GB grown of a 900 GB limit; 20 GB above reserve
        wal_bytes=16 * 10**9,
        stored_bytes_per_spool_byte=10**7,
    )
    summary, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, plans, worker=_rows_worker(), timeframes=_GUARD_TFS, disk_guard=low
    )
    assert recorder.load_order == [] and summary["disk_refused"]["breached"] == "reserve"


def test_each_load_measures_bytes_per_row_and_the_stored_per_spool_ratio(monkeypatch, tmp_path):
    """The table grows 6 MB per loaded unit (6 rows): 1 MB per row; the largest ratio over the
    spool bytes reaches the summary and tightens the guard."""
    plans, _specs = _three_groups()
    sizes = iter(range(0, 10**9, 3 * 10**6))  # before/after pairs grow by 6 MB per unit
    guard = _roomy_guard()
    summary, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        plans,
        worker=_rows_worker(),
        timeframes=_GUARD_TFS,
        disk_guard=guard,
        table_bytes=lambda conn: next(sizes) * 2,
    )
    assert len(recorder.load_order) == 3
    assert summary["bytes_per_row_max"] == pytest.approx(10**6)
    assert summary["stored_per_spool_max"] > 0.37
    assert guard.stored_bytes_per_spool_byte == summary["stored_per_spool_max"]


def test_the_scope_lists_its_units_and_adopts_those_completed_under_another_run(
    monkeypatch, tmp_path
):
    plans, specs = _three_groups()
    other = "6fa459ea-ee8a-3ca4-894e-db77e160355e"
    rows = {
        specs[0].batch_key: {"status": "completed", "run_id": other},
        specs[1].batch_key: {"status": "completed", "run_id": _RUN},
    }
    summary, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        plans,
        completed=rows,
        worker=_rows_worker(),
        timeframes=_GUARD_TFS,
        run_id=_RUN,
    )
    assert sorted(summary["scope_batch_keys"]) == sorted(s.batch_key for s in specs)
    assert summary["adopted"] == [
        {
            "unit_key": specs[0].unit_key,
            "batch_key": specs[0].batch_key,
            "adopted_from_run_id": other,
        }
    ]
    assert recorder.load_order == [specs[2].batch_key]


def test_the_budget_module_does_no_io():
    """The guard module stays pure: no database, filesystem or process call."""
    import services.corpus_rerun_budget as budget

    source = Path(budget.__file__).read_text()
    for forbidden in ("psycopg", "import os", "shutil", "subprocess", "open("):
        assert forbidden not in source, forbidden


def test_feature_vectors_is_written_only_through_bulk_load():
    """D-28/D-24: the module holds no raw INSERT/UPDATE/COPY against feature_vectors (source
    grep); every row goes through bulk_load."""
    import re

    source = Path(module.__file__).read_text()
    pattern = re.compile(r"(INSERT INTO|UPDATE|COPY)\s+feature_vectors([^_]|$)")
    hits = [
        line
        for line in source.splitlines()
        if pattern.search(line) and not line.lstrip().startswith("#")
    ]
    assert hits == []


def test_regime_comes_from_the_registry_in_the_same_pass():
    """R-10: the stage never imports regime_writer and never issues an UPDATE; the regime
    columns come out of the one compute_kernels call."""
    source = Path(module.__file__).read_text()
    assert "regime_writer" not in source
    assert "compute_kernels(" in source
    # The regime columns are outputs of the same compute_kernels call as the numerics: the
    # worker builds every column of a series from the one call (see _compute_series_columns).
    outputs = list(feature_vectors_output_columns())
    assert "regime" in outputs and "regime_volatility" in outputs
    worker_source = inspect.getsource(module._compute_series_columns)
    assert worker_source.count("compute_kernels(") == 1


def test_no_legacy_row_builder_or_validator_on_the_rebuild_path():
    """The legacy row builders raise on NaN, so an early-history row would abort a unit; the
    v2 row builder is the only row constructor here."""
    source = Path(module.__file__).read_text()
    for forbidden in ("validate_feature_vector", "build_feature_vector_row"):
        assert forbidden not in source, forbidden


def test_refresh_flag_is_gone():
    """The old compute stage's recompute flag has no meaning on an append-only rebuild."""
    source = Path(module.__file__).read_text()
    assert "--refresh" not in source
    assert "--pipeline-version" not in source


# ---------------------------------------------------------------------------
# The rebuild worker over real synthetic compute (no database): bounded payload,
# cache-independence, early-history macro NULL.
# ---------------------------------------------------------------------------


class _ServerCursor:
    """The named server cursor _fetch_bar_arrays reads through."""

    def __init__(self, rows):
        self._rows = list(rows)
        self.itersize = 1

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params):
        pass

    def fetchmany(self, n):
        out, self._rows = self._rows[:n], self._rows[n:]
        return out


class _ListCursor:
    def __init__(self, rows):
        self._rows = list(rows)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, sql, params):
        pass

    def fetchall(self):
        return self._rows


class _WorkerConn:
    """Serves the worker's two read shapes: the named server cursor over the tf's bars, and
    the plain cursor's fetchall over the 1d, dividend and htf fetches, in call order."""

    def __init__(self, tf_rows, list_fetches):
        self._tf_rows = tf_rows
        self._list_fetches = list(list_fetches)

    def cursor(self, name=None):
        if name is not None:
            return _ServerCursor(self._tf_rows)
        assert self._list_fetches, "unexpected plain-cursor fetch"
        return _ListCursor(self._list_fetches.pop(0))

    def close(self):
        pass


def _bar_tuples(bars: list[dict]) -> list[tuple]:
    return [
        (b["ts"], b["open"], b["high"], b["low"], b["close"], b["volume"], "alpaca", "sip_rth")
        for b in bars
    ]


def _bar_arrays(bars: list[dict]):
    times = [b["ts"] for b in bars]
    arrays = {
        "ts": np.array([bar_ts_ns(t) for t in times], dtype=np.int64),
        **{
            name: np.array([float(b[name]) for b in bars])
            for name in ("open", "high", "low", "close", "volume")
        },
        "volume_basis": constant_volume_basis(len(times)),
    }
    return arrays, times


def _rebuild_config():
    """tma.CONFIG with the regime kernels' HMM loaded (the stage builds it through
    build_feature_factory_config, which merges HmmConfig.from_values in production)."""
    from src.intelligence.features.kernels._hmm import HmmConfig
    from tests.unit.intelligence.regime_kernel_fixtures import SMALL_HMM_APR

    return dataclasses.replace(tma.CONFIG, hmm=HmmConfig.from_values(SMALL_HMM_APR.get))


# The cache-backed columns left after todo 44 group 3 (the five bar statistics and their two
# products are daily-record columns now).
_CACHE_BACKED_COLUMNS = ("above_wk_vwap",)


def _macro_column_indices() -> dict[str, int]:
    names = feature_vectors_numeric_columns()
    return {
        name: names.index(name)
        for name in (
            "vix_z",
            "flight_quality",
            "yield_slope_z",
            "tip_tlt_ret_z",
            "hyg_lqd_ret_z",
            "equity_beta_z",
            "rate_beta_z",
        )
    }


def test_rebuild_reads_cache_backed_columns_from_the_registry(monkeypatch, tmp_path):
    """The cache-backed columns come out of the one compute_kernels call from the series
    start: a deliberately pre-warmed FeatureCache (sentinel values) is never consulted -- the
    worker takes no cache argument, and a pre-warmed cache cannot change a row."""
    bars = tma._intraday()
    daily = tma._daily_bars()
    late = {s: series[tma.TARGET_SESSION :] for s, series in daily.items()}
    cross = build_cross_asset_series(*(late[s] for s in CROSS_ASSET_SYMBOLS), _rebuild_config())
    beta = build_symbol_beta_series(
        late[tma.SYMBOL], late["SPY"], late["TLT"], tma.SYMBOL, _rebuild_config(), *BETA_SYMBOLS
    )

    prewarmed = FeatureCache()
    prewarmed.above_wk_vwap = 1.0
    assert prewarmed.above_wk_vwap == 1.0  # the sentinel cache exists and is never passed on

    arrays, times = _bar_arrays(bars)
    horizon = times[-1] + timedelta(days=2)
    conn = _WorkerConn(
        _bar_tuples(bars),
        [_bar_tuples(late[tma.SYMBOL]), [], [], []],  # symbol 1d, div coverage, div amounts, htf 1h
    )
    monkeypatch.setattr(module.psycopg, "connect", lambda url: conn)
    unit_ranges = [(0, (times[0], horizon))]
    module._rebuild_worker_init(cross, late["SPY"], late["TLT"])
    payload = module._rebuild_worker(
        (
            tma.SYMBOL,
            "5m",
            "postgresql://fake",
            _rebuild_config(),
            horizon,
            unit_ranges,
            str(tmp_path),
            100,
            module.NO_FLOOR,
            SEEDED_BASKET,
        )
    )
    assert payload["error"] is None, payload["error"]
    assert payload["symbol"] == tma.SYMBOL
    # Bounded payload (todo 339): paths and counts only, no row tuples -- and its size does
    # not grow with the series even though one block is a tenth of the series.
    assert set(payload) == {"symbol", "units", "error"}
    unit_payload = payload["units"][0]
    assert set(unit_payload) == {"path", "rows", "stats"}  # stats: object presence counts
    assert unit_payload["rows"] > 100  # several blocks were spooled
    assert len(str(payload)) < 4096
    spool_path = Path(unit_payload["path"])
    assert spool_path.exists()

    # Expected values: the same externals through one compute_kernels call from series start.
    inputs = module._series_kernel_inputs(
        tma.SYMBOL, "5m", arrays, _rebuild_config(), cross, beta, [], basket=SEEDED_BASKET
    )
    out = compute_kernels(
        default_registry(),
        inputs,
        _rebuild_config(),
        outputs=list(feature_vectors_output_columns()),
    )
    names = feature_vectors_numeric_columns()
    spooled: dict[str, list[tuple[int, float]]] = {c: [] for c in _CACHE_BACKED_COLUMNS}
    for row in module.read_spool_rows(spool_path):
        bar_index = int(np.searchsorted(arrays["ts"], bar_ts_ns(row[2])))
        assert arrays["ts"][bar_index] == bar_ts_ns(row[2])
        for c in _CACHE_BACKED_COLUMNS:
            v = row[5 + names.index(c)]
            if v is not None:
                spooled[c].append((bar_index, v))
    for c in _CACHE_BACKED_COLUMNS:
        pairs = spooled[c]
        assert pairs, f"{c} spooled no values"
        for bar_index, v in pairs:
            expected = np.float32(out[c][bar_index])
            assert v == pytest.approx(float(expected), rel=1e-6, abs=1e-9), (
                c,
                bar_index,
                v,
                expected,
            )


def test_early_macro_nan_is_spooled_as_null_and_does_not_raise(monkeypatch, tmp_path):
    """Rows before the first daily record carry NaN macro columns; the spool writes them as
    empty fields (NULL after COPY), never the text NaN, and nothing raises."""
    bars = tma._intraday()
    daily = tma._daily_bars()
    late = {s: series[tma.TARGET_SESSION :] for s, series in daily.items()}
    cross = build_cross_asset_series(*(late[s] for s in CROSS_ASSET_SYMBOLS), _rebuild_config())
    beta = build_symbol_beta_series(
        late[tma.SYMBOL], late["SPY"], late["TLT"], tma.SYMBOL, _rebuild_config(), *BETA_SYMBOLS
    )
    arrays, times = _bar_arrays(bars)
    inputs = module._series_kernel_inputs(
        tma.SYMBOL, "5m", arrays, _rebuild_config(), cross, beta, [], basket=SEEDED_BASKET
    )
    series = module._compute_series_columns(inputs, _rebuild_config())

    path = tmp_path / "unit0-QQQ.csv"
    written = module._write_unit_spool(
        path,
        tma.SYMBOL,
        "5m",
        arrays["ts"],
        times,
        series,
        times[0],
        times[-1] + timedelta(minutes=5),
        0,  # include the warmup rows: this test is about them
        100,
    )
    assert written > 0
    lines = path.read_text().splitlines()
    assert not any("NaN" in line or "nan" in line for line in lines)
    n_early = tma.BARS_PER_SESSION * (tma.TARGET_SESSION - tma.INTRADAY_SESSIONS.start)
    names = feature_vectors_numeric_columns()
    macro_at = _macro_column_indices()
    early = [line.split(",") for line in lines[:n_early]]
    for cells in early:
        for name, j in macro_at.items():
            assert cells[5 + j] == "", (name, cells[2])
    # The spool row builder is the only row constructor on this path (the legacy validator
    # would have raised on the first NaN above).
    assert Path(module.__file__).read_text().count("validate_feature_vector") == 0


def test_rebuilt_early_history_macro_columns_are_null_not_zero_in_feature_vectors(
    monkeypatch, tmp_path
):
    """End to end through the write loop: early rows' macro columns load as None (NULL), none
    is 0.0, and late rows keep their kernel values."""
    bars = tma._intraday()
    daily = tma._daily_bars()
    late = {s: series[tma.TARGET_SESSION :] for s, series in daily.items()}
    cross = build_cross_asset_series(*(late[s] for s in CROSS_ASSET_SYMBOLS), _rebuild_config())
    beta = build_symbol_beta_series(
        late[tma.SYMBOL], late["SPY"], late["TLT"], tma.SYMBOL, _rebuild_config(), *BETA_SYMBOLS
    )
    arrays, times = _bar_arrays(bars)
    horizon = times[-1] + timedelta(minutes=5)

    conn = _WorkerConn(
        _bar_tuples(bars),
        [_bar_tuples(late[tma.SYMBOL]), [], []],
    )
    monkeypatch.setattr(module.psycopg, "connect", lambda url: conn)
    spool_dir = tmp_path / "spool-group"
    spool_dir.mkdir()
    module._rebuild_worker_init(cross, late["SPY"], late["TLT"])
    payload = module._rebuild_worker(
        (
            tma.SYMBOL,
            "5m",
            "postgresql://fake",
            _rebuild_config(),
            horizon,
            [(0, (times[0], horizon))],
            str(spool_dir),
            100,
            module.NO_FLOOR,
            SEEDED_BASKET,
        )
    )
    assert payload["error"] is None

    plan = _group_plan("5m", [_unit_spec(times[0], horizon, tf="5m", symbols=(tma.SYMBOL,))])
    recorder = _BulkLoadRecorder()
    real_bulk_load = module._bulk_load
    module._bulk_load = recorder  # the write loop's only write path; restored below
    try:
        summary: dict = {
            "units_failed": 0,
            "failed_units": [],
            "units_loaded": 0,
            "rows_loaded": 0,
        }
        prepared = module._PreparedGroup(
            plan, plan.units, [SimpleNamespace(result=lambda: payload)], spool_dir
        )
        summary.update(bytes_per_row_max=0.0, stored_per_spool_max=0.0)
        module._write_group(
            prepared, _FakeWriteConn(), 10**9, summary, set(), _roomy_guard(), lambda: 0
        )
    finally:
        module._bulk_load = real_bulk_load
    assert summary["units_loaded"] == 1 and summary["units_failed"] == 0
    rows = recorder.rows_by_key[plan.units[0].spec.batch_key]

    # Early rows (bar_ts before the first daily record's date) load NULL macro columns.
    names = feature_vectors_numeric_columns()
    macro_at = _macro_column_indices()
    first_record_ts = late[tma.SYMBOL][0]["ts"]
    by_ts = {r[2]: r for r in rows}
    early = [r for r in rows if r[2] < first_record_ts]
    assert early, "expected early rows without a daily record"
    for row in early:
        for j in macro_at.values():
            assert row[5 + j] is None
            assert row[5 + j] != 0.0
    # A late row keeps its value: flight_quality equals the kernel output at that bar (the
    # fixture's daily history is shorter than the z-score windows, so vix_z is still NaN there).
    inputs = module._series_kernel_inputs(
        tma.SYMBOL, "5m", arrays, _rebuild_config(), cross, beta, [], basket=SEEDED_BASKET
    )
    out = compute_kernels(
        default_registry(),
        inputs,
        _rebuild_config(),
        outputs=list(feature_vectors_output_columns()),
    )
    last_ts = times[-1]
    last = by_ts[last_ts]
    bar_index = int(np.searchsorted(arrays["ts"], bar_ts_ns(last_ts)))
    fq_j = 5 + macro_at["flight_quality"]
    expected = np.float32(out["flight_quality"][bar_index])
    assert last[fq_j] is not None
    assert last[fq_j] == pytest.approx(float(expected), rel=1e-6)


def test_full_column_set_has_path_dependent_contributors():
    """D-26: the contributing set of the whole v2 column set includes path-dependent kernels
    (the regime walk-forward, hurst, ...), so no finite warmup reproduces it and the worker's
    single compute pass covers the full series; a subset with none has none."""
    from services.backfill_feature_factory import path_dependent_contributors

    registry = default_registry()
    assert path_dependent_contributors(registry, list(feature_vectors_output_columns()))
    assert path_dependent_contributors(registry, ["atr_z"]) == ()
    assert "hmm_trend_walk_forward" in path_dependent_contributors(registry, ["regime"])


def test_plan_group_builds_units_from_bar_stats_and_month_digests(tmp_path):
    """The digest pass plans each unit from per-symbol bar statistics plus the month-composed
    content digest, without fetching a bar or running a kernel; a symbol with no digest row at
    all is flagged digest-blind, never silently skipped."""
    from services.batch_support.digests import BAR_DIGEST_ABSENT_SYMBOL
    from tests.unit._compressed_hypertable_write_session_fakes import ScriptedConn

    stats = [
        ("AAA", 2020, 100, datetime(2020, 1, 2, tzinfo=UTC), datetime(2020, 12, 31, tzinfo=UTC)),
        ("BBB", 2020, 50, datetime(2020, 1, 2, tzinfo=UTC), datetime(2020, 12, 31, tzinfo=UTC)),
    ]
    digest_rows = [("AAA", datetime(2020, 1, 1, tzinfo=UTC), "d1")]
    facts = [{"fetchall": []} for _ in module._DIVIDEND_FACTS_SQL]
    conn = ScriptedConn([{"fetchall": stats}, *facts, {"fetchall": digest_rows}])
    horizon = datetime(2021, 1, 1, tzinfo=UTC)
    plan = module._plan_group(
        conn, 0, ("AAA", "BBB"), "1d", horizon, "c" * 64, {"k": 1}, {}, BASKET_KEY
    )
    assert plan is not None
    assert [(u.spec.range_start, u.spec.range_end) for u in plan.units] == [
        (datetime(2020, 1, 1, tzinfo=UTC), horizon)
    ]
    assert plan.blind_symbols == {"BBB"}
    unit = plan.units[0]
    assert unit.spec.target_table == "feature_vectors"
    assert len(unit.spec.input_digest) == 64
    assert unit.index == 0

    # A chunk with no bars before the horizon plans nothing.
    empty = ScriptedConn([{"fetchall": []}])
    plan = module._plan_group(empty, 0, ("AAA",), "1d", horizon, "c" * 64, {"k": 1}, {}, BASKET_KEY)
    assert plan is None
    assert BAR_DIGEST_ABSENT_SYMBOL == "absent"


# ---------------------------------------------------------------------------
# Design D4 (todo 532): a name's rebuild begins at its proven start
# ---------------------------------------------------------------------------


def test_a_proven_start_renames_the_unit():
    stats = {
        "AAA": module.CoverageRow(
            5, datetime(2020, 1, 2, tzinfo=UTC), datetime(2020, 6, 1, tzinfo=UTC)
        )
    }
    digests, div = {"AAA": "d"}, {"AAA": "v"}
    start = datetime(2020, 1, 2, tzinfo=UTC)
    plain = module._unit_input_digest(digests, stats, {}, BASKET_KEY, div)
    assert module._unit_input_digest(digests, stats, {"AAA": start}, BASKET_KEY, div) != plain
    assert module._unit_input_digest(digests, stats, {"BBB": start}, BASKET_KEY, div) == plain
    # todo 475: the basket is part of the unit's identity, so a changed member renames the unit
    assert module._unit_input_digest(digests, stats, {}, "equity=QQQ|long_rate=TLT", div) != plain
    assert module._unit_input_digest(digests, stats, {}, BASKET_KEY, {"AAA": "w"}) != plain


def test_a_dividend_reload_moves_the_digest_only_for_units_it_can_reach():
    """Dividend fix step 6: a reload of dividends alone must rename the unit; a fact dated after
    the unit, or coverage that only grew past it, must not."""
    end = datetime(2021, 1, 1, tzinfo=UTC)
    base = [
        ("AAA", date(2004, 1, 1), date(2024, 1, 1), "coverage|massive"),
        ("AAA", date(2020, 3, 2), None, "event|massive|0.5"),
        ("AAA", None, None, "split|2023-01-03|2.0"),
    ]

    def digest(facts):
        return module._dividend_digests(facts, ["AAA", "BBB"], end)["AAA"]

    plain = digest(base)
    assert digest([base[0], ("AAA", date(2020, 3, 2), None, "event|massive|0.6"), base[2]]) != plain
    assert digest(base[:2]) != plain  # a split carries no date and always counts
    assert digest([*base, ("AAA", date(2021, 1, 1), None, "event|massive|0.5")]) == plain
    assert (
        digest([("AAA", date(2004, 1, 1), date(2026, 1, 1), "coverage|massive"), *base[1:]])
        == plain
    )
    assert (
        digest([("AAA", date(2004, 1, 1), date(2020, 1, 1), "coverage|massive"), *base[1:]])
        != plain
    )
    assert digest([*base, ("BBB", date(2020, 3, 2), None, "event|massive|0.5")]) == plain


def test_proven_starts_reads_the_latest_fact_as_midnight_utc():
    from tests.unit._compressed_hypertable_write_session_fakes import ScriptedConn

    ordinal = float(date(2008, 3, 4).toordinal())
    conn = ScriptedConn([{"fetchall": [("AAA", ordinal, True), ("CCC", 0.0, False)]}])
    got = module.proven_starts(conn, ["AAA", "BBB", "CCC"])
    # BBB has no fact and CCC's latest fact is a failure: neither has a start
    assert got == {"AAA": datetime(2008, 3, 4, tzinfo=UTC)}


def test_the_floor_combines_with_until_only():
    with pytest.raises(ValueError, match="floor only with until"):
        module._fetch_bars_from_db(object(), "AAA", "1d", floor=datetime(2008, 3, 4, tzinfo=UTC))


# ---------------------------------------------------------------------------
# Todo 555: NULL volume is NaN and volume_basis is derived per row from (vendor, kind)
# ---------------------------------------------------------------------------


def _day(i: int) -> datetime:
    return datetime(2026, 1, 5, tzinfo=UTC) + timedelta(days=i)


def test_fetch_bar_arrays_turns_null_volume_into_nan_and_maps_the_basis():
    rows = [
        (_day(0), 10.0, 11.0, 9.0, 10.5, 1000, "alpaca", "sip_rth"),
        (_day(1), 10.5, 11.5, 10.0, 11.0, None, "ibkr", "venue"),
        (_day(2), 11.0, 12.0, 10.5, 11.5, 800, "ibkr", "named"),
    ]
    arrays, times = module._fetch_bar_arrays(
        _WorkerConn(rows, []), "SPY", "1d", _day(10), block_rows=2
    )
    assert np.isnan(arrays["volume"]).tolist() == [False, True, False]
    assert arrays["close"].tolist() == [10.5, 11.0, 11.5]
    assert arrays["volume_basis"].tolist() == [1, 0, 2]
    assert len(times) == 3


def test_fetch_bars_from_db_null_volume_is_nan_with_a_basis():
    rows = _bar_tuples(
        [{"ts": _day(0), "open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": None}]
    )
    rows.append((_day(1), 1.0, 2.0, 0.5, 1.5, None, "ibkr", "venue"))
    bars = module._fetch_bars_from_db(_WorkerConn([], [rows]), "SPY", "1d")
    assert [math.isnan(b["volume"]) for b in bars] == [True, True]
    assert [b["volume_basis"] for b in bars] == [1, 0]


def test_an_unmapped_vendor_kind_raises_instead_of_defaulting():
    rows = [(_day(0), 1.0, 2.0, 0.5, 1.5, 10, "alpaca", "iex_rth")]
    with pytest.raises(ValueError, match="no volume basis"):
        module._fetch_bar_arrays(_WorkerConn(rows, []), "SPY", "1d", _day(10), block_rows=10)


def test_a_derived_grid_bar_takes_its_basis_from_its_5m_constituents():
    t0 = datetime(2026, 1, 5, 14, 30, tzinfo=UTC)
    grid_times = [t0, t0 + timedelta(minutes=15)]
    constituents = [
        (t0 + timedelta(minutes=5 * i), vendor, kind)
        for i, (vendor, kind) in enumerate(
            [("alpaca", "sip_rth")] * 3
            + [("alpaca", "sip_rth"), ("ibkr", "named"), ("ibkr", "named")]
        )
    ]
    codes = module._volume_basis_codes(
        _WorkerConn([], [constituents]),
        "SPY",
        "15m",
        grid_times,
        ["derived", "derived"],
        ["5m_grid", "5m_grid"],
    )
    assert codes.tolist() == [1, 3]  # consolidated; then SIP + IBKR constituents = mixed


# ---------------------------------------------------------------------------
# Review round 4 (lead ruling 2026-11-06): object presence counted per unit at compute time
# ---------------------------------------------------------------------------


def test_the_spool_counts_present_and_nan_present_rows_of_each_object_column(tmp_path):
    """present: rows where the column's own object or validity state is true (its none mask is
    0); nan_present: of those, the rows stored missing. Absent rows count in neither."""
    names = feature_vectors_numeric_columns()
    column = "swing_high_dist_atr"
    j = names.index(column)
    n = 10
    times = [datetime(2020, 3, 2, 15, 0, tzinfo=UTC) + timedelta(minutes=5 * i) for i in range(n)]
    numeric = np.zeros((n, len(names)), dtype=np.float32)
    numeric[[1, 2, 3], j] = np.nan  # row 1 absent; rows 2 and 3 present but missing
    present = np.ones((n, 1), dtype=bool)
    present[1, 0] = False
    series = module.SeriesColumns(
        numeric=numeric,
        regime=np.full(n, None, dtype=object),
        regime_volatility=np.full(n, None, dtype=object),
        present=present,
        object_columns=(column,),
    )
    stats: dict = {}
    rows = module._write_unit_spool(
        tmp_path / "u.csv",
        "AAA",
        "5m",
        np.array([module.bar_ts_ns(t) for t in times]),
        times,
        series,
        times[0],
        times[-1] + timedelta(minutes=5),
        0,
        100,
        stats_out=stats,
    )
    assert rows == n
    assert stats == {column: [n - 1, 2]}


def test_a_units_stats_are_summed_over_its_symbols_and_reach_bulk_load(monkeypatch, tmp_path):
    u1 = _unit_spec(*_YEAR)
    plan = _group_plan("1d", [u1], chunk=("AAA", "BBB", "CCC"))

    def worker(args):
        symbol, *_rest = args
        result = _stub_worker({symbol: {0: [datetime(2020, 3, 1, tzinfo=UTC)]}})(args)
        result["units"][0]["stats"] = {"sr_support_dist": [10, 1], "in_lvn": [4, 0]}
        return result

    _summary, _pool, recorder, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, {(0, "1d"): plan}, worker=worker
    )
    assert recorder.unit_stats_by_key[u1.batch_key] == {
        "in_lvn": {"present": 12, "nan_present": 0},  # three symbols' counts
        "sr_support_dist": {"present": 30, "nan_present": 3},
    }


def test_an_intraday_group_plans_only_the_5m_tier_and_1d_plans_the_whole_chunk(monkeypatch):
    """Amendment 2026-11-15: chunking is the universe's, the tier filters intraday groups only."""
    chunk = ("AAA", "BBB", "CCC")
    tier = frozenset({"AAA", "CCC"})
    assert module._chunk_for("1d", chunk, tier) == chunk
    assert module._chunk_for("5m", chunk, tier) == ("AAA", "CCC")
    assert module._chunk_for("1h", chunk, frozenset()) == ()

    planned: list = []
    ctx = SimpleNamespace(
        chunks=[chunk],
        all_timeframes=["5m", "1d"],
        code_key="k" * 64,
        apr_snapshot={},
        starts={},
        intraday=tier,
        basket_key=BASKET_KEY,
    )
    monkeypatch.setattr(module, "_stage_context", lambda *a: ctx)
    monkeypatch.setattr(
        module,
        "_plan_group",
        lambda conn, index, names, tf, *rest: planned.append((tf, names)) or None,
    )
    module.planned_units(object(), object(), datetime(2026, 10, 1, tzinfo=UTC))
    assert planned == [("5m", ("AAA", "CCC")), ("1d", chunk)]
    # a run of scope 1d plans the 1d units alone; a timeframe outside the APR set is an error
    planned.clear()
    module.planned_units(object(), object(), datetime(2026, 10, 1, tzinfo=UTC), ["1d"])
    assert planned == [("1d", chunk)]
    with pytest.raises(ValueError, match="not in feature.factory.target_timeframes"):
        module.planned_units(object(), object(), datetime(2026, 10, 1, tzinfo=UTC), ["1h"])


def test_an_intraday_stage_dispatches_and_loads_only_the_5m_tier(monkeypatch, tmp_path):
    """The planned group, the dispatched workers and the loaded rows all cover the tier's names:
    a name outside it has no 5m worker and no 5m row, though the chunk holds it."""
    u1 = _unit_spec(*_YEAR)
    plan = _group_plan("5m", [u1], chunk=("AAA", "BBB"))
    stamp = datetime(2020, 3, 2, tzinfo=UTC)
    worker = _stub_worker({"AAA": {0: [stamp]}, "BBB": {0: [stamp]}})
    summary, pool, recorder, _ = _run_rebuild_stage(
        monkeypatch,
        tmp_path,
        {(0, "5m"): plan},
        worker=worker,
        timeframes=("5m",),
        tier={"AAA"},
    )
    assert pool.dispatched == ["AAA"]
    assert [row[0] for rows in recorder.rows_by_key.values() for row in rows] == ["AAA"]
    assert summary["units_loaded"] == 1


def test_a_1d_stage_still_dispatches_every_name_of_the_chunk(monkeypatch, tmp_path):
    u1 = _unit_spec(*_YEAR)
    plan = _group_plan("1d", [u1])
    _, pool, _, _ = _run_rebuild_stage(
        monkeypatch, tmp_path, {(0, "1d"): plan}, worker=_stub_worker({}), tier={"AAA"}
    )
    assert pool.dispatched == ["AAA", "BBB", "CCC"]


# ---------------------------------------------------------------------------
# todo 703: the stage's phases are named, and no function grows back past 100 lines
def test_a_stage_failure_names_its_phase_in_the_log(monkeypatch, tmp_path):
    from structlog.testing import capture_logs

    u1 = _unit_spec(*_YEAR_2020)
    with capture_logs() as logs, pytest.raises(RuntimeError, match="declared"):
        _run_rebuild_stage(
            monkeypatch,
            tmp_path,
            {(0, "1d"): _group_plan("1d", [u1])},
            bulk_load=_BulkLoadRecorder(wrong_counts={u1.batch_key: 999}),
        )
    [failed] = [e for e in logs if e["event"] == "backfill_feature_factory.stage_failed"]
    assert failed["phase"] == "write" and failed["tf"] == "1d"
    assert "declared" in failed["error"]


def test_a_disk_refusal_is_the_stages_stop_signal_not_a_phase_failure():
    from structlog.testing import capture_logs

    with capture_logs() as logs, pytest.raises(module.DiskGuardRefused):
        with module._phase("write"):
            raise module.DiskGuardRefused({"reason": "x"})
    assert not [e for e in logs if e["event"] == "backfill_feature_factory.stage_failed"]


def test_no_function_in_the_feature_factory_runs_past_100_lines():
    import ast

    tree = ast.parse(Path(module.__file__).read_text())
    long = {
        node.name: node.end_lineno - node.lineno + 1
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        and node.end_lineno - node.lineno + 1 > 100
    }
    assert not long, long


class _Connected(Exception):
    """Raised by the stubbed group loop once the stage has opened its write connection."""


def test_the_stage_connections_never_time_out_idle(monkeypatch, tmp_path):
    # The stage's read and write connections idle while a group's workers compute and through
    # compression prep; the database's 60 min idle_session_timeout would close them (it closed
    # the corpus runner's connection on 2026-12-04 after a 5.1 h IC measure).
    calls: list[dict] = []

    class _Conn:
        autocommit = False

        def close(self):
            pass

    def connect(url, **kwargs):
        calls.append(kwargs)
        return _Conn()

    monkeypatch.setattr(module.psycopg, "connect", connect)
    module._connect_db(SimpleNamespace(database_url="postgresql://fake"))

    def stop(*args, **kwargs):
        raise _Connected

    ctx = SimpleNamespace(
        chunks=[], target_timeframes=[], cfg=SimpleNamespace(get_sync=lambda k, d: d)
    )
    monkeypatch.setattr(module, "_stage_context", lambda *a, **k: ctx)
    for name in ("_purge_spool_root", "_log_stage_start"):
        monkeypatch.setattr(module, name, lambda *a, **k: None)
    monkeypatch.setattr(module, "_process_groups", stop)
    with pytest.raises(_Connected):
        module.run_rebuild_stage(
            SimpleNamespace(database_url="postgresql://fake"),
            None,
            object(),
            horizon=datetime(2026, 11, 16, tzinfo=UTC),
            spool_root=tmp_path,
            disk_guard=object(),
        )
    assert len(calls) == 2  # _connect_db, then the stage's write connection
    for kwargs in calls:
        assert "-c idle_session_timeout=0" in kwargs["options"]
        assert "-c idle_in_transaction_session_timeout=0" in kwargs["options"]

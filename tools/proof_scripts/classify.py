import sys

sys.path.insert(0, "/home/bg/dev/indicagent")
import inspect

from src.intelligence.features.contract.registry import default_registry
from src.intelligence.research.feature_inputs import (
    FeatureInputRefused,
    refuse_builder_path_dependent,
    refuse_path_dependent,
)

reg = default_registry()
names = "above_wk_vwap abs_ret_autocorr_1 adx ctf_momentum ctf_vwap_align distance_to_vah_atr distance_to_val_atr flight_quality gap_filled garch_ratio hma_slope_z hmm_churn hmm_duration hmm_entropy hmm_prob_ranging hmm_prob_trending_down hmm_prob_trending_up hmm_regime_prob hmm_vol_churn hmm_vol_duration hmm_vol_entropy hmm_vol_prob_calm hmm_vol_prob_turbulent hmm_vol_regime_prob hurst hyg_lqd_ret_z in_lvn momentum_trend_product momentum_vol_regime_product nearest_hvn_above_dist_atr nearest_hvn_below_dist_atr nearest_hvn_dist_atr nearest_level_dist_atr nearest_lvn_above_dist_atr nearest_lvn_below_dist_atr opening_gap_pct poc_dist_atr poc_rolling_dist_atr poc_session_rolling_divergence_atr price_in_value_area prior_session_close_dist_atr prior_session_high_dist_atr prior_session_low_dist_atr quarter_momentum_product ret_autocorr_1 ret_autocorr_5 reversion_hurst_product sb_corr_fast sb_corr_slow sb_corr_z shannon streak_z tip_tlt_ret_z va_position va_width_atr variance_ratio_fast variance_ratio_momentum_product variance_ratio_slow vix_reversion_product vix_z vwap_dev_sigma vwap_dev_sigma_velocity weekly_pivot_dist_atr weekly_r1_dist_atr weekly_r2_dist_atr weekly_s1_dist_atr weekly_s2_dist_atr yield_slope_momentum_product yield_slope_z".split()
out = []
for n in names:
    k = reg.by_output(n)
    cls = "?"
    try:
        refuse_path_dependent(n, reg)
        try:
            refuse_builder_path_dependent(n, reg)
            cls = "regime" if k.origin == "regime" else "ok"
        except FeatureInputRefused as e:
            cls = "builder"
    except FeatureInputRefused:
        cls = "path"
    out.append(
        (
            cls,
            n,
            k.name,
            k.origin,
            getattr(inspect.getmodule(k.fn) if hasattr(k, "fn") else None, "__name__", ""),
        )
    )
for r in sorted(out):
    print(*r)
print({c: sum(1 for r in out if r[0] == c) for c in set(r[0] for r in out)})

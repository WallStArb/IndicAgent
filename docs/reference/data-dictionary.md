# Data dictionary

Generated 2026-12-19 by `tools/check_data_dictionary.py --live --write-page` from the live unified concept registry (326 feature rows) and the kernel registry (150 kernels, 308 public outputs). Do not edit by hand; the machine-readable copy is `data-dictionary.json`.

## Registries

| Registry | Where | Owns |
|---|---|---|
| APR | `config_schema`, `config_state` (ConfigService) | tunable parameters: thresholds, weights, periods, counts |
| ITR | `tag_vocabulary`, `instrument_tags` | what an instrument is or how it behaves (tags, human and empirical) |
| CVR | `controlled_vocabulary` (VocabularyService) | valid codes per namespace |
| SCH | `classification_node`, `instrument_classification` | point-in-time asset class, sector and industry |
| UCR | `concept_registry` | the definition and lifecycle of features, families, members and books |
| Kernel registry | `default_registry()` (`src/intelligence/features/kernels/`) | the compute contract of a feature: inputs, memory, warmup |
| Glossary | `docs/foundation/glossary.md` | one definition per domain term and its banned synonyms (`tools/check_glossary.py`) |

## Features

| Feature | Group | Status | Kernel | Inputs | Definition |
|---|---|---|---|---|---|
| `above_wk_vwap` | structure | active | calendar_above_wk_vwap | ts_dt, high, low, close, volume | Price above weekly VWAP flag |
| `abs_ret_autocorr_1` | volatility | active | abs_ret_autocorr | close | lag-1 autocorrelation of abs(log_ret) |
| `active_demand_zones` | structure | active | supply_demand_zones | open, high, low, close, _atr_raw_padded, _fvg_midpoint, _price_in_premium | count of active demand zones in lookback window |
| `active_supply_zones` | structure | active | supply_demand_zones | open, high, low, close, _atr_raw_padded, _fvg_midpoint, _price_in_premium | count of active supply zones in lookback window |
| `adx` | regime | active | bar_statistics_pass_through | ext_hurst, ext_shannon, ext_garch_ratio, ext_hma_slope_z, ext_adx | Average directional index (raw) |
| `amd_distribution_direction` | structure | deprecated |  |  | distribution-phase direction: 1.0 bullish / -1.0 bearish / 0.0 none |
| `amd_manipulation_detected` | structure | deprecated |  |  | 1.0 if manipulation-phase stop-hunt detected else 0.0 |
| `amd_phase` | structure | deprecated |  |  | ordinal AMD phase: 0=unknown/1=accum/2=manip/3=distribution |
| `amihud_illiq_z` | volume | active | amihud_illiq_z | close, volume, volume_basis | Amihud illiquidity z-score |
| `aroon_fast` | regime | active | bounded_window_scalars | high, low, close | Aroon oscillator at fast scale |
| `aroon_slow` | regime | active | bounded_window_scalars | high, low, close | Aroon oscillator at slow scale |
| `asian_session_high_dist_atr` | session | deprecated |  |  | (Asian-session high - close) / ATR |
| `asian_session_low_dist_atr` | session | deprecated |  |  | (close - Asian-session low) / ATR |
| `atr_z` | volatility | active | atr_z | _atr_raw_padded | Wilder ATR z-scored against the trailing feature.momentum.zscore_window ATR values (expanding until full), unitless |
| `bar_close_pos` | structure | active | bar_shape | open, high, low, close | Intra-bar close position anatomy |
| `bars_since_52w_high` | structure | active | bars_since_52w_high | high | bars since rolling-max(high, high_52w window) |
| `bars_since_52w_low` | structure | active | bars_since_52w_low | low | bars since rolling-min(low, high_52w window) |
| `bars_since_extreme_move_fast` | volatility | active | bars_since_extreme_move_fast | _extreme_move_event_fast | bars since abs(log_ret) > sigma_threshold * rolling_std, fast window |
| `bars_since_extreme_move_slow` | volatility | active | bars_since_extreme_move_slow | _extreme_move_event_slow | bars since abs(log_ret) > sigma_threshold * rolling_std, slow window |
| `bars_since_high_fast` | structure | active | bars_since_high_fast | high | bars since rolling-max(high, dist_window_fast) |
| `bars_since_high_slow` | structure | active | bars_since_high_slow | high | bars since rolling-max(high, dist_window_slow) |
| `bars_since_last_shift` | structure | active | bos_choch | high, low, close, _atr_raw_padded | bar count since most recent BOS/CHoCH shift |
| `bars_since_last_sweep` | structure | active | liquidity_sweeps | high, low, close | bar count since most recent liquidity sweep |
| `bars_since_low_fast` | structure | active | bars_since_low_fast | low | bars since rolling-min(low, dist_window_fast) |
| `bars_since_low_slow` | structure | active | bars_since_low_slow | low | bars since rolling-min(low, dist_window_slow) |
| `bars_since_vol_spike_fast` | volume | active | bars_since_vol_spike_fast | _vol_spike_event_fast | bars since rel_volume > vol_spike_threshold, fast window |
| `bars_since_vol_spike_slow` | volume | active | bars_since_vol_spike_slow | _vol_spike_event_slow | bars since rel_volume > vol_spike_threshold, slow window |
| `bb_pct_b_fast` | volatility | active | bb_pct_b_fast | close | (C-lower_band)/(upper_band-lower_band) fast |
| `bb_pct_b_slow` | volatility | active | bb_pct_b_slow | close | (C-lower_band)/(upper_band-lower_band) slow |
| `body_ratio` | structure | active | bar_shape | open, high, low, close | Signed candle body as a share of the bar range, (close - open)/(high - low), in -1 to 1, NaN on a zero-range bar |
| `bos_direction` | structure | active | bos_choch | high, low, close, _atr_raw_padded | BOS direction: 1.0 bullish / -1.0 bearish / 0.0 none |
| `bos_strength` | structure | active | bos_choch | high, low, close, _atr_raw_padded | break-of-structure magnitude / ATR |
| `breaker_block_active` | structure | active | order_blocks | open, high, low, close, volume, _atr_raw_padded | 1.0 if a breaker block is active/relevant else 0.0 |
| `breaker_dist_atr` | structure | active | order_blocks | open, high, low, close, volume, _atr_raw_padded | abs(close - nearest breaker block midpoint) / ATR |
| `breakout_volume_product` | structure | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | dist_from_high_fast * volume_z -- A breakout confirmed by abnormal volume continues more often than an unconfirmed one. |
| `bsl_dist_atr` | structure | active | liquidity_pools | high, low, close, _atr_raw_padded | (nearest buy-side liquidity level - close) / ATR |
| `bsl_touches` | structure | active | liquidity_pools | high, low, close, _atr_raw_padded | touch count for nearest buy-side liquidity pool |
| `canary_acausal_placebo` | control | candidate | canary_acausal_placebo | close | existing feature paired against a forward-shifted (T+1->T+2) return window |
| `canary_constant` | control | candidate | canary_constant | ts | Control with no signal by design: the constant 1.0 on every row, used to check the pipeline reports no edge |
| `canary_near_constant` | control | candidate | canary_noise | ts_dt, symbol | 1.0 + tiny deterministic epsilon noise |
| `canary_noise_gaussian` | control | candidate | canary_noise | ts_dt, symbol | Control with no signal by design: standard normal draw seeded per (symbol, bar time, alpha.ic.canary_rng_seed) |
| `canary_noise_uniform` | control | candidate | canary_noise | ts_dt, symbol | Control with no signal by design: uniform draw on [0,1) seeded per (symbol, bar time, alpha.ic.canary_rng_seed) |
| `cci_fast` | oscillator | active | bounded_window_scalars | high, low, close | Commodity Channel Index of typical price (H+L+C)/3 over feature.period.cci.fast bars, (TP - SMA)/(0.015 x mean abs dev) |
| `cci_mid` | oscillator | active | bounded_window_scalars | high, low, close | Commodity Channel Index of typical price (H+L+C)/3 over feature.period.cci.mid bars, (TP - SMA)/(0.015 x mean abs dev) |
| `cci_slow` | oscillator | active | bounded_window_scalars | high, low, close | Commodity Channel Index of typical price (H+L+C)/3 over feature.period.cci.slow bars, (TP - SMA)/(0.015 x mean abs dev) |
| `choch_direction` | structure | active | bos_choch | high, low, close, _atr_raw_padded | CHoCH direction: 1.0 bullish / -1.0 bearish / 0.0 none |
| `choch_strength` | structure | active | bos_choch | high, low, close, _atr_raw_padded | change-of-character magnitude / ATR |
| `close_vs_open_direction` | structure | active | bar_shape | open, high, low, close | Bar color: +1 if close is above open, -1 if below, 0 if equal |
| `cmf` | volume | active | cmf | high, low, close, volume | Chaikin money flow over feature.cmf.period bars: volume-weighted close location in the range, -1 to 1, 0.0 when history is short |
| `ctf_momentum` | cross_tf | active | ctf_passthrough | ext_ctf_momentum, ext_ctf_vwap_align | HTF momentum alignment signal |
| `ctf_regime_align` | cross_tf | deprecated |  |  | HTF regime alignment signal |
| `ctf_vwap_align` | cross_tf | active | ctf_passthrough | ext_ctf_momentum, ext_ctf_vwap_align | HTF VWAP alignment signal |
| `cvd_slope_z` | volume | active | cvd_slope_z | close, high, low, volume | Cumulative volume delta slope z-score |
| `cvd_slope_z_velocity` | quant | active | cvd_slope_z_velocity | cvd_slope_z | zscore(diff(cvd_slope_z)) |
| `day_of_month_cos` | calendar | active | calendar_cycles | ts_dt | Cosine of the bar calendar day of month on a 31-day circle, timestamp only, no price input, -1 to 1 |
| `day_of_month_sin` | calendar | active | calendar_cycles | ts_dt | Sine of the bar calendar day of month on a 31-day circle, timestamp only, no price input, -1 to 1 |
| `days_since_quarter_end` | calendar | active | calendar_events | ts_dt | Raw calendar days since the most recent quarter end (Mar 31/Jun 30/Sep 30/Dec 31) |
| `days_to_month_end` | calendar | deprecated |  |  | Days remaining to month end / days in month [0,1] |
| `demand_dist_atr` | structure | active | supply_demand_zones | open, high, low, close, _atr_raw_padded, _fvg_midpoint, _price_in_premium | (close - nearest demand zone midpoint) / ATR |
| `demand_freshness` | structure | active | supply_demand_zones | open, high, low, close, _atr_raw_padded, _fvg_midpoint, _price_in_premium | nearest demand zone freshness/decay score, bounded [0,1] |
| `dist_from_high_fast` | structure | active | dist_from_high_fast | close, high, _atr_raw_padded, _atr_valid | (rolling_high-C)/ATR fast |
| `dist_from_high_slow` | structure | active | dist_from_high_slow | close, high, _atr_raw_padded, _atr_valid | (rolling_high-C)/ATR slow |
| `dist_from_low_fast` | structure | active | dist_from_low_fast | close, low, _atr_raw_padded, _atr_valid | Close minus the lowest low of the last feature.breakout.dist_window_fast bars, in ATR units, 0.0 when ATR is invalid |
| `dist_from_low_slow` | structure | active | dist_from_low_slow | close, low, _atr_raw_padded, _atr_valid | Close minus the lowest low of the last feature.breakout.dist_window_slow bars, in ATR units, 0.0 when ATR is invalid |
| `distance_to_vah_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | Value area high of the current session profile minus close, in ATR units, positive when close is below it, not on 1d |
| `distance_to_val_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | Close minus value area low of the current session profile, in ATR units, positive when close is above it, not on 1d |
| `dividend_yield` |  | candidate | dividend_yield_pass_through | ext_dividend_yield | trailing dividend amounts over feature.dividend_yield.window dates divided by close; NaN outside dividend_event_coverage |
| `dollar_vol_z` | volume | active | dollar_vol_z | volume, close | Dollar volume (volume x close) z-scored over the trailing feature.dollar_vol.window bars, NaN until the window is full |
| `dow_cos` | calendar | active | calendar_cycles | ts_dt | Day-of-week cosine encoding |
| `dow_sin` | calendar | active | calendar_cycles | ts_dt | Day-of-week sine encoding |
| `downside_deviation` |  | candidate | distribution_pass_through | ext_max_daily_return, ext_max_drawdown, ext_downside_deviation | sqrt(mean(min(r, 0)^2)) over feature.downside_deviation.window |
| `earnings_season_flag` | calendar | active | calendar_events | ts_dt | 1.0 iff bar_ts falls feature.earnings_season.start_days-feature.earnings_season.end_days after the most recent calendar quarter end, else 0.0 |
| `efficiency_ratio_fast` | structure | active | efficiency_ratio_fast | close | Kaufman ER fast (0=chop,1=trend) |
| `efficiency_ratio_slow` | structure | active | efficiency_ratio_slow | close | Kaufman ER slow (0=chop,1=trend) |
| `efficiency_volume_product` | structure | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | efficiency_ratio_fast * volume_z -- Directional efficiency confirmed by volume distinguishes a real trend from directionless drift. |
| `equity_beta_z` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | zscore(rolling OLS slope of symbol daily log_ret on SPY daily log_ret) |
| `fib_cluster_strength` | session | active | swing_structure | high, low, close, _atr_raw_padded | fraction of fib-level pairs within cluster threshold, [0,1] |
| `flight_quality` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | Flight-to-quality composite (cross-asset) |
| `flight_quality_trailing` |  | candidate | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | TLT return minus SPY return over the last feature.flight_quality.window daily records; NaN until the window exists; no first-close anchor |
| `fvg_dist_atr` | structure | active | fair_value_gaps | high, low, close, _atr_raw_padded | (close - nearest open FVG midpoint) / ATR |
| `fvg_open_count` | structure | active | fair_value_gaps | high, low, close, _atr_raw_padded | count of currently-open fair value gaps |
| `fvg_size_atr` | structure | active | fair_value_gaps | high, low, close, _atr_raw_padded | (FVG top - FVG bottom) / ATR |
| `gap_filled` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | 1 if session range crossed prior session close since open else 0 |
| `gap_z` | structure | active | gap_z | open, close, _atr_raw_padded, _atr_valid | Open minus prior close over the prior bar ATR (divided by 1.0 if that ATR is invalid), z-scored over feature.momentum.zscore_window bars expanding, NaN rows 0-1 |
| `garch_ratio` | regime | active | bar_statistics_pass_through | ext_hurst, ext_shannon, ext_garch_ratio, ext_hma_slope_z, ext_adx | GARCH conditional vol to long-run ratio |
| `garman_klass_vol_velocity` | volatility | active | vol_velocity_diffs | parkinson_vol_z, garman_klass_vol_z, yang_zhang_vol_z | garman_klass_vol_z_t - garman_klass_vol_z_t-1 |
| `garman_klass_vol_z` | volatility | active | garman_klass_vol_z | open, high, low, close | z-score of rolling-avg Garman-Klass term |
| `high_52w_dist` | structure | active | high_52w_dist | close | Distance from 52-week high |
| `high_low_corr` | volatility | active | high_low_corr | high, low | Pearson correlation of bar highs and lows over the trailing feature.high_low_corr.window bars, expanding until full, -1 to 1, NaN on a flat window |
| `high_low_spread` | volume | candidate | high_low_spread | high, low, close | Corwin-Schultz (2012) two-bar high-low spread estimate, negatives set to 0, averaged over feature.high_low_spread.window pairs (21: the paper's monthly average of daily estimates); declared memory = window |
| `hma_slope_z` | regime | active | bar_statistics_pass_through | ext_hurst, ext_shannon, ext_garch_ratio, ext_hma_slope_z, ext_adx | Hull moving average slope z-score |
| `hmm_churn` | regime | active | hmm_trend_walk_forward | close, volume, tf | HMM state changes over the churn window |
| `hmm_duration` | regime | active | hmm_trend_walk_forward | close, volume, tf | Bars in current HMM regime |
| `hmm_entropy` | regime | active | hmm_trend_walk_forward | close, volume, tf | HMM state distribution entropy |
| `hmm_prob_ranging` | regime | active | hmm_trend_walk_forward | close, volume, tf | HMM ranging state probability |
| `hmm_prob_trending_down` | regime | active | hmm_trend_walk_forward | close, volume, tf | HMM trending-down state probability |
| `hmm_prob_trending_up` | regime | active | hmm_trend_walk_forward | close, volume, tf | HMM trending-up state probability |
| `hmm_regime_prob` | regime | active | hmm_trend_walk_forward | close, volume, tf | HMM forward-filtered regime probability |
| `hmm_vol_churn` | regime | active | hmm_volatility_walk_forward | close, tf | HMM volatility state changes over the churn window |
| `hmm_vol_duration` | regime | active | hmm_volatility_walk_forward | close, tf | Bars in current HMM volatility regime |
| `hmm_vol_entropy` | regime | active | hmm_volatility_walk_forward | close, tf | HMM volatility state distribution entropy |
| `hmm_vol_prob_calm` | regime | active | hmm_volatility_walk_forward | close, tf | HMM calm volatility state probability |
| `hmm_vol_prob_elevated` | regime | deprecated |  |  | HMM elevated volatility state probability |
| `hmm_vol_prob_turbulent` | regime | active | hmm_volatility_walk_forward | close, tf | HMM turbulent volatility state probability |
| `hmm_vol_regime_prob` | regime | active | hmm_volatility_walk_forward | close, tf | HMM volatility regime posterior probability |
| `hour_of_day_cos` | calendar | active | calendar_cycles | ts_dt | cos(2pi*(hour+min/60)/24) |
| `hour_of_day_sin` | calendar | active | calendar_cycles | ts_dt | sin(2pi*(hour+min/60)/24) |
| `hurst` | regime | active | bar_statistics_pass_through | ext_hurst, ext_shannon, ext_garch_ratio, ext_hma_slope_z, ext_adx | Rescaled-range Hurst estimate, log(R/S)/log(n), clipped to 0 to 1, on the last feature.hurst.window + 1 daily closes, NaN until full |
| `hv_ratio` | volatility | active | hv_ratio | close | hv_fast / rolling_mean(hv, N) |
| `hv_z_fast` | volatility | active | hv_z_fast | close | z-score of close-to-close HV fast |
| `hv_z_slow` | volatility | active | hv_z_slow | close | z-score of close-to-close HV slow |
| `hyg_lqd_ret_z` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | zscore(log_ret(HYG) - log_ret(LQD)) |
| `idiosyncratic_volatility` |  | candidate | market_residual_pass_through | ext_market_residual_return, ext_idiosyncratic_volatility, ext_market_residual_z, ext_market_residual_lag1_acf, ext_residual_beta_stability | sample std (ddof=1) of the market residual over feature.idiosyncratic_volatility.window |
| `illiquidity_momentum_product` | volume | active | illiquidity_momentum_product | amihud_illiq_z, _amihud_illiq_z_is_none, momentum_z_fast | amihud_illiq_z * momentum_z_fast -- Illiquidity amplifies price impact, so identical order flow moves price further and momentum persists longer. |
| `in_fib_discount_zone` | session | active | swing_structure | high, low, close, _atr_raw_padded | 1 if fib_500 <= close <= fib_786 else 0 |
| `in_london_kz` | calendar | deprecated |  |  | In London/kill-zone session flag |
| `in_lvn` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | 1.0 if close bucket volume <= LVN threshold else 0.0 |
| `in_ny_session` | calendar | active | calendar_session | ts_dt | In NY regular session flag |
| `in_overlap` | calendar | active | calendar_session | ts_dt | In NY/London session overlap flag |
| `informed_flow` | volume | active | informed_flow | open, close, _atr_raw_padded | Informed order flow proxy |
| `intraday_noise_ratio` | volatility | active | intraday_noise_ratio | close | sum(\|ret\|)/\|net_ret\| over session |
| `intraday_ret` | structure | active | prev_close_scalars | open, high, low, close | Log return of the bar from its own open to its close, log(close/open), NaN on the first row |
| `lower_wick_ratio` | structure | active | bar_shape | open, high, low, close | Share of the bar range below the body, (min(open, close) - low)/(high - low), in 0 to 1, NaN on a zero-range bar |
| `manip_strength` | structure | deprecated |  |  | clamped [0,1] AMD manipulation-phase breach magnitude |
| `market_residual_lag1_acf` |  | candidate | market_residual_pass_through | ext_market_residual_return, ext_idiosyncratic_volatility, ext_market_residual_z, ext_market_residual_lag1_acf, ext_residual_beta_stability | lag-1 autocorrelation of the market residual over feature.market_residual.lag1_acf_window |
| `market_residual_return` |  | candidate | market_residual_pass_through | ext_market_residual_return, ext_idiosyncratic_volatility, ext_market_residual_z, ext_market_residual_lag1_acf, ext_residual_beta_stability | r_sym - beta*r_spy; beta the trailing factor_beta.window OLS slope against SPY daily log returns |
| `market_residual_z` |  | candidate | market_residual_pass_through | ext_market_residual_return, ext_idiosyncratic_volatility, ext_market_residual_z, ext_market_residual_lag1_acf, ext_residual_beta_stability | trailing time-series z of the name's own market residual over feature.market_residual.z_window |
| `max_daily_return` |  | candidate | distribution_pass_through | ext_max_daily_return, ext_max_drawdown, ext_downside_deviation | largest daily log return over feature.max_daily_return.window |
| `max_drawdown` |  | candidate | distribution_pass_through | ext_max_daily_return, ext_max_drawdown, ext_downside_deviation | 1 - min(close / running max close) over feature.max_drawdown.window, in [0, 1], price-only |
| `mfi_fast` | volume | active | mfi | high, low, close, volume | Money Flow Index over feature.mfi.fast bars: share of typical-price x volume on rising-typical-price bars, 0 to 100 |
| `mfi_slow` | volume | active | mfi | high, low, close, volume | Money Flow Index over feature.mfi.slow bars: share of typical-price x volume on rising-typical-price bars, 0 to 100 |
| `minute_of_hour_cos` | calendar | active | calendar_cycles | ts_dt | Cosine of the bar minute on a 60-minute circle, timestamp only, NaN (not applicable) on 1h and 1d bars |
| `minute_of_hour_sin` | calendar | active | calendar_cycles | ts_dt | Sine of the bar minute on a 60-minute circle, timestamp only, NaN (not applicable) on 1h and 1d bars |
| `momentum_rank_z` | momentum | deprecated |  |  | Cross-sectional momentum rank z-score |
| `momentum_reversal_z` | momentum | active | momentum_reversal_z | close | 1-bar return z-score (reversal signal) |
| `momentum_trend_product` | momentum | active | cache_products | momentum_z_fast, adx, momentum_reversal_z, hurst | momentum_z_fast * adx -- Momentum persists when directional trend strength is high and decays into noise when the tape is choppy. |
| `momentum_vol_regime_product` | volatility | active | price_only_products | momentum_z_fast, hv_ratio, quarter_position | momentum_z_fast * hv_ratio -- Momentum carries more strongly when realized volatility is contracting than when it is expanding (low-volatility anomaly, Frazzini & Pedersen 2014). |
| `momentum_z_fast` | momentum | active | momentum_z_fast | close | Fast-scale return z-score |
| `momentum_z_mid` | momentum | active | momentum_z_mid | close | Log return over feature.momentum.window_mid bars, z-scored against the trailing feature.momentum.zscore_window values of that return |
| `momentum_z_slow` | momentum | active | momentum_z_slow | close | Slow-scale return z-score |
| `momentum_z_velocity_fast` | momentum | active | momentum_z_velocity_fast | momentum_z_fast | zscore(diff(momentum_z_fast)) |
| `momentum_z_velocity_mid` | momentum | active | momentum_z_velocity_mid | momentum_z_mid | zscore(diff(momentum_z_mid)) |
| `momentum_z_velocity_slow` | momentum | active | momentum_z_velocity_slow | momentum_z_slow | zscore(diff(momentum_z_slow)) |
| `month_cos` | calendar | active | calendar_cycles | ts_dt | Cosine of the bar calendar month on a 12-month circle, timestamp only, no price input, -1 to 1 |
| `month_position` | calendar | active | calendar_cycles | ts_dt | Position within calendar month [0,1] |
| `month_sin` | calendar | active | calendar_cycles | ts_dt | Sine of the bar calendar month on a 12-month circle, timestamp only, no price input, -1 to 1 |
| `nearest_fib_dist_atr` | session | active | swing_structure | high, low, close, _atr_raw_padded | abs(close - nearest fib retracement level) / ATR |
| `nearest_fib_ratio` | session | active | swing_structure | high, low, close, _atr_raw_padded | nearest of 0.236/0.382/0.500/0.618/0.786 to close |
| `nearest_hvn_above_dist_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | (nearest HVN price above close - close) / ATR |
| `nearest_hvn_below_dist_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | (close - nearest HVN price below close) / ATR |
| `nearest_hvn_dist_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | abs(close - nearest HVN price) / ATR (legacy, undirected) |
| `nearest_level_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | abs(close - nearest of 7 session/weekly levels) / ATR |
| `nearest_lvn_above_dist_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | (nearest LVN price above close - close) / ATR |
| `nearest_lvn_below_dist_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | (close - nearest LVN price below close) / ATR |
| `new_high_flag` |  | deprecated |  |  | Orphaned feature-history tombstone (Phase 170, todo 118): feature_transition_log has a row for this feature_name but no corresponding feature_registry row exists at migration time. This row exists solely so the transition-log replay has a valid concept_id to attach the preserved history to -- it is not a live feature and carries no concept_gate row. |
| `new_low_flag` |  | deprecated |  |  | Orphaned feature-history tombstone (Phase 170, todo 118): feature_transition_log has a row for this feature_name but no corresponding feature_registry row exists at migration time. This row exists solely so the transition-log replay has a valid concept_id to attach the preserved history to -- it is not a live feature and carries no concept_gate row. |
| `ob_bear_dist_atr` | structure | active | order_blocks | open, high, low, close, volume, _atr_raw_padded | abs(close - nearest bearish OB midpoint) / ATR |
| `ob_bull_dist_atr` | structure | active | order_blocks | open, high, low, close, volume, _atr_raw_padded | abs(close - nearest bullish OB midpoint) / ATR |
| `ob_mitigated_flag` | structure | active | order_blocks | open, high, low, close, volume, _atr_raw_padded | 1.0 if nearest OB fully mitigated else 0.0 |
| `ob_mitigation_pct` | structure | active | order_blocks | open, high, low, close, volume, _atr_raw_padded | fraction of nearest OB range retraced by price, [0,1] |
| `ob_strength` | structure | active | order_blocks | open, high, low, close, volume, _atr_raw_padded | order block impulse-volume strength, bounded [0,1] |
| `obv_z` | volume | active | obv_z | close, volume | On-balance volume (cumulative volume signed by close-to-close direction) z-scored over feature.obv.window bars, 0.0 on row 0, NaN until the window fills |
| `ofi_div` | volume | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | OFI divergence from price |
| `ofi_z` | volume | active | ofi_z | close, high, low, volume | Order flow imbalance z-score |
| `ofi_z_velocity` | quant | active | ofi_z_velocity | ofi_z | First difference of ofi_z, z-scored over feature.ofi_velocity.window bars, ofi_z is a z-scored close-location x volume proxy |
| `open_ret` | structure | active | prev_close_scalars | open, high, low, close | Overnight log return, log(open/prior close), 0.0 if the prior close is near zero, NaN on the first row |
| `open_vs_intraday` | structure | active | prev_close_scalars | open, high, low, close | Overnight log return minus the same bar open-to-close log return (open_ret - intraday_ret), NaN on the first row |
| `opening_gap_pct` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (session open - prior session close) / prior session close |
| `opening_range` | calendar | active | calendar_session | ts_dt | In opening range period flag |
| `opex_flag` | calendar | active | calendar_events | ts_dt | dow==Friday AND week_of_month==3 (monthly options expiration) |
| `overnight_gap` | structure | active | prev_close_scalars | open, high, low, close | Simple return from the prior close to this bar open, (open - prior close)/prior close, NaN on the first row |
| `overnight_gap_z` | structure | active | overnight_gap_z | open, close | overnight_gap z-scored over the trailing feature.overnight_gap.window bars, NaN until the window is full |
| `overnight_high_dist_atr` | session | deprecated |  |  | (overnight-block high - close) / ATR |
| `overnight_low_dist_atr` | session | deprecated |  |  | (close - overnight-block low) / ATR |
| `overnight_range_pct` | session | deprecated |  |  | (overnight high - overnight low) / overnight low |
| `parkinson_vol_velocity` | volatility | active | vol_velocity_diffs | parkinson_vol_z, garman_klass_vol_z, yang_zhang_vol_z | parkinson_vol_z_t - parkinson_vol_z_t-1 |
| `parkinson_vol_z` | volatility | active | parkinson_vol_z | high, low | z-score of rolling-avg ln(H/L)^2/(4ln2) |
| `poc_dist_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | Distance from volume POC in ATR units |
| `poc_rolling_dist_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | (close - rolling-track POC price) / ATR |
| `poc_session_rolling_divergence_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | (session POC price - rolling-track POC price) / ATR |
| `pool_count` | structure | active | liquidity_pools | high, low, close, _atr_raw_padded | total distinct liquidity pools in lookback window |
| `power_hour` | calendar | active | calendar_session | ts_dt | 1.0 if the bar UTC hour is in [feature.session.power_hour_start_utc_hour, feature.session.power_hour_end_utc_hour), else 0.0, not on 1d |
| `price_in_value_area` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | 1.0 if VAL <= close <= VAH else 0.0 |
| `price_percentile_fast` | structure | active | price_percentile_fast | close | rolling percentile rank of C fast |
| `price_percentile_slow` | structure | active | price_percentile_slow | close | rolling percentile rank of C slow |
| `price_position` | session | active | swing_structure | high, low, close, _atr_raw_padded | (close - recent swing low) / recent swing range, [0,1] |
| `price_vol_corr_fast` | volume | active | price_vol_corr | close, volume | rolling Pearson(\|log ret\|, volume) fast |
| `price_vol_corr_slow` | volume | active | price_vol_corr | close, volume | rolling Pearson(\|log ret\|, volume) slow |
| `prior_session_close_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (close - prior session close) / ATR |
| `prior_session_high_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (prior session high - close) / ATR |
| `prior_session_low_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (close - prior session low) / ATR |
| `quad_witching_flag` | calendar | active | calendar_events | ts_dt | opex_flag AND month mod 3 == 0 (quarterly quad-witching) |
| `quarter_cycle_cos` | calendar | active | calendar_cycles | ts_dt | cos(2*pi*quarter_position) |
| `quarter_cycle_sin` | calendar | active | calendar_cycles | ts_dt | sin(2*pi*quarter_position) |
| `quarter_momentum_product` | calendar | active | price_only_products | momentum_z_fast, hv_ratio, quarter_position | quarter_position * momentum_z_fast -- Quarter-end window dressing and dealer gamma unwind amplify existing momentum into the quarter close. |
| `quarter_position` | calendar | active | calendar_cycles | ts_dt | Position within calendar quarter [0,1] |
| `range_efficiency` | structure | active | prev_close_scalars | open, high, low, close | Net close-to-close move as a share of the bar range, abs(close - prior close)/(high - low), capped at 1.0, 0.0 on a zero-range bar |
| `range_pct_fast` | structure | active | range_pct_fast | close, high, low | (rolling_high-rolling_low)/C fast |
| `range_pct_slow` | structure | active | range_pct_slow | close, high, low | (rolling_high-rolling_low)/C slow |
| `range_position` | structure | active | bounded_window_scalars | high, low, close | Price position within bar range |
| `range_to_close` | volatility | active | range_to_close | high, low, close | Bar range as a fraction of its close, (high - low)/close, 0.0 if close is near zero |
| `range_vol_product` | volume | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | Interaction of bar range in ATR units with volume surprise: range_vs_atr x volume_z |
| `range_vs_atr` | structure | active | range_vs_atr | high, low, close, _atr_raw_padded | Bar range divided by Wilder ATR (period feature.adx.period), (high - low)/ATR, 0.0 when ATR is invalid |
| `rate_beta_z` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | zscore(rolling OLS slope of symbol daily log_ret on TLT daily log_ret) |
| `realized_var_ratio_fast` | volatility | active | realized_var_ratio_fast | close | var(ret,fast)/var(ret,slow) |
| `realized_var_ratio_slow` | volatility | active | realized_var_ratio_slow | close | var(ret,fast)/var(ret,slow) |
| `reclaim_velocity` | structure | active | liquidity_sweeps | high, low, close | speed of post-sweep price reclaim, bounded [0,1] |
| `rel_volume` | volume | active | rel_volume | volume | Relative volume vs rolling mean |
| `residual_beta_stability` |  | candidate | market_residual_pass_through | ext_market_residual_return, ext_idiosyncratic_volatility, ext_market_residual_z, ext_market_residual_lag1_acf, ext_residual_beta_stability | sample std (ddof=1) of the rolling equity beta over feature.residual_beta_stability.window |
| `resistance_age_bars` | session | active | support_resistance | high, low, close, volume, _atr_raw_padded, tf | bars since nearest resistance cluster last touch |
| `resistance_strength` | session | active | support_resistance | high, low, close, volume, _atr_raw_padded, tf | volume-weighted resistance cluster strength (capped per-member sum) |
| `ret_acf1_z` | momentum | active | ret_acf1_z | close | Return autocorrelation z-score |
| `ret_autocorr_1` | momentum | active | ret_autocorr | close | lag-1 Pearson autocorrelation of log returns |
| `ret_autocorr_5` | momentum | active | ret_autocorr | close | lag-5 Pearson autocorrelation of log returns |
| `ret_div_1h_1d` | cross_tf | active | cross_tf_divergence | ret_lag_1, ext_htf_last_log_ret | own 1h log return - last 1d log return |
| `ret_div_1m_5m` | cross_tf | deprecated |  |  | last 1m log return - own 5m log return (1m constituent has no same-row column; controls are same-tf short-horizon return proxies) |
| `ret_div_5m_1h` | cross_tf | active | cross_tf_divergence | ret_lag_1, ext_htf_last_log_ret | own 5m log return - last 1h log return |
| `ret_kurtosis_z_fast` | volatility | active | ret_kurtosis_z | close | z-score of rolling excess kurtosis fast |
| `ret_kurtosis_z_slow` | volatility | active | ret_kurtosis_z | close | z-score of rolling excess kurtosis slow |
| `ret_lag_1` | momentum | active | ret_lag_short | close | One-bar log return, log(close_t/close_t-1), 0.0 when history is too short |
| `ret_lag_2` | momentum | active | ret_lag_short | close | Two-bar log return, log(close_t/close_t-2), 0.0 when history is too short |
| `ret_lag_3` | momentum | active | ret_lag_short | close | Three-bar log return, log(close_t/close_t-3), 0.0 when history is too short |
| `ret_lag_fast` | momentum | active | ret_lag_fast | close | Log return of close over the last feature.ret_lag.fast bars, 0.0 when history is too short |
| `ret_lag_mid` | momentum | active | ret_lag_mid | close | Log return of close over the last feature.ret_lag.mid bars, 0.0 when history is too short |
| `ret_lag_slow` | momentum | active | ret_lag_slow | close | Log return of close over the last feature.ret_lag.slow bars, 0.0 when history is too short |
| `ret_skew_z` | volatility | active | ret_skew_z | close | Return distribution skewness z-score |
| `ret_vol_product_fast` | volume | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | ret_lag_fast x volume_z, positive for a rise on above-average volume or a fall on below-average volume |
| `ret_vol_ratio_fast` | volume | active | ret_vol_ratio_fast | ret_lag_fast, atr_z | ret_lag_fast divided by atr_z (signed ATR z-score, not ATR), so sign flips when ATR is below its mean, 0.0 when abs(atr_z) is near zero, unbounded |
| `reversion_hurst_product` | momentum | active | cache_products | momentum_z_fast, adx, momentum_reversal_z, hurst | momentum_reversal_z * hurst -- Short-term reversal is stronger when the series is anti-persistent (Hurst below 0.5) and weaker when it is trending. |
| `roll_spread` | volume | candidate | roll_spread | close | Roll (1984) implied spread: serial covariance of log close changes over feature.roll_spread.window return pairs (252: one trading year), NaN when the covariance is non-negative; declared memory = window + 1 |
| `rsi_fast` | oscillator | active | rsi_fast | close | Wilder RSI of close over feature.period.rsi.fast bars, 0 to 100, NaN until period + 1 closes |
| `rsi_mid` | oscillator | active | rsi_mid | close | Wilder RSI of close over feature.period.rsi.mid bars, 0 to 100, NaN until period + 1 closes |
| `rsi_slow` | oscillator | active | rsi_slow | close | Wilder RSI of close over feature.period.rsi.slow bars, 0 to 100, NaN until period + 1 closes |
| `rsi_velocity_fast` | momentum | active | rsi_velocity_fast | rsi_fast | First difference of rsi_fast, z-scored over feature.rsi_velocity.window bars, positive when RSI is rising faster than usual |
| `rsi_velocity_mid` | momentum | active | rsi_velocity_mid | rsi_mid | First difference of rsi_mid, z-scored over feature.rsi_velocity.window bars, positive when RSI is rising faster than usual |
| `rsi_velocity_slow` | momentum | active | rsi_velocity_slow | rsi_slow | First difference of rsi_slow, z-scored over feature.rsi_velocity.window bars, positive when RSI is rising faster than usual |
| `sb_corr_fast` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | rolling Pearson(log_ret(SPY), log_ret(TLT)) fast |
| `sb_corr_slow` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | rolling Pearson(log_ret(SPY), log_ret(TLT)) slow |
| `sb_corr_z` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | Daily SPY/TLT return correlation (sb_corr_fast) z-scored against its last feature.sb_corr.zscore_window values |
| `session_time_pos` | calendar | active | calendar_session | ts_dt | continuous [0,1] position within NY session |
| `shannon` | regime | active | bar_statistics_pass_through | ext_hurst, ext_shannon, ext_garch_ratio, ext_hma_slope_z, ext_adx | Shannon entropy of return distribution |
| `size_proxy` |  | candidate | size_proxy | close, volume | mean ln(close * volume) over feature.size_proxy.window own-timeframe bars |
| `smc_trend_direction` | structure | active | bos_choch | high, low, close, _atr_raw_padded | swing-structure trend: 1.0 up / -1.0 down / 0.0 neutral |
| `sr_level_count` | session | active | support_resistance | high, low, close, volume, _atr_raw_padded, tf | total distinct S/R clusters in lookback window |
| `sr_resist_dist` | session | active | support_resistance | high, low, close, volume, _atr_raw_padded, tf | Distance to nearest resistance zone |
| `sr_support_dist` | session | active | support_resistance | high, low, close, volume, _atr_raw_padded, tf | Distance to nearest support zone |
| `ssl_dist_atr` | structure | active | liquidity_pools | high, low, close, _atr_raw_padded | (close - nearest sell-side liquidity level) / ATR |
| `ssl_touches` | structure | active | liquidity_pools | high, low, close, _atr_raw_padded | touch count for nearest sell-side liquidity pool |
| `stoch_k_fast` | structure | active | stoch_k_fast | close, high, low | Close within the highest-high to lowest-low range of the last feature.breakout.stoch_window_fast bars, 0 to 1, NaN on a flat range |
| `stoch_k_slow` | structure | active | stoch_k_slow | close, high, low | Close within the highest-high to lowest-low range of the last feature.breakout.stoch_window_slow bars, 0 to 1, NaN on a flat range |
| `streak_z` | volatility | active | streak_z | close | z-score of signed directional streak length |
| `struct_accel_bias` | session | active | swing_momentum | high, low, volume | HH+HL (+1) / LH+LL (-1) / mixed (0) |
| `struct_energy` | session | active | swing_momentum | high, low, volume | clamp(amplitude_ratio * speed_factor / energy_divisor, 0, 1) |
| `structure_integrity` | session | active | swing_structure | high, low, close, _atr_raw_padded | 1 - overlap_count / max_overlaps, [0,1] |
| `supply_dist_atr` | structure | active | supply_demand_zones | open, high, low, close, _atr_raw_padded, _fvg_midpoint, _price_in_premium | (nearest supply zone midpoint - close) / ATR |
| `supply_freshness` | structure | active | supply_demand_zones | open, high, low, close, _atr_raw_padded, _fvg_midpoint, _price_in_premium | nearest supply zone freshness/decay score, bounded [0,1] |
| `support_age_bars` | session | active | support_resistance | high, low, close, volume, _atr_raw_padded, tf | bars since nearest support cluster last touch |
| `support_strength` | session | active | support_resistance | high, low, close, volume, _atr_raw_padded, tf | volume-weighted support cluster strength (capped per-member sum) |
| `sweep_detected` | structure | deprecated |  |  | 1.0 if a liquidity sweep fired this bar else 0.0 |
| `sweep_strength` | structure | active | liquidity_sweeps | high, low, close | liquidity sweep wick-beyond-depth strength, bounded [0,1] |
| `swing_amplitude_expanding` | session | active | swing_momentum | high, low, volume | 1 if last 3 amplitudes monotonically increasing else 0 |
| `swing_amplitude_intensity` | session | active | swing_momentum | high, low, volume | linear_ramp(amplitude_ratio) when expanding else 0, [0,1] |
| `swing_amplitude_ratio` | session | active | swing_momentum | high, low, volume | last swing ATR-amplitude / mean of last 3 amplitudes |
| `swing_high_age_bars` | session | active | swing_structure | high, low, close, _atr_raw_padded | bars since most recent confirmed swing high |
| `swing_high_dist_atr` | session | active | swing_structure | high, low, close, _atr_raw_padded | (nearest confirmed swing high - close) / ATR |
| `swing_high_type` | session | active | swing_structure | high, low, close, _atr_raw_padded | higher-high (+1) / lower-high (-1) vs prior confirmed swing high |
| `swing_low_age_bars` | session | active | swing_structure | high, low, close, _atr_raw_padded | bars since most recent confirmed swing low |
| `swing_low_dist_atr` | session | active | swing_structure | high, low, close, _atr_raw_padded | (close - nearest confirmed swing low) / ATR |
| `swing_low_type` | session | active | swing_structure | high, low, close, _atr_raw_padded | higher-low (+1) / lower-low (-1) vs prior confirmed swing low |
| `swing_pattern` | session | active | swing_structure | high, low, close, _atr_raw_padded | HH+HL (+1) / LH+LL (-1) / mixed (0) |
| `swing_velocity_bars` | session | active | swing_momentum | high, low, volume | bars elapsed for the most recent swing leg |
| `swing_velocity_bias` | session | active | swing_momentum | high, low, volume | accelerating (+1) / decelerating (-1) / stable (0) |
| `swing_volume_confirmation` | session | active | swing_momentum | high, low, volume | mean volume over most recent swing leg / mean volume over lookback |
| `tdom_cos` | calendar | active | calendar_cycles | ts_dt | cos(2*pi*trading_day_of_month/weekdays_in_month) |
| `tdom_sin` | calendar | active | calendar_cycles | ts_dt | sin(2*pi*trading_day_of_month/weekdays_in_month) |
| `tip_tlt_ret_z` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | zscore(log_ret(TIP) - log_ret(TLT)) |
| `trend_direction` | session | active | swing_structure | high, low, close, _atr_raw_padded | dominant swing-leg direction: +1 bullish / -1 bearish / 0 tie |
| `trend_duration_bars` | session | active | swing_structure | high, low, close, _atr_raw_padded | bars since start of current directional swing streak |
| `trend_leg_count` | session | active | swing_structure | high, low, close, _atr_raw_padded | count of dominant-direction swing legs |
| `trend_strength` | session | active | swing_structure | high, low, close, _atr_raw_padded | dominant-leg fraction, ATR/price-range scaled, [0,1] |
| `true_range_pct` | volatility | active | true_range_pct | high, low, close | True range max(H-L, abs(H-prior C), abs(L-prior C)) as a fraction of close, 0.0 on row 0 |
| `up_vol_body_diff` | volume | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | up_vol_ratio_fast - body_ratio |
| `up_vol_ratio_fast` | volume | active | up_vol_ratio | volume, open, close | Share of volume over the last feature.up_vol_ratio.fast bars that traded on bars closing above their open, 0 to 1, 0.5 if no volume |
| `up_vol_ratio_slow` | volume | active | up_vol_ratio | volume, open, close | Share of volume over the last feature.up_vol_ratio.slow bars that traded on bars closing above their open, 0 to 1, 0.5 if no volume |
| `updown_ratio_fast` | volatility | active | updown_ratio_fast | close | count(up)/count(down) fast |
| `updown_ratio_slow` | volatility | active | updown_ratio_slow | close | count(up)/count(down) slow |
| `upper_wick_ratio` | structure | active | bar_shape | open, high, low, close | Share of the bar range above the body, (high - max(open, close))/(high - low), in 0 to 1, NaN on a zero-range bar |
| `va_position` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | Position within value area |
| `va_width_atr` | session | active | session_vp | ts_dt, high, low, close, volume, _poc_price_rolling, _atr_raw_padded | Width of the current session profile value area, (VAH - VAL)/ATR, with the value area share set by feature.session_vp.value_area_pct, not on 1d |
| `variance_ratio_fast` | volatility | active | variance_ratio | close | Lo-MacKinlay VR fast, ~1.0 under random walk |
| `variance_ratio_momentum_product` | volatility | active | variance_ratio_product | momentum_z_fast, variance_ratio_fast | variance_ratio_fast * momentum_z_fast -- Momentum is informative when the variance ratio indicates trending microstructure and is noise when it indicates mean reversion. |
| `variance_ratio_slow` | volatility | active | variance_ratio | close | Lo-MacKinlay VR slow, ~1.0 under random walk |
| `vix_reversion_product` | macro | active | macro_products | yield_slope_z, momentum_z_fast, vix_z, momentum_reversal_z | vix_z * momentum_reversal_z -- The short-term reversal premium is larger in high-volatility regimes, where liquidity provision is compensated more. |
| `vix_z` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | Z-score of SPY realized volatility (std of daily log returns over feature.cross_asset.rv_window), a VIX proxy, over feature.vix.zscore_window |
| `vol_acceleration` | volume | active | vol_acceleration | volume | Volume growth ratio, volume_t/volume_t-1, NaN on row 0 or when the prior bar volume is near zero |
| `vol_asymmetry_z` | volatility | active | vol_asymmetry_z | close | z-score of std(ret\|up)/std(ret\|down) |
| `vol_body_product` | volume | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | body_ratio x volume_z, positive for an up bar on above-average volume or a down bar on below-average volume |
| `vol_of_vol` | volatility | active | vol_of_vol | atr_z | z-score of rolling std(atr_z) |
| `vol_percentile` | volume | active | vol_percentile | volume | rolling percentile rank of V_t |
| `vol_persistence` | volume | active | vol_persistence | volume | lag-1 autocorrelation of V |
| `vol_range_ratio` | volume | active | vol_range_ratio | volume, high, low | V_t/(H-L) normalized over N |
| `vol_ratio` | volatility | active | bounded_window_scalars | high, low, close | Short/long volatility ratio |
| `vol_skew_product` | volume | active | flow_products | ofi_z, momentum_z_fast, body_ratio, volume_z, ret_lag_fast, range_vs_atr, up_vol_ratio_fast, ret_skew_z, dist_from_high_fast, efficiency_ratio_fast | Interaction of return skewness with volume surprise: ret_skew_z (z-scored rolling skew of log returns) x volume_z |
| `vol_std_z` | volume | active | vol_std_z | volume | z-score of rolling std(V) |
| `vol_trend_ratio` | volume | active | vol_trend_ratio | volume | Mean volume of the last feature.vol_trend.fast bars over mean volume of the last feature.vol_trend.slow bars, 1.0 until slow window is full |
| `vol_velocity_z` | volatility | active | vol_velocity_z | atr_z | z-score of rolling atr_z velocity |
| `volatility_rank_z` | volatility | deprecated |  |  | Cross-sectional volatility rank z-score |
| `volume_rank_z` | volume | deprecated |  |  | Cross-sectional volume rank z-score |
| `volume_z` | volume | active | volume_z | volume | Volume z-scored over the trailing feature.volume.zscore_window bars, NaN until the window is full |
| `volume_z_velocity` | volume | active | volume_z_velocity | volume_z | First difference of volume_z, z-scored over feature.volume_velocity.window bars, positive when volume surprise is rising |
| `vwap_dev_sigma` | volume | active | vwap_dev_sigma | open, high, low, close, volume | VWAP deviation in sigma units |
| `vwap_dev_sigma_velocity` | volume | active | vwap_dev_sigma_velocity | vwap_dev_sigma | zscore(diff(vwap_dev_sigma)) |
| `week_of_month_cos` | calendar | active | calendar_cycles | ts_dt | Cosine of the week of month, (day - 1)//7 + 1, on a 5-week circle, timestamp only, no price input, -1 to 1 |
| `week_of_month_sin` | calendar | active | calendar_cycles | ts_dt | Sine of the week of month, (day - 1)//7 + 1, on a 5-week circle, timestamp only, no price input, -1 to 1 |
| `week_of_year_cos` | calendar | active | calendar_cycles | ts_dt | Cosine of the ISO week number on a 52-week circle, timestamp only, no price input, -1 to 1 |
| `week_of_year_sin` | calendar | active | calendar_cycles | ts_dt | Sine of the ISO week number on a 52-week circle, timestamp only, no price input, -1 to 1 |
| `weekly_pivot_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (close - weekly pivot) / ATR |
| `weekly_r1_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (weekly R1 - close) / ATR |
| `weekly_r2_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (weekly R2 - close) / ATR |
| `weekly_s1_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (close - weekly S1) / ATR |
| `weekly_s2_dist_atr` | session | active | session_levels | ts_dt, open, high, low, close, volume, _atr_raw_padded | (close - weekly S2) / ATR |
| `yang_zhang_vol_velocity` | volatility | active | vol_velocity_diffs | parkinson_vol_z, garman_klass_vol_z, yang_zhang_vol_z | yang_zhang_vol_z_t - yang_zhang_vol_z_t-1 |
| `yang_zhang_vol_z` | volatility | active | yang_zhang_vol_z | open, close | z-score of rolling Yang-Zhang variance |
| `yield_slope_momentum_product` | macro | active | macro_products | yield_slope_z, momentum_z_fast, vix_z, momentum_reversal_z | yield_slope_z * momentum_z_fast -- Term-structure regime conditions equity momentum -- the carry-times-term-structure candidate source. |
| `yield_slope_z` | macro | active | macro_pass_through | ext_vix_z, ext_flight_quality, ext_yield_slope_z, ext_tip_tlt_ret_z, ext_hyg_lqd_ret_z, ext_sb_corr_fast, ext_sb_corr_slow, ext_sb_corr_z, ext_equity_beta_z, ext_rate_beta_z, ext_flight_quality_trailing | Yield curve slope z-score |
| `zone_friction_score` | structure | active | supply_demand_zones | open, high, low, close, _atr_raw_padded, _fvg_midpoint, _price_in_premium | freshness * strength * 1/(1+dist_atr) of higher-friction nearest zone, bounded [0,1] |

-- 676: retire 34 APR keys that no code reads (todo 780, owner approved 2026-12-13).
--
-- Checked per key: literal and prefix references, keys built from a prefix in config
-- (alpha.regime.groups params_prefix), dashboard, scripts, tools, planned work and the worktrees
-- of runs in flight. Nothing hashes the whole alpha.% dict, so no job key moves. The 17
-- alpha.*_regime.* keys on the same frozen list are read by prefix and stay.
--
-- HOLD: apply only after select_books, the trim-last check and the 746 capture and replays have
-- run (they read APR; lead ruling 2026-12-13). State and schema rows go; config_history keeps the audit trail
-- (as 675). Idempotent. Rollback: re-run the seeding migrations, then restore these values,
-- the ones in config_state on 2026-12-13:
--
--   alpha.concept_registry.ensemble_strategy_min_new_observations = 2000
--   alpha.concept_registry.ensemble_strategy_min_observations = 1000
--   alpha.concept_registry.ensemble_strategy_min_promotion_consecutive = 2
--   alpha.construction.attribution_max_static_r2 = 0.50
--   alpha.construction.cost_hurdle_bps_round_trip = [1, 3, 5, 10]
--   alpha.construction.decile_fraction = 0.10
--   alpha.construction.null_p_threshold = 0.05
--   alpha.construction.null_shuffles = 40
--   alpha.ic.bootstrap_early_stop.check_interval = 200
--   alpha.ic.bootstrap_early_stop.enabled = true
--   alpha.ic.bootstrap_early_stop.min_resamples = 200
--   alpha.ic.bootstrap_early_stop.stable_checks = 2
--   alpha.ic.bootstrap_early_stop.tol = 0.002
--   alpha.ic.bootstrap_numba_kernel = true
--   alpha.ic.earnings_season_conditioned = false
--   alpha.ic.max_cell_rows = 15000000
--   alpha.ic.min_obs_daily_features = 1000
--   alpha.ic.min_obs_per_regime = 3000
--   alpha.ic.min_observations = 500
--   alpha.ic.partial_fdr_alpha = 0.05
--   alpha.ic.refresh_min_new_fraction = 0
--   alpha.ic.sharpe_min_windows = 30
--   alpha.ic.walk_forward_folds = 3
--   alpha.regime.breadth_bear = 0.40
--   alpha.regime.breadth_bull = 0.60
--   alpha.regime.ma_window = 200
--   alpha.regime.vix_high_pct = 0.67
--   alpha.regime.vix_low_pct = 0.33
--   alpha.vector.v1_quant.members = momentum_z_5,momentum_z_20,hma_slope_z,range_position,bar_close_pos,atr_z,vol_ratio,ctf_momentum
--   feature.zone_engine.min_stop_distance_atr.equity = 0.5
--   feature.zone_engine.min_stop_distance_atr.futures = 0.4
--   feature.zone_engine.min_stop_distance_atr.fx = 0.3
--   infra.dividend_event.lookback_years = 1
--   infra.ic.max_unrouted_symbols = 1

BEGIN;

DELETE FROM config_state WHERE config_key IN (
    'alpha.concept_registry.ensemble_strategy_min_new_observations',
    'alpha.concept_registry.ensemble_strategy_min_observations',
    'alpha.concept_registry.ensemble_strategy_min_promotion_consecutive',
    'alpha.construction.attribution_max_static_r2',
    'alpha.construction.cost_hurdle_bps_round_trip',
    'alpha.construction.decile_fraction',
    'alpha.construction.null_p_threshold',
    'alpha.construction.null_shuffles',
    'alpha.ic.bootstrap_early_stop.check_interval',
    'alpha.ic.bootstrap_early_stop.enabled',
    'alpha.ic.bootstrap_early_stop.min_resamples',
    'alpha.ic.bootstrap_early_stop.stable_checks',
    'alpha.ic.bootstrap_early_stop.tol',
    'alpha.ic.bootstrap_numba_kernel',
    'alpha.ic.earnings_season_conditioned',
    'alpha.ic.max_cell_rows',
    'alpha.ic.min_obs_daily_features',
    'alpha.ic.min_obs_per_regime',
    'alpha.ic.min_observations',
    'alpha.ic.partial_fdr_alpha',
    'alpha.ic.refresh_min_new_fraction',
    'alpha.ic.sharpe_min_windows',
    'alpha.ic.walk_forward_folds',
    'alpha.regime.breadth_bear',
    'alpha.regime.breadth_bull',
    'alpha.regime.ma_window',
    'alpha.regime.vix_high_pct',
    'alpha.regime.vix_low_pct',
    'alpha.vector.v1_quant.members',
    'feature.zone_engine.min_stop_distance_atr.equity',
    'feature.zone_engine.min_stop_distance_atr.futures',
    'feature.zone_engine.min_stop_distance_atr.fx',
    'infra.dividend_event.lookback_years',
    'infra.ic.max_unrouted_symbols'
);

DELETE FROM config_schema WHERE config_key IN (
    'alpha.concept_registry.ensemble_strategy_min_new_observations',
    'alpha.concept_registry.ensemble_strategy_min_observations',
    'alpha.concept_registry.ensemble_strategy_min_promotion_consecutive',
    'alpha.construction.attribution_max_static_r2',
    'alpha.construction.cost_hurdle_bps_round_trip',
    'alpha.construction.decile_fraction',
    'alpha.construction.null_p_threshold',
    'alpha.construction.null_shuffles',
    'alpha.ic.bootstrap_early_stop.check_interval',
    'alpha.ic.bootstrap_early_stop.enabled',
    'alpha.ic.bootstrap_early_stop.min_resamples',
    'alpha.ic.bootstrap_early_stop.stable_checks',
    'alpha.ic.bootstrap_early_stop.tol',
    'alpha.ic.bootstrap_numba_kernel',
    'alpha.ic.earnings_season_conditioned',
    'alpha.ic.max_cell_rows',
    'alpha.ic.min_obs_daily_features',
    'alpha.ic.min_obs_per_regime',
    'alpha.ic.min_observations',
    'alpha.ic.partial_fdr_alpha',
    'alpha.ic.refresh_min_new_fraction',
    'alpha.ic.sharpe_min_windows',
    'alpha.ic.walk_forward_folds',
    'alpha.regime.breadth_bear',
    'alpha.regime.breadth_bull',
    'alpha.regime.ma_window',
    'alpha.regime.vix_high_pct',
    'alpha.regime.vix_low_pct',
    'alpha.vector.v1_quant.members',
    'feature.zone_engine.min_stop_distance_atr.equity',
    'feature.zone_engine.min_stop_distance_atr.futures',
    'feature.zone_engine.min_stop_distance_atr.fx',
    'infra.dividend_event.lookback_years',
    'infra.ic.max_unrouted_symbols'
);

COMMIT;

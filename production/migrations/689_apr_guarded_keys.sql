-- Migration 689: a guard on who may write result-moving APR keys (todo 812; design logs/lead/apr-guard-design-1219.md,
-- opus review 2026-12-19)
--
-- Gap: migration 632 validates a value and requires a history row for each state write, and 633 makes history
-- append-only with rising versions, but nothing says who may write. 48 config_history rows (2026-06 to 2026-10) were
-- written by sessions or by hand (changed_by brandon, lead, claude_session and others), six of them on result-moving
-- keys. Nothing in src, services, scripts or tools writes APR at run time except ConfigService.set.
--
-- Change: config_guarded_key lists the result-moving keys (247 when written, from the code reads: the feature factory
-- config including HMM, the ic_measure computational keys for 1d, 1h, 15m and 5m, the select_books StepM keys with
-- alpha.research.vintage_id, the run_spec budget and contribution keys, alpha.ic_measure.horizons, the ic_sweep recorder
-- thresholds, and the literal alpha.(selection|validation|research|ic) keys read in research and
-- statistics modules). A BEFORE INSERT trigger on config_history refuses a row for a guarded key unless changed_by
-- matches ^(migration[_:-][0-9]+|history_backfill_[0-9]+) and the reason is non-blank, or the transaction sets
-- indicagent.config_history_rewrite (633's bypass; tests/integration/db.py write_apr sets it). Only new rows are judged;
-- the 48 existing rows stay. The FK to config_schema has no cascade: deleting a guarded key's schema row would make
-- readers fall back silently to code defaults, and the FK refuses that.
--
-- Not guarded: infra.* (run_guarded floors, infra.ic_measure.*), the operational ic_measure keys (alpha.ic.feature_block_columns
-- and the fetch and chunk keys), and threshold.bar_integrity.* (it moves which bars the bar-integrity data path admits,
-- so data can change without this guard noticing).
--
-- Limits (a tripwire, not a boundary): changed_by is free text, so a session can write the string migration_999; a
-- superuser, session_replication_role = replica or ALTER TABLE ... DISABLE TRIGGER bypass the trigger. The audit in
-- tools/check_apr_guard.py (--live) checks that every guarded-key history row written after the guard (history timestamp from the
-- earliest config_guarded_key.created_at) whose changed_by is a migration label names a committed file in production/migrations
-- that mentions the key, so a forged label is found afterwards. Older rows predate the trigger and are not judged (129 of 244
-- migration-labelled rows on these keys name a migration file that no longer exists or that builds the key name in a loop). Emergency
-- path for a guarded key: a committed production/migrations/NNN_revert_<key>.sql applied with psql -f (minutes).
--
-- Seed: INSERT ... SELECT joined to config_schema, so a database that lacks a key (the CI replay of the schema baseline)
-- holds fewer rows; the DO block asserts the seeded count equals the number of listed keys present in config_schema, not a
-- fixed number. Idempotent (CREATE ... IF NOT EXISTS, OR REPLACE, DROP TRIGGER IF EXISTS, ON CONFLICT DO NOTHING).
-- No column type change, so no VACUUM. Reverse: DROP TRIGGER trg_config_history_guarded_writer ON config_history;
-- DROP FUNCTION fn_config_history_guarded_writer(); DROP TABLE config_guarded_key.

BEGIN;

CREATE TABLE IF NOT EXISTS config_guarded_key (
    config_key text PRIMARY KEY REFERENCES config_schema (config_key),
    group_name text NOT NULL,
    reason text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
);
COMMENT ON TABLE config_guarded_key IS 'APR keys whose value moves results (todo 812). A config_history row for one needs a migration changed_by and a reason (trg_config_history_guarded_writer).';
COMMENT ON COLUMN config_guarded_key.group_name IS 'Where the code reads the key: feature_factory, ic_measure, ic_sweep, select_books or research_statistics.';
COMMENT ON COLUMN config_guarded_key.reason IS 'Why the key is result-moving.';
COMMENT ON COLUMN config_guarded_key.created_at IS 'When the guard took the key; tools/check_apr_guard.py audits only history rows written from the earliest created_at.';

CREATE TEMP TABLE _guard_seed (config_key text PRIMARY KEY, group_name text NOT NULL) ON COMMIT DROP;
INSERT INTO _guard_seed (config_key, group_name) VALUES
    ('alpha.hmm.covariance_ridge', 'feature_factory'),
    ('alpha.hmm.momentum_vol_floor', 'feature_factory'),
    ('alpha.hmm.random_state', 'feature_factory'),
    ('alpha.hmm.walk_forward.initial_warmup_bars.15m', 'feature_factory'),
    ('alpha.hmm.walk_forward.initial_warmup_bars.1d', 'feature_factory'),
    ('alpha.hmm.walk_forward.initial_warmup_bars.1h', 'feature_factory'),
    ('alpha.hmm.walk_forward.initial_warmup_bars.5m', 'feature_factory'),
    ('alpha.hmm.walk_forward.refit_every_bars.15m', 'feature_factory'),
    ('alpha.hmm.walk_forward.refit_every_bars.1d', 'feature_factory'),
    ('alpha.hmm.walk_forward.refit_every_bars.1h', 'feature_factory'),
    ('alpha.hmm.walk_forward.refit_every_bars.5m', 'feature_factory'),
    ('alpha.hmm_volatility.covariance_type', 'feature_factory'),
    ('alpha.hmm_volatility.n_components', 'feature_factory'),
    ('alpha.hmm_volatility.vol_of_vol_window', 'feature_factory'),
    ('alpha.hmm_volatility.vol_window', 'feature_factory'),
    ('alpha.ic.bootstrap_block_size.15m', 'ic_measure'),
    ('alpha.ic.bootstrap_block_size.1d', 'ic_measure'),
    ('alpha.ic.bootstrap_block_size.1h', 'ic_measure'),
    ('alpha.ic.bootstrap_block_size.5m', 'ic_measure'),
    ('alpha.ic.bootstrap_resamples', 'ic_measure'),
    ('alpha.ic.bootstrap_seed', 'ic_measure'),
    ('alpha.ic.canary_rng_seed', 'feature_factory'),
    ('alpha.ic.fdr_alpha', 'ic_measure'),
    ('alpha.ic.hac_max_lag', 'ic_measure'),
    ('alpha.ic.min_reliable_n', 'ic_measure'),
    ('alpha.ic.subsample_min_stride', 'ic_measure'),
    ('alpha.ic_measure.degenerate_std', 'ic_measure'),
    ('alpha.ic_measure.horizons', 'ic_measure'),
    ('alpha.ic_measure.monitor_degenerate_std', 'ic_measure'),
    ('alpha.ic_measure.monitor_window_sessions', 'ic_measure'),
    ('alpha.ic_sweep.min_bar_fraction', 'ic_sweep'),
    ('alpha.ic_sweep.min_names_per_session', 'ic_sweep'),
    ('alpha.research.budget_m', 'research_statistics'),
    ('alpha.research.contribution.cluster_corr', 'research_statistics'),
    ('alpha.research.contribution.shapley_exact_max_families', 'research_statistics'),
    ('alpha.research.contribution.shapley_samples', 'research_statistics'),
    ('alpha.research.contribution.shapley_seed', 'research_statistics'),
    ('alpha.research.screen_alpha', 'research_statistics'),
    ('alpha.research.segment.idio_vol_window_sessions', 'research_statistics'),
    ('alpha.research.segment.liquidity_window_sessions', 'research_statistics'),
    ('alpha.research.segment.min_names', 'research_statistics'),
    ('alpha.research.segment.min_tested_sessions', 'research_statistics'),
    ('alpha.research.term_structure.min_band_shifts', 'research_statistics'),
    ('alpha.research.vintage_id', 'select_books'),
    ('alpha.selection.stepm.block_mean_sessions', 'select_books'),
    ('alpha.selection.stepm.fwer', 'select_books'),
    ('alpha.selection.stepm.reps', 'select_books'),
    ('alpha.selection.stepm.seed', 'select_books'),
    ('alpha.validation.oos_start', 'research_statistics'),
    ('feature.adx.period', 'feature_factory'),
    ('feature.amihud.min_valid_fraction', 'feature_factory'),
    ('feature.amihud.zscore_window', 'feature_factory'),
    ('feature.atr_normalization.min_atr_pct', 'feature_factory'),
    ('feature.bars_since_extreme_move.sigma_threshold', 'feature_factory'),
    ('feature.bars_since_vol_spike.threshold', 'feature_factory'),
    ('feature.bb_pct_b.fast', 'feature_factory'),
    ('feature.bb_pct_b.slow', 'feature_factory'),
    ('feature.breakout.dist_window_fast', 'feature_factory'),
    ('feature.breakout.dist_window_slow', 'feature_factory'),
    ('feature.breakout.efficiency_window_fast', 'feature_factory'),
    ('feature.breakout.efficiency_window_slow', 'feature_factory'),
    ('feature.breakout.percentile_window_fast', 'feature_factory'),
    ('feature.breakout.percentile_window_slow', 'feature_factory'),
    ('feature.breakout.range_window_fast', 'feature_factory'),
    ('feature.breakout.range_window_slow', 'feature_factory'),
    ('feature.breakout.stoch_window_fast', 'feature_factory'),
    ('feature.breakout.stoch_window_slow', 'feature_factory'),
    ('feature.cmf.period', 'feature_factory'),
    ('feature.cross_asset.rv_window', 'feature_factory'),
    ('feature.ctf.higher_tf_map', 'feature_factory'),
    ('feature.ctf.momentum_horizon', 'feature_factory'),
    ('feature.ctf.vwap_window', 'feature_factory'),
    ('feature.cvd.slope_bars', 'feature_factory'),
    ('feature.cvd_velocity.window', 'feature_factory'),
    ('feature.dividend_yield.window', 'feature_factory'),
    ('feature.dollar_vol.window', 'feature_factory'),
    ('feature.downside_deviation.window', 'feature_factory'),
    ('feature.earnings_season.end_days', 'feature_factory'),
    ('feature.earnings_season.start_days', 'feature_factory'),
    ('feature.factor_beta.window', 'feature_factory'),
    ('feature.factor_beta.zscore_window', 'feature_factory'),
    ('feature.fib.cluster_atr_divisor', 'feature_factory'),
    ('feature.flight_quality.window', 'feature_factory'),
    ('feature.garch.window', 'feature_factory'),
    ('feature.garman_klass_vol.window', 'feature_factory'),
    ('feature.garman_klass_vol.zscore_window', 'feature_factory'),
    ('feature.high_52w.window', 'feature_factory'),
    ('feature.high_low_corr.window', 'feature_factory'),
    ('feature.high_low_spread.window', 'feature_factory'),
    ('feature.hma.period', 'feature_factory'),
    ('feature.hmm.churn_window', 'feature_factory'),
    ('feature.hmm.covariance_type', 'feature_factory'),
    ('feature.hmm.full_cov_min_obs', 'feature_factory'),
    ('feature.hmm.min_hold_bars', 'feature_factory'),
    ('feature.hmm.min_obs_factor', 'feature_factory'),
    ('feature.hmm.min_state_occupation', 'feature_factory'),
    ('feature.hmm.n_components', 'feature_factory'),
    ('feature.hmm.n_iter', 'feature_factory'),
    ('feature.hmm.obs_momentum_window', 'feature_factory'),
    ('feature.hmm.obs_vol_of_vol_window', 'feature_factory'),
    ('feature.hmm.vol_window', 'feature_factory'),
    ('feature.hurst.window', 'feature_factory'),
    ('feature.hv.fast', 'feature_factory'),
    ('feature.hv.ratio_window', 'feature_factory'),
    ('feature.hv.slow', 'feature_factory'),
    ('feature.hyg_lqd.zscore_window', 'feature_factory'),
    ('feature.idiosyncratic_volatility.window', 'feature_factory'),
    ('feature.intraday_noise.window', 'feature_factory'),
    ('feature.market_residual.lag1_acf_window', 'feature_factory'),
    ('feature.market_residual.z_window', 'feature_factory'),
    ('feature.max_daily_return.window', 'feature_factory'),
    ('feature.max_drawdown.window', 'feature_factory'),
    ('feature.mfi.fast', 'feature_factory'),
    ('feature.mfi.slow', 'feature_factory'),
    ('feature.momentum.window_fast', 'feature_factory'),
    ('feature.momentum.window_mid', 'feature_factory'),
    ('feature.momentum.window_slow', 'feature_factory'),
    ('feature.momentum.zscore_window', 'feature_factory'),
    ('feature.momentum_velocity.window', 'feature_factory'),
    ('feature.obv.window', 'feature_factory'),
    ('feature.ofi.zscore_window', 'feature_factory'),
    ('feature.ofi_velocity.window', 'feature_factory'),
    ('feature.overnight_gap.window', 'feature_factory'),
    ('feature.parkinson_vol.window', 'feature_factory'),
    ('feature.parkinson_vol.zscore_window', 'feature_factory'),
    ('feature.period.aroon.fast', 'feature_factory'),
    ('feature.period.aroon.slow', 'feature_factory'),
    ('feature.period.cci.fast', 'feature_factory'),
    ('feature.period.cci.mid', 'feature_factory'),
    ('feature.period.cci.slow', 'feature_factory'),
    ('feature.period.rsi.fast', 'feature_factory'),
    ('feature.period.rsi.mid', 'feature_factory'),
    ('feature.period.rsi.slow', 'feature_factory'),
    ('feature.price_vol_corr.fast', 'feature_factory'),
    ('feature.price_vol_corr.slow', 'feature_factory'),
    ('feature.realized_var.fast', 'feature_factory'),
    ('feature.realized_var.slow', 'feature_factory'),
    ('feature.residual_beta_stability.window', 'feature_factory'),
    ('feature.ret_acf.window', 'feature_factory'),
    ('feature.ret_acf.zscore_window', 'feature_factory'),
    ('feature.ret_autocorr.window', 'feature_factory'),
    ('feature.ret_kurtosis.fast', 'feature_factory'),
    ('feature.ret_kurtosis.slow', 'feature_factory'),
    ('feature.ret_kurtosis.zscore_window', 'feature_factory'),
    ('feature.ret_lag.fast', 'feature_factory'),
    ('feature.ret_lag.mid', 'feature_factory'),
    ('feature.ret_lag.slow', 'feature_factory'),
    ('feature.ret_skew.window', 'feature_factory'),
    ('feature.ret_skew.zscore_window', 'feature_factory'),
    ('feature.roll_spread.window', 'feature_factory'),
    ('feature.rsi_velocity.window', 'feature_factory'),
    ('feature.sb_corr.window_fast', 'feature_factory'),
    ('feature.sb_corr.window_slow', 'feature_factory'),
    ('feature.sb_corr.zscore_window', 'feature_factory'),
    ('feature.session.ny_end_utc_hour', 'feature_factory'),
    ('feature.session.ny_start_utc_hour', 'feature_factory'),
    ('feature.session.ny_start_utc_minute', 'feature_factory'),
    ('feature.session.opening_range_end_minute', 'feature_factory'),
    ('feature.session.opening_range_start_minute', 'feature_factory'),
    ('feature.session.overlap_end_utc_hour', 'feature_factory'),
    ('feature.session.overlap_start_utc_hour', 'feature_factory'),
    ('feature.session.power_hour_end_utc_hour', 'feature_factory'),
    ('feature.session.power_hour_start_utc_hour', 'feature_factory'),
    ('feature.session_vp.hvn_threshold', 'feature_factory'),
    ('feature.session_vp.lvn_threshold', 'feature_factory'),
    ('feature.session_vp.n_buckets', 'feature_factory'),
    ('feature.session_vp.rolling_window', 'feature_factory'),
    ('feature.session_vp.value_area_pct', 'feature_factory'),
    ('feature.size_proxy.window', 'feature_factory'),
    ('feature.smc.bos_choch.lookback', 'feature_factory'),
    ('feature.smc.bos_choch.swing_neighbor', 'feature_factory'),
    ('feature.smc.fvg.lookback', 'feature_factory'),
    ('feature.smc.liquidity_pools.equal_level_tolerance_atr_mult', 'feature_factory'),
    ('feature.smc.liquidity_pools.lookback', 'feature_factory'),
    ('feature.smc.liquidity_pools.session_bars', 'feature_factory'),
    ('feature.smc.liquidity_pools.significance_weights', 'feature_factory'),
    ('feature.smc.liquidity_pools.swing_neighbor', 'feature_factory'),
    ('feature.smc.liquidity_sweeps.depth_ramp_max_pct', 'feature_factory'),
    ('feature.smc.liquidity_sweeps.lookback', 'feature_factory'),
    ('feature.smc.liquidity_sweeps.reclaim_bars', 'feature_factory'),
    ('feature.smc.liquidity_sweeps.reclaim_velocity_ramp_max', 'feature_factory'),
    ('feature.smc.liquidity_sweeps.swing_neighbor', 'feature_factory'),
    ('feature.smc.order_blocks.impulse_bars', 'feature_factory'),
    ('feature.smc.order_blocks.lookback', 'feature_factory'),
    ('feature.smc.order_blocks.opposing_candle_lookback', 'feature_factory'),
    ('feature.smc.order_blocks.significant_move_pct', 'feature_factory'),
    ('feature.smc.order_blocks.strength_fallback', 'feature_factory'),
    ('feature.smc.zones.age_penalty_floor', 'feature_factory'),
    ('feature.smc.zones.age_penalty_max_pct', 'feature_factory'),
    ('feature.smc.zones.age_penalty_window_bars', 'feature_factory'),
    ('feature.smc.zones.base_atr_mult', 'feature_factory'),
    ('feature.smc.zones.base_body_ratio', 'feature_factory'),
    ('feature.smc.zones.freshness_decay_k', 'feature_factory'),
    ('feature.smc.zones.impulse_atr_mult', 'feature_factory'),
    ('feature.smc.zones.impulse_overlap_atr_mult', 'feature_factory'),
    ('feature.smc.zones.lookback', 'feature_factory'),
    ('feature.smc.zones.max_base_bars', 'feature_factory'),
    ('feature.smc.zones.max_tracked_zones', 'feature_factory'),
    ('feature.smc.zones.strength_fvg_align_mult', 'feature_factory'),
    ('feature.smc.zones.strength_premium_align_mult', 'feature_factory'),
    ('feature.smc.zones.zone_height_cap_atr_mult', 'feature_factory'),
    ('feature.sr.cluster_atr_mult', 'feature_factory'),
    ('feature.sr.default_lookback', 'feature_factory'),
    ('feature.sr.lookback_by_tf', 'feature_factory'),
    ('feature.sr.strength_cap', 'feature_factory'),
    ('feature.sr.window', 'feature_factory'),
    ('feature.streak.window', 'feature_factory'),
    ('feature.swing.lookback_bars', 'feature_factory'),
    ('feature.swing.pivot_window', 'feature_factory'),
    ('feature.swing_momentum.confirm_n', 'feature_factory'),
    ('feature.swing_momentum.energy_divisor', 'feature_factory'),
    ('feature.swing_momentum.intensity_ramp_hi', 'feature_factory'),
    ('feature.swing_momentum.intensity_ramp_lo', 'feature_factory'),
    ('feature.swing_momentum.lookback_bars', 'feature_factory'),
    ('feature.swing_momentum.max_extremes', 'feature_factory'),
    ('feature.swing_momentum.reference_bars', 'feature_factory'),
    ('feature.swing_momentum.speed_factor_max', 'feature_factory'),
    ('feature.swing_momentum.speed_factor_min', 'feature_factory'),
    ('feature.tip_tlt.zscore_window', 'feature_factory'),
    ('feature.trend_structure.atr_strength_divisor', 'feature_factory'),
    ('feature.trend_structure.range_lookback_bars', 'feature_factory'),
    ('feature.up_vol_ratio.fast', 'feature_factory'),
    ('feature.up_vol_ratio.slow', 'feature_factory'),
    ('feature.updown_ratio.fast', 'feature_factory'),
    ('feature.updown_ratio.slow', 'feature_factory'),
    ('feature.variance_ratio.fast', 'feature_factory'),
    ('feature.variance_ratio.slow', 'feature_factory'),
    ('feature.variance_ratio.window', 'feature_factory'),
    ('feature.vix.zscore_window', 'feature_factory'),
    ('feature.vol.long_bars', 'feature_factory'),
    ('feature.vol.short_bars', 'feature_factory'),
    ('feature.vol_asymmetry.window', 'feature_factory'),
    ('feature.vol_of_vol.window', 'feature_factory'),
    ('feature.vol_percentile.window', 'feature_factory'),
    ('feature.vol_persistence.window', 'feature_factory'),
    ('feature.vol_range_ratio.window', 'feature_factory'),
    ('feature.vol_std.window', 'feature_factory'),
    ('feature.vol_trend.fast', 'feature_factory'),
    ('feature.vol_trend.slow', 'feature_factory'),
    ('feature.vol_velocity.window', 'feature_factory'),
    ('feature.volume.zscore_window', 'feature_factory'),
    ('feature.volume_velocity.window', 'feature_factory'),
    ('feature.vwap_dev.window', 'feature_factory'),
    ('feature.vwap_velocity.window', 'feature_factory'),
    ('feature.yang_zhang_vol.window', 'feature_factory'),
    ('feature.yang_zhang_vol.zscore_window', 'feature_factory'),
    ('feature.yield_curve.zscore_window', 'feature_factory');

INSERT INTO config_guarded_key (config_key, group_name, reason)
SELECT g.config_key, g.group_name, 'read by the ' || replace(g.group_name, '_', ' ') || ' code path; its value moves stored or counted results (todo 812)'
  FROM _guard_seed g
  JOIN config_schema s ON s.config_key = g.config_key
ON CONFLICT (config_key) DO NOTHING;

CREATE OR REPLACE FUNCTION fn_config_history_guarded_writer() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM public.config_guarded_key WHERE config_key = NEW.config_key) THEN
        RETURN NEW;
    END IF;
    IF coalesce(current_setting('indicagent.config_history_rewrite', true), '') <> '' THEN
        RETURN NEW;
    END IF;
    IF NEW.changed_by IS NULL OR NEW.changed_by !~ '^(migration[_:-][0-9]+|history_backfill_[0-9]+)' THEN
        RAISE EXCEPTION 'config key % moves results and may be written only by a migration (changed_by migration_NNN); got changed_by %. Emergency path: a committed NNN_revert_<key>.sql applied with psql -f',
            NEW.config_key, coalesce(NEW.changed_by, '<null>')
            USING ERRCODE = 'check_violation';
    END IF;
    IF btrim(coalesce(NEW.reason, '')) = '' THEN
        RAISE EXCEPTION 'config key % moves results: its history row needs a reason', NEW.config_key
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_config_history_guarded_writer ON config_history;
CREATE TRIGGER trg_config_history_guarded_writer
    BEFORE INSERT ON config_history
    FOR EACH ROW EXECUTE FUNCTION fn_config_history_guarded_writer();

DO $$
DECLARE
    n_present integer;
    n_guarded integer;
BEGIN
    SELECT count(*) INTO n_present FROM _guard_seed g JOIN config_schema s ON s.config_key = g.config_key;
    SELECT count(*) INTO n_guarded FROM config_guarded_key k JOIN _guard_seed g ON g.config_key = k.config_key;
    IF n_guarded <> n_present THEN
        RAISE EXCEPTION 'migration 689: % of % listed keys present in config_schema are guarded', n_guarded, n_present;
    END IF;
    IF n_present = 0 THEN
        RAISE NOTICE 'migration 689: no listed key is in config_schema, nothing guarded';
    END IF;
END $$;

COMMIT;

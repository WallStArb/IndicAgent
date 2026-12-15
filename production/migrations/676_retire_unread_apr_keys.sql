-- 676: retire 34 APR keys that no code reads (todo 780, owner approved 2026-12-13).
--
-- Checked per key: literal and prefix references, keys built from a prefix in config
-- (alpha.regime.groups params_prefix), dashboard, scripts, tools, planned work and the worktrees
-- of runs in flight. Nothing hashes the whole alpha.% dict, so no job key moves. The 17
-- alpha.*_regime.* keys on the same frozen list are read by prefix and stay.
--
-- HOLD: apply only after select_books, the trim-last check and the 746 capture and replays have
-- run (they read APR; lead ruling 2026-12-13). State and schema rows go; config_history keeps the audit trail
-- (as 675). Idempotent.
-- Rollback (re-seeding cannot work: config_history is append only and a key's version only rises).
-- Strip the leading '-- ' and run between BEGIN and COMMIT. Values and schema columns return exactly; each
-- config_state row comes back at version max(history) + 1 with updated_at now() (the history trigger requires it):
--
-- INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, allowed_values, is_secret, version, description, created_at) VALUES
-- ('alpha.concept_registry.ensemble_strategy_min_new_observations', 'float', '2000', '100', '100000', NULL, 'false', '1', '[conventional] Evidence-mass re-evaluation floor (F3, invariant 2): a concept may not be re-evaluated until >= this many NEW independent observations (sum of n_independent across compared strata, delta vs the last recorded eval) have accrued. Mirrors alpha.decay.recovery_min_observations (2000), the identical standard Phase 143 applies to feature-recovery evidence. Corpus-advance (corpus_build_ref changed) remains a necessary but insufficient precondition. ML learning target: no.', '2026-07-14 15:50:14.798183+00'),
-- ('alpha.concept_registry.ensemble_strategy_min_observations', 'float', '1000', '100', '100000', NULL, 'false', '1', '[initial_estimate] Initial-promotion effective-N observation floor (invariant 7): no promotion fires until the evaluation carries >= this many independent observations, regardless of statistical significance. Value from the canonical doc''s Domains table floor for ensemble_strategy (1,000, per-TF fold minimum), stated against effective N (n_independent), never raw overlapping bars. ML learning target: no.', '2026-07-14 15:50:14.798183+00'),
-- ('alpha.concept_registry.ensemble_strategy_min_promotion_consecutive', 'int', '2', '1', '10', NULL, 'false', '1', '[initial_estimate] Consecutive winning A/B evaluation rounds required before a candidate ensemble_strategy concept promotes to active. Set below the canonical doc''s generic default of 3 because this domain''s per-round bar is already far stronger than a scalar p<0.05 gate: non-overlapping CIs (challenger ic_ci_lower > champion ic_ci_upper) AND walk_forward_stable AND BH-FDR survival across strata. ML learning target: no; operator may tune.', '2026-07-14 15:50:14.798183+00'),
-- ('alpha.construction.attribution_max_static_r2', 'float', '0.50', NULL, NULL, NULL, 'false', '1', '[initial_estimate] Phase 167: Validation Gate 2''s ceiling for "a fixed leg-membership benchmark explains most of the spread''s return" -- above this R^2, the construction is judged a disguised static factor tilt rather than a genuine time-varying forecast. No prior empirical basis exists in this codebase for this specific ceiling; treat as a starting point pending live measurement, not a settled statistical result.', '2026-07-27 04:17:32.526507+00'),
-- ('alpha.construction.cost_hurdle_bps_round_trip', 'json', '[1, 3, 5, 10]', NULL, NULL, NULL, 'false', '1', '[conventional] Phase 167: todo 030''s blended round-trip cost-floor sweep (bps), applied to this construction''s ACTUAL measured one-way turnover per bar (D-05) -- distinct from the flat, single-value alpha.quant.cost_hurdle.<tf> key (do not confuse the two; Pitfall 5). Seeded as a JSON array literal -- json.loads(config_value) must parse to the exact Python list [1, 3, 5, 10] of ints, never consumed via the generic cfg() str-cast helper.', '2026-07-27 04:17:32.526507+00'),
-- ('alpha.construction.decile_fraction', 'float', '0.10', NULL, NULL, NULL, 'false', '1', '[initial_estimate] Phase 167: top/bottom fraction of the ranked equity universe forming each leg of the cross-sectional decile-spread construction -- matches T3''s validated _DECILE_FRACTION exactly. NOT an ML learning target.', '2026-07-27 04:17:32.526507+00'),
-- ('alpha.construction.null_p_threshold', 'float', '0.05', NULL, NULL, NULL, 'false', '1', '[conventional] Phase 167: Validation Gate 1''s shuffled-ranking-null significance level -- a scale''s null_p must be strictly below this value, at BOTH lookahead scales, for the binding gate1_passes verdict to be true (alongside the bootstrap CI clearing at the most conservative cost tier). Standard 5% two-sided significance convention; not an ML learning target.', '2026-07-27 12:24:53.362725+00'),
-- ('alpha.construction.null_shuffles', 'int', '40', NULL, NULL, NULL, 'false', '1', '[conventional] Phase 167: shuffled-ranking-null draw count for the construction''s gate evaluation, re-run on every --evaluate-gate invocation (unlike _DEFAULT_BOOTSTRAP_RANDOM_STATE, which stays a plain reused Python constant per RESEARCH.md) -- runtime cost is linear in this value, an operator will genuinely want to tune it. Matches T3''s validated _N_NULL_SHUFFLES. NOT an ML learning target.', '2026-07-27 04:17:32.526507+00'),
-- ('alpha.ic.bootstrap_early_stop.check_interval', 'int', '200', '10', '2000', NULL, 'false', '1', '[initial_estimate] Recompute and check the running ci_lower/ci_upper estimate every this-many additional resamples once early-stop is enabled. Smaller = checks more often (more overhead, stops closer to the true convergence point); larger = fewer checks (less overhead, may overshoot by up to this many wasted resamples). Not benchmarked -- see this migration''s header. Not an ML learning target.', '2026-08-05 23:57:51.638337+00'),
-- ('alpha.ic.bootstrap_early_stop.enabled', 'bool', 'false', NULL, NULL, NULL, 'false', '1', '[initial_estimate] Gate for adaptive early-stop on _blocked_bootstrap_ci''s resample loop (services/ic_engine.py, todo 227). false (seeded default) is byte-identical to the pre-todo-227 fixed-bootstrap_resamples behavior. Flipping true is a genuine behavior change (approximate ci_lower/ci_upper, fewer resamples on cells that converge early) -- a separate, later, explicit deployment decision requiring its own corpus re-run, not forced by this migration. Bit-identical reproducibility confirmed NOT load-bearing for this CI (every downstream consumer reads it as a threshold/sign gate, never an exact run-to-run value) -- see this migration''s header. Not an ML learning target.', '2026-08-05 23:57:51.638337+00'),
-- ('alpha.ic.bootstrap_early_stop.min_resamples', 'int', '200', '10', '2000', NULL, 'false', '1', '[initial_estimate] Never stop early before at least this many resamples have been computed, regardless of how quickly the estimate appears to stabilize -- guards against a lucky-noise false stop on very few draws. Not an ML learning target.', '2026-08-05 23:57:51.638337+00'),
-- ('alpha.ic.bootstrap_early_stop.stable_checks', 'int', '2', '1', '10', NULL, 'false', '1', '[initial_estimate] Require this many CONSECUTIVE checkpoints within tol before actually stopping -- guards against stopping on a single-checkpoint fluke. Not an ML learning target.', '2026-08-05 23:57:51.638337+00'),
-- ('alpha.ic.bootstrap_early_stop.tol', 'float', '0.002', '0', '1', NULL, 'false', '1', '[initial_estimate] Max absolute change in ci_lower/ci_upper (elementwise across a feature block) between consecutive checkpoints to count as "stable." An order of magnitude tighter than this corpus''s typical ~0.02-0.05 IC magnitude, chosen conservatively pending real convergence data (todo 227). Not an ML learning target.', '2026-08-05 23:57:51.638337+00'),
-- ('alpha.ic.bootstrap_numba_kernel', 'bool', 'false', NULL, NULL, NULL, 'false', '1', '[rca_analysis] Todo 385 lever 2: run the ic_engine circular block bootstrap through the counting-rank numba kernel instead of the scipy resample loop (~20x on SPY 1h at equal threads). COMPUTATIONAL: part of the cell fingerprint, so changing it invalidates every cell (the kernel accumulates in float64, the scipy path in float32). Not an ML learning target.', '2026-09-23 22:40:48.570498+00'),
-- ('alpha.ic.earnings_season_conditioned', 'bool', 'true', NULL, NULL, NULL, 'false', '1', '[user_preference] Run-level switch gating an additional IC stratification pass conditioned on earnings_season_flag. Cost scales with cross-sectional cell count -- disable to skip the extra pass entirely. Todo 353, Phase 176. Not an ML learning target.', '2026-09-23 11:06:07.402256+00'),
-- ('alpha.ic.max_cell_rows', 'int', '1200000', '100000', '150000000', NULL, 'false', '1', '[rca_analysis] Crash-loud row-count ceiling for a single IC compute cell (symbol|POOLED, tf, regime). A cell above this raises CellTooLargeError rather than silently routing to an alternate algorithm -- see the 2026-07-18 OOM incident (5m/low_bull cross-sectional cell, ~599K observations, ~20.5GB anon-rss). Sized ~2x that largest known cell. Not an ML learning target.', '2026-07-23 02:44:11.017651+00'),
-- ('alpha.ic.min_obs_daily_features', 'int', '1000', '1', NULL, NULL, 'false', '1', '[initial_estimate] Minimum independent observations for IC Sharpe gate applied exclusively to features sourced from context_features (daily cadence). Daily features have ~252 obs/year; this gate is ~4 years of history. Do NOT apply the intraday 20K gate to daily-cadence features — calibrated for different observation frequency. Not an ML learning target (depends on available history length, not model quality).', '2026-06-26 17:18:06.775803+00'),
-- ('alpha.ic.min_obs_per_regime', 'int', '3000', NULL, NULL, NULL, 'false', '1', 'Minimum independent observations per (symbol, tf, regime) cell required for IC score to count toward BH-FDR gate and ensemble weighting. [initial_estimate] IC Sharpe on <3K obs too noisy to survive BH-FDR. ML target: No.', '2026-06-29 08:37:03.429741+00'),
-- ('alpha.ic.min_observations', 'int', '500', '100', '10000', NULL, 'false', '1', '[rca_analysis] Minimum independent observations required for IC estimation. At N=100 the CI on IC=0.04 is approximately ±0.10, wider than the signal itself. At N=500 it narrows to ±0.04. Not an ML learning target.', '2026-06-22 18:46:44.052664+00'),
-- ('alpha.ic.partial_fdr_alpha', 'float', '0.05', '0.001', '0.2', NULL, 'false', '1', '[initial_estimate] Benjamini-Hochberg FDR correction alpha for the interaction-primitive partial-IC family (todo 037). Same conventional 5% as alpha.ic.fdr_alpha (migration 161) but a dedicated key: this family is ~8 features x a handful of (tf, lookahead) cells, a different multiplicity budget than the 516K-hypothesis corpus-wide atomic-feature FDR pass. Not an ML learning target.', '2026-07-09 20:40:57.210779+00'),
-- ('alpha.ic.refresh_min_new_fraction', 'float', '0', '0', '1', NULL, 'false', '1', '[rca_analysis, disabled] Minimum fraction-of-new-bars below which a cell''s prior IC MAY be carried forward across a --training-window-end bump, instead of recomputed. Seeded 0 (disabled) -- at 0 every cell always recomputes on a window-end bump; zero behavior change until Plan 04''s drift study (ops_ic_fingerprint_equivalence.py --drift-study) justifies a nonzero value. Not an ML learning target. See services/ic_engine.py ICEngineConfig docstring.', '2026-07-23 02:44:18.717034+00'),
-- ('alpha.ic.sharpe_min_windows', 'int', '10', '3', '50', NULL, 'false', '1', '[conventional] Minimum number of rolling IC windows required to compute IC Sharpe. Below this threshold ic_sharpe is NULL. 10 windows is the conventional minimum for a time-series t-test to have power. Not an ML learning target.', '2026-06-22 18:46:44.052664+00'),
-- ('alpha.ic.walk_forward_folds', 'int', '3', '2', '10', NULL, 'false', '1', '[conventional] Number of chronological walk-forward validation folds. 3 folds is the conventional minimum for out-of-sample stability assessment given data depth constraints. Not an ML learning target.', '2026-06-22 18:46:44.052664+00'),
-- ('alpha.regime.breadth_bear', 'float', NULL, NULL, NULL, NULL, 'false', '1', '[initial_estimate] Fraction of equity ETFs above 200MA below which breadth is bearish. Computed from cross-sectional 200MA signal across all 58 equity ETFs. Candidate ML learning target.', '2026-06-26 14:14:27.938805+00'),
-- ('alpha.regime.breadth_bull', 'float', NULL, NULL, NULL, NULL, 'false', '1', '[initial_estimate] Fraction of equity ETFs above 200MA above which breadth is bullish. Computed from cross-sectional 200MA signal across all 58 equity ETFs. Candidate ML learning target.', '2026-06-26 14:14:27.938805+00'),
-- ('alpha.regime.ma_window', 'int', '200', NULL, NULL, NULL, 'false', '1', 'Rolling window (daily bars) for 200MA breadth signal. [conventional] Scaled via _tf_window(). ML target: No.', '2026-06-29 08:37:03.429741+00'),
-- ('alpha.regime.vix_high_pct', 'float', NULL, NULL, NULL, NULL, 'false', '1', '[initial_estimate] VIX percentile threshold above which market is high-vol regime. Computed from SPY realized-vol z-score rolling percentile rank. Candidate ML learning target.', '2026-06-26 14:14:27.938805+00'),
-- ('alpha.regime.vix_low_pct', 'float', NULL, NULL, NULL, NULL, 'false', '1', '[initial_estimate] VIX percentile threshold below which market is low-vol regime. Computed from SPY realized-vol z-score rolling percentile rank. Candidate ML learning target.', '2026-06-26 14:14:27.938805+00'),
-- ('alpha.vector.v1_quant.members', 'str', 'momentum_z_5,momentum_z_20,hma_slope_z,range_position,bar_close_pos,atr_z,vol_ratio,ctf_momentum', NULL, NULL, NULL, 'false', '1', '[initial_estimate] V1 Quant vector constituent primitives. Mutable via APR. IC discovery may prune members.', '2026-06-21 00:53:32.560163+00'),
-- ('feature.zone_engine.min_stop_distance_atr.equity', 'float', '0.5', '0.05', '5', NULL, 'false', '1', '[initial_estimate] Absolute floor on stop distance from entry as ATR multiple. Independent of MIN_STOP_ATR_MULTIPLIER — ML may tune that parameter but cannot breach this floor without an operator override. Equity asset class override.', '2026-06-15 08:54:45.143571+00'),
-- ('feature.zone_engine.min_stop_distance_atr.futures', 'float', '0.4', '0.05', '5', NULL, 'false', '1', '[initial_estimate] Absolute floor on stop distance from entry as ATR multiple. Independent of MIN_STOP_ATR_MULTIPLIER — ML may tune that parameter but cannot breach this floor without an operator override. Futures asset class override.', '2026-06-15 08:54:45.143571+00'),
-- ('feature.zone_engine.min_stop_distance_atr.fx', 'float', '0.3', '0.05', '5', NULL, 'false', '1', '[initial_estimate] Absolute floor on stop distance from entry as ATR multiple. Independent of MIN_STOP_ATR_MULTIPLIER — ML may tune that parameter but cannot breach this floor without an operator override. FX asset class override; lower due to structurally tighter forex spreads.', '2026-06-15 08:54:45.143571+00'),
-- ('infra.dividend_event.lookback_years', 'int', '1', '1', '30', NULL, 'false', '1', '[initial_estimate] Years of IBKR daily history a dividend_event_writer run requests per symbol (Yahoo always returns full history). A full IBKR history is a one-off --years run; the coverage check refuses to extend a symbol whose new window does not reach its stored coverage. Not an ML learning target.', '2026-09-26 13:15:14.963842+00'),
-- ('infra.ic.max_unrouted_symbols', 'int', NULL, NULL, NULL, NULL, 'false', '1', 'Hard ceiling on active instruments unmatched by any enabled regime group tag_filter; ic_engine raises at startup when exceeded (default 0 = any unrouted instrument fails the run). Added todo 280 step 3 after the unrouted-symbols warning fired on 120 symbols unnoticed for a month. [user_preference]', '2026-09-03 23:52:02.394277+00');
-- WITH v (config_key, config_value) AS (VALUES
-- ('alpha.concept_registry.ensemble_strategy_min_new_observations', '2000'),
-- ('alpha.concept_registry.ensemble_strategy_min_observations', '1000'),
-- ('alpha.concept_registry.ensemble_strategy_min_promotion_consecutive', '2'),
-- ('alpha.construction.attribution_max_static_r2', '0.50'),
-- ('alpha.construction.cost_hurdle_bps_round_trip', '[1, 3, 5, 10]'),
-- ('alpha.construction.decile_fraction', '0.10'),
-- ('alpha.construction.null_p_threshold', '0.05'),
-- ('alpha.construction.null_shuffles', '40'),
-- ('alpha.ic.bootstrap_early_stop.check_interval', '200'),
-- ('alpha.ic.bootstrap_early_stop.enabled', 'true'),
-- ('alpha.ic.bootstrap_early_stop.min_resamples', '200'),
-- ('alpha.ic.bootstrap_early_stop.stable_checks', '2'),
-- ('alpha.ic.bootstrap_early_stop.tol', '0.002'),
-- ('alpha.ic.bootstrap_numba_kernel', 'true'),
-- ('alpha.ic.earnings_season_conditioned', 'false'),
-- ('alpha.ic.max_cell_rows', '15000000'),
-- ('alpha.ic.min_obs_daily_features', '1000'),
-- ('alpha.ic.min_obs_per_regime', '3000'),
-- ('alpha.ic.min_observations', '500'),
-- ('alpha.ic.partial_fdr_alpha', '0.05'),
-- ('alpha.ic.refresh_min_new_fraction', '0'),
-- ('alpha.ic.sharpe_min_windows', '30'),
-- ('alpha.ic.walk_forward_folds', '3'),
-- ('alpha.regime.breadth_bear', '0.40'),
-- ('alpha.regime.breadth_bull', '0.60'),
-- ('alpha.regime.ma_window', '200'),
-- ('alpha.regime.vix_high_pct', '0.67'),
-- ('alpha.regime.vix_low_pct', '0.33'),
-- ('alpha.vector.v1_quant.members', 'momentum_z_5,momentum_z_20,hma_slope_z,range_position,bar_close_pos,atr_z,vol_ratio,ctf_momentum'),
-- ('feature.zone_engine.min_stop_distance_atr.equity', '0.5'),
-- ('feature.zone_engine.min_stop_distance_atr.futures', '0.4'),
-- ('feature.zone_engine.min_stop_distance_atr.fx', '0.3'),
-- ('infra.dividend_event.lookback_years', '1'),
-- ('infra.ic.max_unrouted_symbols', '1')),
-- s AS (
--     INSERT INTO config_state (config_key, config_value, version)
--     SELECT v.config_key, v.config_value,
--            COALESCE((SELECT max(h.version) FROM config_history h WHERE h.config_key = v.config_key), 0) + 1
--       FROM v
--     RETURNING config_key, config_value, version
-- )
-- INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
-- SELECT now(), config_key, version, config_value, 'rollback_676', 'restore keys retired by migration 676'
--   FROM s;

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

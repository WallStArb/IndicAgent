# Admitting the 44 path-dependent columns (archive stub)

Date: 2026-12-06. Outcome: landed in the 723 window; the golden regen a8f387425 carries the 26 anchored columns and the group 2 movers. Rule (owner): code all valid features, drop only what is not a good idea. Groups ran as wip branches `wip/44-anchored`, `wip/44-group2`, `wip/44-group3`.
Full text: `git log --follow -- docs/plans/2026-12-06-admit-path-dependent-columns.md`; last commit holding it is f2d2cc907.

## Group 1: the 26 anchored columns (session_vp 14, session_levels 11, above_wk_vwap 1)

- Finding: they depend on the series start only through their session or week anchor and the finite memory of the kernels they read (the ATR normalizer, the rolling POC). `Kernel.memory(config)` carries no tf, so the reach in bars could not be declared.
- Mechanism: `Kernel.anchored_start_independent` on the three kernels; `KernelRegistry.anchored_reach(output, config, tf)` = max(own, upstream), own = (anchor_periods + 1) anchor periods of bars plus one bar (the first bar of the next period still reads the previous accumulator), upstream = largest `effective_memory_bars` read. `path_dependent` stays true; the rebuild masks a certified column inside its reach.
- Measured on real SPY slices (replay from series start versus session 20), converged offset against declared reach: 1h 457 against 560, 15m 468 against 560, 5m 479 against 560; `above_wk_vwap` exactly at its declared 391 (5m), 131 (15m), 36 (1h). ATR-normalized columns converge at about 460 to 480 bars at every timeframe (the Wilder seed span); ATR-free columns after one session.
- n_looks after group 1: 1d 1,720, 1h 924, 15m 1,380, 5m 1,386 (the 14 session_vp columns are not applicable at 1d).
- Keys: kernel-file edits move the rebuild key only; `contract/registry.py` is in both closures, so ic_measure job keys move too.
- Landing rule: the rebuild runs before any sweep, because the sweep reads stored `feature_vectors` with no mask of its own. Owed to the chain precheck (todo 732 item 3): refuse a sweep whose stored batches were not written under the current rebuild key.

## Shape agreed with the builder pass-through lane

Both lanes edit `feature_memory_bars` and `column_memory_bars`: builder pass-through adds `Kernel.builder_reach`, this lane adds `anchored_reach`; a column is in at most one class, so each lane is one `if` branch before the shared `effective_memory_bars` line.

## Group 2: fixed windows

`ret_autocorr_1`, `ret_autocorr_5`, `abs_ret_autocorr_1` (`feature.ret_autocorr.window`, 63), `variance_ratio_fast` and `variance_ratio_slow` (`feature.variance_ratio.window`, 252; a window not above the slow period raises), `streak_z` (streak capped at its window), `vwap_dev_sigma` and velocity (`feature.vwap_dev.window`, 20); migration 658 seeds the three keys. The variance-ratio product has its own kernel, so `momentum_vol_regime_product` and `quarter_momentum_product` are no longer masked by the 252-bar window. 11 columns at every timeframe. Disclosed change: `streak_z` is NaN where a streak saturates the cap over the whole z window (rare at window 20). Real SPY slices bit-exact at declared memory.

## Group 3: five bar statistics as daily-source columns

`hurst`, `shannon`, `garch_ratio`, `hma_slope_z`, `adx` follow the return-distribution family pattern: `kernels/bar_statistics.py` (`build_bar_statistics_series`, `ext_*` externals, pass-through kernel with `builder_reach` 252 rows, 275 for `hma_slope_z`). The refresh kernel is deleted; `momentum_trend_product` and `reversion_hurst_product` inherit the reach. Seven more columns at 1d; an intraday source stays refused (reach in daily bars, todo 674). Stored intraday values change from "recomputed every 30 rows" to "the daily value as of the prior close". No new APR key, no migration.

- Proof: the builder on the last reach + 1 rows equals the full-history value, 39 checked rows per column on SPY and IWM daily bars since 2003 (5,843 rows each), 0 mismatches.
- Cost: 443 microseconds per daily row (hurst 35, shannon 68, garch 80, hma 67, adx 164 plus the slope loop), 2.02 s per name against 0.18 s for the distribution builder. The 1d pass is about 28,000 CPU-seconds; the three intraday passes repeat it for 3,487 names, about 3.9 CPU-hours (about 29 minutes on 8 workers). A cross-timeframe cache is not small (a unit is one symbol and timeframe task; a persistent memo needs an invalidation key over bars, config and builder source). Not done; the 29 minutes is the recorded price.
- Screen clock (settled 2026-12-06): the column screen's recorded runs judged `1d` only, so the exposure is latent. No heuristic daily clock for intraday rows (a silent wrong answer in a gate); the first intraday screen run stops loudly on G2 and G6 for every daily-record column and needs a per-name clock then, from the stored first intraday row of each daily date.
- Dead code deleted: `FeatureCache.refresh_regime`, five cache fields, `_hma_slope_history`, five whitelist lines, `test_refresh_regime_updates_cache`; migration 659 retires `feature.regime.cache_refresh_bars` and `feature.cache.min_bars_warmup`.
- `hma_slope_z` leaves `EXPECTED_NOT_JUDGED` (first stored row 7,308, now 275; first value is row 274, code says 275).
- n_looks with groups 1 to 3 and group A: 1d 1,936, 1h 1,032, 15m 1,542, 5m 1,548.

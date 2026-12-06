# Admitting the 44 path-dependent columns (plan, 2026-12-06)

Status: group 1 built on `wip/44-anchored`; nothing on main. Owner rule: code all valid features, drop only what is not a good idea. Lead rulings (indicagent-1f, 2026-12-06): anchored 26 first, proven bit-exact on real stored slices; drops need measured reasons; one branch family and one 723 re-pin batch.

## Group 1: the 26 anchored columns (session_vp 14, session_levels 11, above_wk_vwap 1)

Finding: they depend on the series start only through their session or week anchor and the finite memory of the kernels they read (the ATR normalizer, the rolling POC). `Kernel.memory(config)` carries no tf, so the reach in bars could not be declared and the whole kernel stayed `path_dependent`.

Mechanism (additive; `path_dependent` stays true so the writer still computes from the series start, but the rebuild now masks a certified anchored column inside its `anchored_reach`, as it masks every finite-memory column):

- `Kernel.anchored_start_independent`: set on the three kernels. `KernelRegistry.is_anchored_member(output)` is true when every path-dependent kernel the output reaches carries it.
- `KernelRegistry.anchored_reach(output, config, tf)` = max(own, upstream): own = (anchor_periods + 1) anchor periods of bars on `tf` plus one bar (the first bar of the next period still reads the previous accumulator, measured on `above_wk_vwap`), upstream = the largest `effective_memory_bars` of the finite-memory kernels read.
- `feature_memory_bars` returns it for an anchored member; `refuse_path_dependent` and `column_memory_bars` admit one. Everything else stays refused, loudly.

Proof: `tests/unit/intelligence/test_anchored_start_independence.py` replays synthetic regular-session bars from a later start at 5m, 15m, 1h and 1d and requires bit-equality (NaN equal) at every column once its declared reach has passed. Real slices, SPY, replay from the series start versus from session 20, bit-exact (`/tmp` script, not committed): converged offsets in bars against declared reach: 1h (270 sessions) 457 against 560, 15m 468 against 560, 5m 479 against 560, `above_wk_vwap` exactly at its declared 391 (5m), 131 (15m), 36 (1h) with zero columns converging after their reach. The ATR-normalized columns converge at about 460 to 480 bars at every timeframe, the Wilder seed span, not a session count; the ATR-free columns converge after one session.

Effect on the record: the sweep admits the 26 columns where applicable. `tools/sweep_nlooks.py` now derives n_looks 1d 1,720 (was 1,624), 1h 924 (820), 15m 1,380 (1,224), 5m 1,386 (1,230); at 1d the 14 session_vp columns are not applicable on a daily bar. The ledger declaration for each record must use these.

Keys: edits to `kernels/vp_sr.py` and `kernels/calendar.py` move the rebuild key only; `contract/registry.py` is in both closures, so the ic_measure job keys move too (measured by probe on origin/main: a kernel-file edit moves the rebuild key alone, `_primitives.py` or `feature_factory_config.py` moves all four). No new APR key or config field.

Landing order (second review, LAND only inside the 723 batch): the rebuild must run before any sweep. The sweep reads stored `feature_vectors` with no mask of its own, and nothing checks that the stored batches carry the current rebuild code key, so a sweep on pre-mask rows would count each name's first 560 rows of the 26 columns. Owed to the chain precheck (todo 732 item 3): refuse a sweep whose stored batches were not written under the current rebuild key.

## Shape agreed with the builder pass-through lane (wip/12col-builder-passthrough, f4)

Both lanes edit the same two functions, `feature_memory_bars` and `column_memory_bars` (and the two refusal helpers). One shape, no overlap:

- f4 adds `Kernel.builder_reach` (config only, rows of the builder series) and the builder refusal skip for columns that carry it.
- This lane adds `Kernel.anchored_start_independent` and `anchored_reach(output, config, tf)` (tf dependent) and the path-dependent refusal skip.
- `feature_memory_bars` gains one branch per lane, each before the shared `effective_memory_bars` line (builder first or anchored first, either order); neither branch reads the other's field, and a column is in at most one class (a builder pass-through is not path dependent; the anchored kernels read no builder). The rebase of either onto the other is two adjacent `if` blocks.
- Each lane lists its own config fields before touching `feature_factory_config.py`; group 1 has none.

## Group 2 (built, wip/44-group2)

Fixed windows for `ret_autocorr_1`, `ret_autocorr_5`, `abs_ret_autocorr_1` (feature.ret_autocorr.window, 63), `variance_ratio_fast` and `variance_ratio_slow` (feature.variance_ratio.window, 252; a window not above the slow period raises), `streak_z` (streak capped at its window, no new key), `vwap_dev_sigma` and its velocity (feature.vwap_dev.window, 20); migration 658 seeds the three keys. The variance-ratio product has its own kernel, so `momentum_vol_regime_product` and `quarter_momentum_product` are no longer masked by the 252-bar window. 11 columns come in at every timeframe. `adx` moves to group 3 (the lead's ruling: all five bar statistics through the daily-source route). Disclosed change: a streak that saturates the cap over the whole z-score window has no spread, so `streak_z` is NaN there where the unbounded version gave a finite z (rare at window 20). Real SPY slices, replayed from a later start: every column bit-exact at its declared memory, most at the exact bound.

## Group 3 (built, wip/44-group3, stacked on group 2 merged with group A 892e25c72)

The five refreshed bar statistics (`hurst`, `shannon`, `garch_ratio`, `hma_slope_z`, `adx`) become daily-source columns, the return-distribution family's pattern: `kernels/bar_statistics.py` holds `BarStatisticsRecord`, `build_bar_statistics_series(symbol_1d_bars, config)` (one fixed-window computation per daily date over the last `hurst_window + 1` bars, `hma_slope_z` over `momentum_zscore_window` Hull-MA slopes), the `ext_*` externals (`DAILY_ASOF_CLOSE`) and the pass-through kernel `bar_statistics_pass_through` with `builder_reach` (252 rows, 275 for `hma_slope_z`) and a `definition` equal to the reach (the windows are code, so the screen's clock starts where the window fills). `DailySeriesRecord.bar_statistics` and `build_daily_records` carry it into every timeframe by date. The refresh kernel (`bar_statistics_refresh`) is deleted. The scalar functions are the cache's own, unchanged. `momentum_trend_product` and `reversion_hurst_product` inherit the reach. No new APR key: the windows are the existing `hurst_window`, `garch_window`, `hma_period`, `adx_period` and `momentum_zscore_window`; no migration.

Effect: seven more columns come in at 1d (the five and the two products); an intraday source stays refused (the reach is in daily bars, todo 674). The stored intraday values change from "recomputed every 30 rows of the timeframe" to "the daily value as of the prior close". `hma_slope_z` leaves `EXPECTED_NOT_JUDGED` (its first stored row was 7,308, now 275).

Proof: `tests/unit/intelligence/test_bar_statistics.py`: the builder equals the scalar functions on the window; each value reads exactly its declared reach (bit-equal on the last reach + 1 rows, NaN on one fewer). Real SPY and IWM daily bars since 2003 (5,843 rows each): the builder on the last reach + 1 rows equals the full-history value at 39 checked rows per column, 0 mismatches, all five columns. Cost: 446 microseconds per daily row (hurst 35, shannon 68, garch 80, hma 67, adx 164 plus the slope loop), 2.6 s per 5,843-row symbol; `build_daily_records` runs per symbol unit, so a rebuild pays it once per unit (24.4M daily rows is about 3 h single-threaded, about 21 min on 8 workers, times the number of timeframes unless the record is cached per symbol).

n_looks with groups 1 to 3 and group A: 1d 1,936, 1h 1,032, 15m 1,542, 5m 1,548.

Review follow-ups (not blocking): (1) `definition` is in daily rows but the screen reads it as rows of the timeframe screened, so on an intraday timeframe a name shows about 252 trading days of structural NaN to G2 and G6; `distribution_pass_through` has the same exposure; confirm against the last intraday screen run or give daily-record columns a per-name daily clock. (2) A symbol with N timeframes repeats the 2.6 s builder N times per rebuild (about 2 CPU-hours across 1,500 names by estimate): cache the record per symbol or vectorise the per-date Hull-MA. (3) Dead after this move: `FeatureCache.refresh_regime`, the five cache fields and `_hma_slope_history`, the APR keys `feature.regime.cache_refresh_bars` and `feature.cache.min_bars_warmup`, four `tools/vulture_whitelist.py` lines and `test_refresh_regime_updates_cache`; delete in the integration commit. (4) `hma_slope_z` first value is row 274; code says 275, one conservative row.

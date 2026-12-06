# Builder pass-through columns: bringing the 12 refused columns in (design, 2026-12-06)

Status: DESIGN, nothing implemented. Branch `wip/12col-builder-passthrough` (worktree `../indicagent-wt-f4-12col`), off origin/main d59c1aed8. Lead rulings (indicagent-1f, 2026-12-06): all 12 come in, none dropped; `ctf_momentum` takes the H=252 restart definition; `flight_quality` becomes a new trailing-window column under a new name with APR key `feature.flight_quality.window` and the anchored column stays refused and is deprecated through the UCR path; order is the nine no-value-change columns, then `ctf_momentum`, then the `flight_quality` variant; nothing lands on main until the chain is DONE and the 723 window opens.

## Why the 12 are refused

`registry.builder_path_dependent_source` finds a pass-through marked in `builder_path_dependent` (`macro_pass_through`, `ctf_passthrough`), or a column reading one. The builders: `cross_asset_daily` (`macro.py`) and `ctf_source` (`cross_tf.py`), both `path_dependent=True`.

## Measured (indicagent-f4, synthetic closes, builder run on the last N closes versus the full series, bit-equal from N)

`vix_z` 272, `yield_slope_z` 253, `tip_tlt_ret_z` 253, `hyg_lqd_ret_z` 253, `sb_corr_fast` 31, `sb_corr_slow` 61, `sb_corr_z` 282; `flight_quality` never converges (anchored to the first close). `vix_reversion_product` and `yield_slope_momentum_product` inherit from `vix_z` and `yield_slope_z` through `macro_products`. `ctf_vwap_align` is a rolling `ctf_vwap_window` (20) HTF-bar sign, refused only through the shared `ctf_source`; `ctf_momentum` is an unbounded Wilder RSI (period 14).

## Mechanism (do not use `definition`)

`feature_memory_bars(column) = max(effective_memory, definition_warmup)`. The pass-through `definition` is 0 by design ("the screen starts their clock where the input series begin", `stored_first_row`, corpus gates G2 and G6, `ops_feature_column_screen`): raising it would move those gates. So add a separate Kernel field, `builder_reach: Callable[[FeatureFactoryConfig], Mapping[str, int]] | None`, the reach in the builder's rows of a pass-through output (closes minus 1 for the nine), read only by `feature_memory_bars`/`column_memory_bars`, composed through registry-internal inputs the way `effective_memory_bars` composes memory (a product's reach is its own memory plus the max reach of its inputs, so it includes `momentum_z_fast` and `momentum_reversal_z`). Validation in `KernelRegistry.from_kernels` beside the `builder_path_dependent` check: keys within the kernel's outputs, ints at least 0, an output is in `builder_reach` or `builder_path_dependent`, never both.

Declared reaches (rows, config-driven): `vix_z` `cross_asset_rv_window + vix_zscore_window - 1`; `yield_slope_z` `yield_curve_zscore_window`; `tip_tlt_ret_z` `tip_tlt_zscore_window`; `hyg_lqd_ret_z` `hyg_lqd_zscore_window`; `sb_corr_fast` `sb_corr_window_fast`; `sb_corr_slow` `sb_corr_window_slow`; `sb_corr_z` `sb_corr_window_fast + sb_corr_zscore_window - 1`; `ctf_vwap_align` `ctf_vwap_window`. Source tf other than 1d keeps the existing todo 674 refusal (reach in daily bars).

## Proofs required (lead ruling 4)

1. A stored-slice test: the nine columns' stored 1d values bit-identical before and after on a real slice (read-only DB read of `feature_vectors`, compare against a rebuild from the edited code on the same slice; the slice and symbols named in the commit).
2. The truncation-invariance test per column at the declared reach (the measurement above as a unit test on synthetic closes).
3. A gap-free-history test for `tip_tlt_ret_z` and `hyg_lqd_ret_z`: the coverage guard appends covered dates only, so the reach holds for gap-free history; the test shows a gap breaks bit-equality at the declared reach and states the assumption.
4. `tests/unit/intelligence/test_feature_memory_reach.py` (the reviewed marker list) and `test_pass_through_memory.py` updated to the new lists; determinism proof as the gate rules; opus review; one detached worktree, tip sha reported after each column group.

## Then

`ctf_momentum`: restart the Wilder seed at t minus H (H=252, an APR key), truncation error (13/14)^252, about 8e-9; every stored value moves in the last bits; split `ctf_source` so the RSI builder stays path dependent for the old definition or is replaced. `flight_quality`: new column `flight_quality_window` (name to be confirmed against `docs/foundation/naming-system.md`), trailing TLT minus SPY return over `feature.flight_quality.window` (default 252), migration for the column and the APR key, UCR candidate row; the anchored column stays refused and is deprecated by `ConceptRegistryService`.

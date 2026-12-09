# Builder pass-through columns: the 12 refused columns (archive stub)

Date: 2026-12-06. Outcome: all 12 columns landed in the 723 window (review fixes 06382e0a1; golden regen a8f387425). Branches were `wip/12col-builder-passthrough` and `wip/12col-bc`. Lead rulings: none dropped; `ctf_momentum` takes the H=252 restart definition; `flight_quality` becomes a new trailing-window column (`feature.flight_quality.window`, default 252) and the anchored column stays refused and is deprecated through the UCR path.
Full text: `git log --follow -- docs/plans/2026-12-06-builder-passthrough-columns-design.md`; last commit holding it is 06382e0a1.

## Why they were refused

`registry.builder_path_dependent_source` refuses a pass-through marked in `builder_path_dependent` (`macro_pass_through`, `ctf_passthrough`) and any column reading one. The builders are `cross_asset_daily` (`macro.py`) and `ctf_source` (`cross_tf.py`), both `path_dependent=True`.

## Measured reach (synthetic closes, builder on the last N closes versus the full series, bit-equal from N)

`vix_z` 272, `yield_slope_z` 253, `tip_tlt_ret_z` 253, `hyg_lqd_ret_z` 253, `sb_corr_fast` 31, `sb_corr_slow` 61, `sb_corr_z` 282. `vix_reversion_product` and `yield_slope_momentum_product` inherit from `vix_z` and `yield_slope_z`. `flight_quality` never converges (anchored to the first close). `ctf_vwap_align` is a rolling `ctf_vwap_window` (20) HTF-bar sign, refused only through the shared `ctf_source`. `ctf_momentum` is an unbounded Wilder RSI (period 14).

## Mechanism

Do not raise the pass-through `definition`: it is 0 by design (the screen starts the clock where input series begin), and raising it moves `stored_first_row` and corpus gates G2 and G6. Instead `Kernel.builder_reach` (config to rows of the builder series), read only by `feature_memory_bars` and `column_memory_bars`, composed through registry inputs (a consumer's reach is its own memory plus the largest input reach). `KernelRegistry.from_kernels` validates: keys within the kernel's outputs, ints at least 0, an output is in `builder_reach` or `builder_path_dependent`, never both. Declared reaches: `vix_z` `cross_asset_rv_window + vix_zscore_window - 1`; `yield_slope_z`, `tip_tlt_ret_z`, `hyg_lqd_ret_z` their z-score windows; `sb_corr_fast` and `sb_corr_slow` their windows; `sb_corr_z` `sb_corr_window_fast + sb_corr_zscore_window - 1`; `ctf_vwap_align` `ctf_vwap_window`. A non-1d source keeps the todo 674 refusal (reach in daily bars).

## Findings kept

- Corrected: `tip_tlt_ret_z` and `hyg_lqd_ret_z` do not need a gap-free history. The builder carries the last close forward, so the reach holds across a mid-history gap; their only start dependence is the NaN window after the ETF listing.
- `ctf_momentum`: restart the Wilder seed at t minus H (252); truncation error (13/14)^(252-14), about 2.2e-8 (about 8e-9 in the handoff estimate); every stored value moves in the last bits.
- `flight_quality_trailing`: trailing TLT minus SPY return over the APR window; the anchored column is deprecated by `ConceptRegistryService`, not deleted.
- Group A (nine columns) changed declarations only, so stored values are identical by construction.
- Sweep look counts moved by the admission: 1d 203 measurable and 1,624 looks became 212 and 1,696 (1h 214 and 856, 15m 213 and 1,278, 5m 214 and 1,284) when the builder pass-through columns were admitted (the 44-column lane moved them again).

## Pitfalls

- Pins derived from the registry (`test_sweep_nlooks.py`) move with any admission; tell the lead before landing.
- The registry module and `macro.py` are in the `ic_measure` job closure and the rebuild key; editing them moves keys.
- The test venv lives only in the main checkout.

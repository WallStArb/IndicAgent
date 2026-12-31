# Plan 186-12: feature kernels (stub)

Status: landed. `src/intelligence/features/kernels/price.py` cites the table below, kept as measured then; the declared memory in
force is `default_registry()` with `effective_memory_bars`.

### Memory and tolerance table

No kernel needed a non-zero `memory_atol`. At the probed rows (700, 1200, 1800, 2400, 2999) every windowed recompute matched the full-series float32 value exactly, including the cumsum-based rolling statistics and the Wilder recursions. Declared memory in bars, effective (own plus the longest upstream chain), small config / production config:

| Kernel group | small / production |
|---|---|
| calendar_*, canary_*, macro_pass_through, bar_shape, range_to_close | 0 / 0 |
| atr_wilder, atr_valid, range_vs_atr, informed_flow | 280 / 560 (`40 x adx_period`, Wilder seed weight below e^-40) |
| atr_z, ret_vol_ratio_fast, vol_velocity_z, vol_of_vol | 310, 310, 331, 350 / 812, 812, 827, 852 |
| gap_z | 312 / 814 |
| momentum_z_fast, mid, slow | 35, 50, 90 / 257, 272, 312 (+ velocity kernels 21 bars each) |
| rsi_fast, mid, slow | 287, 574, 1148 / 287, 574, 1148 (Wilder) |
| ret_skew_z, ret_acf1_z, ret_kurtosis_z | 31, 26, 61 / 313, 283, 343 |
| dist_from_high/low fast, slow | 300, 330 / 580, 610 |
| dollar_vol_z, vol_percentile, obv_z, amihud_illiq_z | 20, 20, 21, 21 / 252, 252, 253, 253 |
| price_vol_corr, vol_asymmetry_z | 31, 41 / 505, 505 |
| cmf, bounded_window_scalars (range_position, vol_ratio, cci, aroon) | 40 / 40 |
| bars_since_* | 20 to 101 / 20 to 252 |

186-25's warmup reads these from `feature_memory_bars`; the full per-kernel list is `default_registry().kernels` with `effective_memory_bars`.

Cut 2026-12-31. Full text: `git show d4c1f5753:.planning/phases/186-old-ensemble-chain-retirement-and-ic-engine-re-scope/186-12-SUMMARY.md`.

# Plan 186-10: the measure package (stub)

Status: landed 2026-09-29. `src/intelligence/measure/params.py` cites the field mapping below, kept as written then; the
keys in force are the ones `services/ic_measure.py` reads.

## MeasureParams fields and the APR keys 186-14 maps them to

| Field | APR key (186-14 loads; this plan adds none) |
|---|---|
| min_stride | alpha.ic.subsample_min_stride (existing) |
| bootstrap_block_size | alpha.ic.bootstrap_block_size.{tf} (existing) |
| bootstrap_resamples | alpha.ic.bootstrap_resamples (existing) |
| rng_seed | alpha.ic.bootstrap_seed (the raw constant; each cell seeds a fresh generator from it, unlike ic_engine's one advancing stream, see the 186-14 summary, review fix F5) |
| fdr_alpha | existing BH-FDR level key used by ic_engine |
| min_obs | alpha.ic.min_reliable_n equivalent (ic_engine's min_reliable_n) |
| symbol_chunk_size | new infra.* key, seeded by 186-14 |
| monitor_window_sessions | new alpha.* key, seeded by 186-14 |
| hac_max_lag | existing HAC lag key used by ic_engine |
| degenerate_std | new key or documented conventional constant, 186-14 decides (ic_engine value 1e-8) |

Exact existing key names for min_obs, fdr_alpha and hac_max_lag were not verified against `config_state` here (no APR read allowed in this plan); 186-14 must confirm them.

Cut 2026-12-31. Full text: `git show d4c1f5753:.planning/phases/186-old-ensemble-chain-retirement-and-ic-engine-re-scope/186-10-SUMMARY.md`.

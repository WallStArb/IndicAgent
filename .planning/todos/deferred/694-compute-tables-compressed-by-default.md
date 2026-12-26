---
objective: O1
gate: "a counted test or disk space needs it"
priority: P2
filed: 2026-11-28
source: owner directive 2026-11-28 ("all the compute tables need to be TimescaleDB compressed, we will have too much data")
---

# Compute tables are compressed by default

## What

Measured 2026-11-28 on ubuntu1 (TimescaleDB 2.32.0, `/` 38% used, database 141 GB):

- `feature_vectors`: 28 GB, compression enabled, no policy, 0 of 23 chunks compressed. It holds corpus run dcb7caa4's 1d output (24,417,050 rows, 11,887 names, 2004-09-10 to 2026-10-30, about 300 columns). Corrected 2026-11-28: `backfill_feature_factory` already compresses at the end of every full-universe stage, but only chunks ending before the earliest not-completed unit over all target timeframes (`compression_bound`, `feature.factory.target_timeframes` = 5m, 15m, 1h, 1d). Intraday rows share the time-only chunks and `bulk_load` refuses a unit whose range holds a compressed chunk, so a 1d-scope run compresses nothing by design.
- `feature_ic_scores`: compression enabled, no policy (empty today; the IC measure fills it next).
- `market_regimes`: 1.5 GB plain table, not a hypertable.
- Already compressed with a policy: `ohlcv_raw` (338/341 chunks), `market_data_ohlcv` (94/95).
- Large plain tables outside compute, in scope for the audit only: `ohlcv_load` 22 GB, `ohlcv_revision` 10 GB, `bar_quality_flag` 7.1 GB, `reference_raw` 1.6 GB, `bar_content_digest` 1.6 GB.

Owner directive: every compute table is compressed. The 5m and intraday feature corpus is what makes this urgent; 1d alone is 28 GB uncompressed.

## Scope

1. `feature_vectors` compressor: decide between (a) keep the factory's all-timeframe bound and accept uncompressed rows until the intraday stages complete, or (b) bound by the run's own scope and let a later intraday stage write into compressed chunks (TimescaleDB 2.32 DML on compressed chunks; `bulk_load` refuses today, so its guard and the write path change, with a measured load-time cost). Measure (b) on a scratch hypertable before choosing. Option (a) is no code change. Option (b) edits `compression_bound` in `services/backfill_feature_factory.py`, a fingerprinted file the re-pin batch (wt-repin2, 05bacd833) and todo 682 also edit: build it on the re-pin head, never on `origin/main`, and land it inside a re-pin batch with one `rebuild_code_key` move and one recompute (indicagent-b9, 2026-11-28). It never moves the key on its own; if it is not ready when the current batch lands, it waits for the next re-pin. Lead ruling (indicagent-9b, 2026-11-28): option (b) folds into a later re-pin batch, not the current one (wt-repin2, 05bacd833); its HANDOFF-repin-batch.md is not changed. Ruled for batch 723: (a) for this pin (682, landed as 2d03b25e6 in the batch). Under the all-timeframe bound a scope-1d stage compresses nothing (no intraday tf has a completed unit under its key, so 682 pulls the bound to the corpus start), and a scope-all run compresses span by span: when a span's 5m step ends, every tf has completed units through that span, the bound reaches the next span's start, and the runner's span check requires every chunk ending by the span's end to be compressed (`corpus_rerun._step_span`), which is what the run's per-span disk peak assumes. (b) and its scratch-hypertable measurement wait for a later re-pin batch (0e6a1998c).
2. Deleted 2026-11-28: a one-off `compress_chunk` pass on today's `feature_vectors`. The re-pin batch (todos 691, 684, 692) moves `rebuild_code_key` to ba018ea68ed0, so the next run recomputes every unit, and a compressed chunk would make its `bulk_load` refuse (indicagent-b9, 2026-11-28). Compression of the recomputed corpus follows item 1.
3. `feature_ic_scores`: compressed after each IC measure write session closes (it already writes through `compressed_hypertable_write_session`).
4. Done 2026-11-28: `market_regimes` is a compressed hypertable (migration 628: one-year chunks on ts, segment by regime_group and tf, order by ts DESC, policy at 30 days). Live: 1.5 GB to 136 MB (11x), 5,354,790 rows, content md5 identical before and after, 21 of 22 chunks compressed (the 2026 chunk follows the policy), 47 s. The writer's guarded replace was rehearsed on a compressed copy (equity 5m: 595,008 orphan deletes in 11 s, 6,336 changed upserts in 59 s, result exact, rolled back). Rows unchanged: the stale and orphan rows clear with todo 420's refit.
5. Done 2026-11-28: `services/compression_auditor.py` coverage check (report only, every 6 h): kinds `hypertable_no_policy`, `hypertable_policy_paused` (judged by the policy's own compress_after) and `plain_table` (any user schema, partition trees summed), floor `infra.compression_auditor.uncompressed_min_mb` (256), exemptions for plain tables only with a non-empty reason in `infra.compression_auditor.exempt_tables` (migration 627); gauge `compression_auditor_uncompressed_bytes` and alert `CompressionCoverageGap` (for 7 h). First live read: `feature_vectors` (22 chunks, 29.1 GB) and the seven plain tables of item 6 plus `market_regimes`.
6. Audit the large plain ingest tables (`ohlcv_load`, `ohlcv_revision`, `bar_quality_flag`): hypertable plus compression, or a recorded reason they stay plain.

## Failure modes

- Compressing a chunk a resumable run or a supersede step will rewrite: DML on compressed chunks works in 2.32 but is slower and takes chunk locks; never overlap with a writer.
- `bar_ts = ANY(array)` reads on compressed chunks need the BETWEEN guard (`docs/reference/gotchas.md`); check the IC measure and panel reads before and after with timings.
- Segment-by and order-by settings decide the ratio and read speed; read `timescaledb_information.compression_settings` and measure on one chunk before the full pass.
- Any column type change on a compressed table ends with a bare `VACUUM`.

## Done when

No compute hypertable holds a closed uncompressed chunk outside an active write; the guard fails loudly on drift; `feature_vectors` and `market_regimes` are compressed with measured ratios recorded here; each large plain table is converted or has a written reason.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-28, P2, owner directive. Coverage check landed (1d9156fc4). `feature_vectors` (28 GB) stays uncompressed under a 1d-scope run by design (`compression_bound` spans all target tfs; compressed chunks make `bulk_load` refuse): decide all-tf bound vs scope bound with DML into compressed chunks, measured (lead 2026-11-28: the scope bound rides a later re-pin batch, not wt-repin2); `feature_ic_scores`, `market_regimes`, large plain tables. Re-pin batch step 2 (todo 723).

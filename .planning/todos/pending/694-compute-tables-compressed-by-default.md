---
objective: O1
status: pending
priority: P2
filed: 2026-11-28
source: owner directive 2026-11-28 ("all the compute tables need to be TimescaleDB compressed, we will have too much data")
---

# Compute tables are compressed by default

## What

Measured 2026-11-28 on ubuntu1 (TimescaleDB 2.32.0, `/` 38% used, database 141 GB):

- `feature_vectors`: 28 GB, compression enabled, no policy, 0 of 23 chunks compressed. It holds corpus run dcb7caa4's 1d output (24,417,050 rows, 11,887 names, 2004-09-10 to 2026-10-30, about 300 columns). `services/corpus_rerun.py` compresses closed chunks only after a span's 5m step, so a run of scope `1d` never compresses anything.
- `feature_ic_scores`: compression enabled, no policy (empty today; the IC measure fills it next).
- `market_regimes`: 1.5 GB plain table, not a hypertable.
- Already compressed with a policy: `ohlcv_raw` (338/341 chunks), `market_data_ohlcv` (94/95).
- Large plain tables outside compute, in scope for the audit only: `ohlcv_load` 22 GB, `ohlcv_revision` 10 GB, `bar_quality_flag` 7.1 GB, `reference_raw` 1.6 GB, `bar_content_digest` 1.6 GB.

Owner directive: every compute table is compressed. The 5m and intraday feature corpus is what makes this urgent; 1d alone is 28 GB uncompressed.

## Scope

1. `corpus_rerun`: every stage step (1d included, any scope) ends by compressing each closed chunk it wrote, with the same check the 5m span step has (`uncompressed_chunks`). Edit in a detached worktree off `origin/main`, only once no corpus run imports the module (run b226f775 is resumable today); the code key moves, so land it between runs.
2. One-off: compress the existing `feature_vectors` chunks (`compress_chunk(c, if_not_compressed => true)`) once the IC measure under the current run has finished and the lead confirms no write to the table is pending (supersede deletes and pilot paths). Record ratio and wall time.
3. `feature_ic_scores`: compressed after each IC measure write session closes (it already writes through `compressed_hypertable_write_session`).
4. `market_regimes`: convert to a hypertable with compression, or record why not (size, writer pattern). Migration follows `docs/foundation/timescaledb-compressed-column-migration.md` if any column type moves.
5. Done 2026-11-28: `services/compression_auditor.py` coverage check (report only, every 6 h): kinds `hypertable_no_policy`, `hypertable_policy_paused` (judged by the policy's own compress_after) and `plain_table` (any user schema, partition trees summed), floor `infra.compression_auditor.uncompressed_min_mb` (256), exemptions for plain tables only with a non-empty reason in `infra.compression_auditor.exempt_tables` (migration 627); gauge `compression_auditor_uncompressed_bytes` and alert `CompressionCoverageGap` (for 7 h). First live read: `feature_vectors` (22 chunks, 29.1 GB) and the seven plain tables of item 6 plus `market_regimes`.
6. Audit the large plain ingest tables (`ohlcv_load`, `ohlcv_revision`, `bar_quality_flag`): hypertable plus compression, or a recorded reason they stay plain.

## Failure modes

- Compressing a chunk a resumable run or a supersede step will rewrite: DML on compressed chunks works in 2.32 but is slower and takes chunk locks; never overlap with a writer.
- `bar_ts = ANY(array)` reads on compressed chunks need the BETWEEN guard (`docs/reference/gotchas.md`); check the IC measure and panel reads before and after with timings.
- Segment-by and order-by settings decide the ratio and read speed; read `timescaledb_information.compression_settings` and measure on one chunk before the full pass.
- Any column type change on a compressed table ends with a bare `VACUUM`.

## Done when

No compute hypertable holds a closed uncompressed chunk outside an active write; the guard fails loudly on drift; `feature_vectors` and `market_regimes` are compressed with measured ratios recorded here; each large plain table is converted or has a written reason.

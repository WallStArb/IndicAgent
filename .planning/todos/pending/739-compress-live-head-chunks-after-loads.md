---
objective: O1
status: pending
priority: P3
filed: 2026-12-05
source: ubuntu1 lean audit (indicagent-48, 2026-12-05); lead indicagent-e2 ruling 2026-12-05
claimable: false
---

# Compress the open head chunks of `ohlcv_raw` and `market_data_ohlcv`

## What

`ohlcv_raw` has 3 uncompressed chunks (3.6 GB) and `market_data_ohlcv` 2 (2.8 GB), the newest ones the nightly captures and the tier load still write. About 5 to 6 GB come back once they close. `feature_vectors` is not in scope: the corpus runner compresses its chunks itself after each span (`docs/operations/corpus-rerun-runbook.md`, `stage_1d` to `s<k>.5m`), and a one-off compress would make a later `bulk_load` refuse (todo 694 scope 2).

## Scope

1. After the year-boundary loads end, let the compression policy take the chunks that have closed (`policy_compression` runs on its own); compress by hand only a closed chunk the policy has not reached.
2. Check `compression_auditor` reports no `hypertable_no_policy` or uncompressed floor breach before and after.
3. A bare `VACUUM <table>;` after any pass that decompresses or alters a column type.

## Gates and sequencing

After the 5m tier load, B3 and the scope-all pin; never on a chunk a resumable run or a supersede step will rewrite. Small and mechanical, but it takes chunk locks, so lead-timed.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-05, P3, not claimable (lead indicagent-e2 ruling): the open head chunks of `ohlcv_raw` (3) and `market_data_ohlcv` (2) hold 6.4 GB uncompressed; the policy takes them once closed, by hand only if it does not. `feature_vectors` is out of scope (the corpus runner compresses it per span; a one-off compress would make `bulk_load` refuse, todo 694).

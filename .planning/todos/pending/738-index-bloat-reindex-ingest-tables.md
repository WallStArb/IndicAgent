---
objective: O1
status: pending
priority: P3
filed: 2026-12-05
source: ubuntu1 lean audit (indicagent-48, 2026-12-05); lead indicagent-e2 ruling 2026-12-05 (pgstatindex before any REINDEX)
claimable: false
---

# Measure index bloat on the ingest tables, reindex what is over threshold

## What

By catalog size, `ohlcv_revision` is 10 GB with 5.5 GB of indexes on a 4.8 GB heap, and `bar_quality_flag` is 7.6 GB with 2.9 GB of indexes on a 4.8 GB heap. Index bloat is likely but unmeasured: `pgstattuple` was not run because it reads whole relations. Estimated gain 3 to 5 GB. Todo 694 scope 6 audits the same tables for compression; this todo is only the index side.

## Scope

1. `pgstatindex` on the largest indexes of `ohlcv_revision`, `bar_quality_flag`, `bar_content_digest` and `bar_session_choice`; record the leaf density and fragmentation.
2. `REINDEX INDEX CONCURRENTLY` only on an index above 30% bloat, one at a time, outside any window a writer holds those tables.
3. Record the before and after sizes in the todo.

## Gates and sequencing

After the 5m tier load, B3 and the scope-all pin (no writer on these tables), in a slot gap the lead names. A REINDEX takes a share-update-exclusive lock and blocks other schema changes on the table. Never start it while a load, a rebuild or the nightly captures write the table.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-05, P3, not claimable (lead indicagent-e2 ruling): `ohlcv_revision` and `bar_quality_flag` carry 8.4 GB of indexes by catalog size; `pgstatindex` first, then `REINDEX CONCURRENTLY` only above 30% bloat, in a slot gap the lead names after B3 and the scope-all pin. Estimated 3 to 5 GB.

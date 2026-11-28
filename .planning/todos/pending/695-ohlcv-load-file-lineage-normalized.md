---
objective: O1
status: pending
priority: P2
filed: 2026-11-28
source: storage audit 2026-11-28 (owner question on disk growth; todo 694 sibling)
---

# `ohlcv_load.detail` repeats per-file lineage on every load row

## What

Measured 2026-11-28: `ohlcv_load` is 22 GB, of which 18 GB is TOAST from the `detail` text column (heap 2.1 GB, indexes 0.7 GB). `massive-1d-load` rows (6,892,903) carry 16 GB of it, `massive-5m-load` rows (871,389) 2.2 GB, at about 3 KB a row. Each row's `detail` is `lineage: {...}` with a `files` list of `[session date, etag, sha256, last-modified]` for every Massive file the name's load read. A day file serves every ticker, so the same 23,342 files (`data/massive/manifest/manifest.jsonl`) are copied onto millions of rows.

## Scope

Normalize, losing nothing: one row per vendor file (key, etag, sha256, last-modified, rows, bytes) in a file table, and a load-to-file link keyed by `load_id`. The load engine writes the link instead of the inline list; a migration moves the existing lineage (parse, dedupe, link) and then rewrites `detail` without the `files` list, ending with a bare `VACUUM FULL ohlcv_load` (or `pg_repack`) to return the space. Prove equivalence before the rewrite: for every load, the reconstructed list equals the stored one (count and hash per load). Readers of `detail` are found by repo-wide grep and moved to the join.

## Boundaries

After the Massive final pass (2026-12-01/02), which still writes these rows. Lineage is a record: the migration is reversible until the old `detail` is rewritten, and the rewrite runs only after the equivalence proof passes.

## Done when

`ohlcv_load` drops from 22 GB to under 3 GB; every load's file lineage is reconstructible by join and matches the pre-migration value; the load engine writes the normalized form.

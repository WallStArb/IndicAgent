---
objective: O1
status: pending
priority: P3
filed: 2026-12-04
source: ubuntu1 lean audit (indicagent-48, 2026-12-04); lead indicagent-e2 ruling 2026-12-04 (accepted, P2, quiet window after the battery)
claimable: false
claimable_after: a quiet window with no pull, tier load or corpus run, on the lead's go (landing window rule in PRIORITIES.md)
---

# Store Massive load lineage once per file, not once per symbol

## What

`ohlcv_load` is permanent lineage (`docs/foundation/canonical-truth-registry.md`, the write record
row), read by `verdict_gate`, the corpus data gate, `gap_plan` and `bar_derivation`, so it is
never truncated. Measured 2026-12-04 (planner stats and a TABLESAMPLE, read-only): 22 GB total,
of which 18 GB is TOAST, about 8.0M rows. The bulk is the text column `detail`: the Massive
loaders (`scripts/ops/bars/ops_massive_load.py`, `MonthBatch`, through
`services/ohlcv_ingress_contract.py` `_lineage_note`) write one row per symbol series-chunk, and
each row's `lineage: {json}` note lists every day file the chunk read as
`[date, etag, sha256, last_modified]`. The same file key always carries the same ETag and sha256,
so each file's tuple is repeated once per symbol in that file (about 10,000 times for a day file).

| caller | rows (est.) | detail raw | detail stored (lz4) |
|---|---|---|---|
| massive-1d-load | about 6.7M | 3.0 KB | 2.4 KB |
| massive-5m-load | about 0.93M | 3.3 KB | 2.6 KB |

Growth from the pending 5m tier load (3,810 names, 2003-2026, one row per symbol per month
chunk, avg span 28 days measured): at most 3,810 x 279 months = 1.06M rows x 2.6 KB, so under
3 GB. That is under the 50 GB bar for P1 (lead ruling), so this stays P2.

## Status 2026-12-24

The writer works (notes now average 221 characters), so growth has stopped; `ohlcv_load` is 23 GB with 679 GB free. This
gains disk only and rewrites permanent lineage, so the lead may drop it. Landing window: the rule in `PRIORITIES.md`;
never beside a pull or corpus run.

## Scope

The writer, the manifest table (migration 652, `ohlcv_load_file`) and the backfill script are on main (d88274e18,
35e46d4cc, 88938cb03). What remains is the backfill:

1. Reader check, before any row is rewritten: every reader of `ohlcv_load.detail` or its `lineage:` note
   (`verdict_gate`, the corpus data gate, `gap_plan`, `bar_derivation`, `bar_reconciliation_audit`) goes through
   `reconstruct_detail` or reads no file list. A reader of the raw text is changed first.
2. Backfill: `.venv/bin/python -m scripts.ops.bars.ops_load_lineage_compact` (count only), then `--apply` (about 7.3M
   rows, 18.6 GB of TOAST, per-batch transactions each proved byte for byte before commit), then `--verify`. Heavy job:
   quiet window, no tier load or corpus run, free disk checked first; a kill resumes with the same command.
3. Reclaim: plain `VACUUM ohlcv_load` frees the space for reuse; returning it to the OS is `VACUUM FULL` or a repack in
   a later quiet window, free space first.
4. The three writer-side files are outside `rebuild_code_key` and `ic_measure` (measured 2026-12-04); recheck by import
   at the backfill, since d88274e18 changed the contract module.

## Gates

- `--verify` passes over the whole proof log; the data gate and `verdict_gate` results are unchanged on the same inputs
  before and after.
- Done when `ohlcv_load` is under 3 GB (from 695) and each load's file lineage is reconstructible by join. State at
  2026-12-15: 23 GB, 8,895,793 rows, `ohlcv_load_file` empty.
- No further code review unless the backfill script changes.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-04, P2, claimable after the 698 battery with no tier load running (lead indicagent-e2 ruling, from the ubuntu1 lean audit): `ohlcv_load` is 22 GB, 18 GB of it TOAST, because the Massive loaders repeat every day file's (date, ETag, sha256, LastModified) in each symbol's lineage note. A per-file manifest makes it lossless and about 16 GB smaller. The 5m tier load adds under 3 GB, so it stays P2. Outside every pinned closure.

## Merged from todo 695 (triage 2026-12-13)

- [ ] (695) Done when `ohlcv_load` is under 3 GB and each load's file lineage is reconstructible by join (proven equal before the old `detail` is rewritten; end with `VACUUM FULL` or a repack).

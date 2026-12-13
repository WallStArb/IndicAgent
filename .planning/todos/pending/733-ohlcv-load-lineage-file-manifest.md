---
objective: O1
status: pending
priority: P2
filed: 2026-12-04
source: ubuntu1 lean audit (indicagent-48, 2026-12-04); lead indicagent-e2 ruling 2026-12-04 (accepted, P2, quiet window after the battery)
claimable: true
claimable_after: the 698 battery has run and no tier load is running (ops_massive_load writes the rows this changes)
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

## Scope

1. A per-file manifest relation keyed by the vendor file key (date, ETag, sha256, LastModified,
   dataset), written once per file by the Massive load path; the load row's lineage names its
   file keys (or a file-set id) instead of repeating the tuples. Lossless: every byte of today's
   lineage is recoverable by a join, and a test proves it on a sample of existing rows.
2. Backfill the manifest from the existing `detail` notes, rewrite the existing rows' notes to
   the compact form in batches, then reclaim the TOAST space (a plain `VACUUM` frees it for
   reuse; returning it to the OS needs a rewrite, so it is a quiet-window step under the
   compressed-migration rule's spirit, with the free-space check first). Expected: about 16 GB.
3. Every reader of the lineage note follows the new form (grep `lineage:` and `detail` readers;
   `bar_reconciliation_audit` and the reconciliation checks are the first to read).
4. Closure facts (measured 2026-12-04): `services/bar_load.py`, `services/ohlcv_ingress_contract.py`
   and `scripts/ops/bars/ops_massive_load.py` are outside the `rebuild_code_key` closure and the
   `ic_measure` closure (checked by import), so this moves no pinned key. `ops_massive_load` is
   the tier-load writer and the corpus data gate imports `bar_load`, so neither is edited while a
   tier load or a corpus run is live.

## Gates

- A lossless round-trip test (old note equals the join, byte for byte after JSON normalization)
  on a sample from each caller.
- The data gate and `verdict_gate` results unchanged before and after on the same inputs.
- Done-Coding SOP with an independent review (a migration and a writer change).

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-04, P2, claimable after the 698 battery with no tier load running (lead indicagent-e2 ruling, from the ubuntu1 lean audit): `ohlcv_load` is 22 GB, 18 GB of it TOAST, because the Massive loaders repeat every day file's (date, ETag, sha256, LastModified) in each symbol's lineage note. A per-file manifest makes it lossless and about 16 GB smaller. The 5m tier load adds under 3 GB, so it stays P2. Outside every pinned closure.

## Merged from todo 695 (triage 2026-12-13)

- [ ] (695) Done when `ohlcv_load` is under 3 GB and each load's file lineage is reconstructible by join (proven equal before the old `detail` is rewritten; end with `VACUUM FULL` or a repack).

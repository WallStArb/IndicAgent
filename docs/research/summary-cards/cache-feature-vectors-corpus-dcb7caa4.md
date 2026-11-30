---
card_id: cache-feature-vectors-corpus-dcb7caa4
kind: dead_cache
title: "Superseded cache: the 1d feature_vectors corpus of run dcb7caa4 (key 487f4ab434df)"
idea: The first full 1d feature corpus of the scope-1d corpus rerun, rebuilt through the rebuild writer at code key 487f4ab434df; successor runs be3a2921 and 903dd334 adopted its units, and 903dd334's 1d IC measure was computed from it.
verdict: NO_CONCLUSION
verdict_date: 2026-11-30
recipe:
  spec: null
  script: services/corpus_rerun.py
  recipe_commit: 86161748e4b7107a760217acfadafdf989ff48e5
results: []
known_defects:
  - Column screen at feature_complete failed on 523 cells (G1 11, G2 23, G3 489, G6 0) and was ruled disclosed, not a bar defect or compute bug that can move a counted test (ledger 2026-11-27c).
  - The trend trio (trend_direction, trend_leg_count, trend_duration_bars) stored 0 on no legs, at most 353 of 19,744,193 finite 1d rows, entering pooled IC as ties (ledger 2026-11-27c; declared NaN on no legs by todo 691 at key 24513ef6740e).
  - dividend_yield read Yahoo coverage only, so Massive-only names were all NaN (todo 684; fixed at key 24513ef6740e).
  - days_to_month_end remnants left the IC measure warning feature_names_missing missing=1 (todo 710; deleted at key 24513ef6740e).
spans_looked_at: []
forward_span_looks: 0
tables: [feature_vectors]
status_now: closed
reopened_as: null
reproducible: false
sources:
  - docs/plans/methodology-change-ledger.md
  - db:corpus_run
  - db:corpus_run_step
  - db:provenance_batch
related_cards: [cache-feature-vectors-v1]
---

# Superseded cache: the 1d feature_vectors corpus of run dcb7caa4

## What was tried

Corpus run dcb7caa4-b1d0-4736-be54-197c9e521dce (scope 1d, commit 86161748e, rebuild code key
487f4ab434df, horizon 2026-11-01) rebuilt the 1d feature matrix of the stage 2 universe through
`services/corpus_rerun.py`: data gate and pin gate 2026-11-27 00:52 to 00:56Z, pilot (65 names)
00:56 to 02:33Z, stage_1d 05:14 to 10:18Z.

## What was found

515 completed `feature_vectors` units, all 1d, 12,857 symbol slots, ranges from 2003-01-01 to
2026-11-01, 24,417,050 rows (`provenance_batch`, read 2026-11-30). Its own `feature_complete`
failed at the column screen on 523 cells, which ledger 2026-11-27c ruled disclosed. The successor
runs adopted the 515 units at the same key: be3a2921 (`feature_complete` 2026-11-28 23:55Z) and
903dd334 (`feature_complete` 2026-11-30 07:08Z, then its 1d IC measure 07:11 to 12:20Z). The IC
measure's `feature_ic_scores` rows are records and stay; this card covers only the feature rows.

## Why closed

Derived cache. The re-pin batch (e0055dd4b, rebuild code key 24513ef6740e) changes stored values
of columns the first counted sweep reads (todos 684, 691, 710), so the counted sweep runs on a new
run at the new key. That run's units cover the same (symbols, tf, range) under new batch keys, so
this run's units are superseded and their rows deleted first
(`scripts/ops/ops_corpus_supersede_run_rows.py dcb7caa4-b1d0-4736-be54-197c9e521dce --apply
--completed-run`, the corpus rerun runbook's recovery). It is reproducible: a run pinned at
86161748e with the same APR hash would recompute it (not verified, so `reproducible` stays false).

## Where the numbers came from

```sql
SELECT tf, count(*), sum(row_count) FROM provenance_batch
 WHERE run_id = 'dcb7caa4-b1d0-4736-be54-197c9e521dce' AND target_table = 'feature_vectors'
   AND status = 'completed' GROUP BY tf;   -- 1d | 515 | 24417050
```

The supersede tool's dry run (2026-11-30 23:02Z) matched every unit's recorded row count with its
stored rows: 515 units, 24,417,050 rows, 0 mismatched. Step times are `corpus_run_step`.

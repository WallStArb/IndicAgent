---
objective: O1
status: pending
priority: P1
filed: 2026-12-12
source: opus re-review of the 775/772/774 stack, 2026-12-12
claimable: false
---

# Recorder refuses a resume under a moved spec

## End state

A resumed `ic_sweep` record can never write an already recorded block again as a new look. It refuses before any write.

## Problem

`min_names` (`alpha.ic_sweep.min_names_per_session`) and `min_bar_fraction` are read from APR and are not in the run's pinned set, and `--symbols`, `--start` and `--feature-table` pass the launcher into a real record. Any of them moving between a failed record and its resume changes `block_spec`, so every spec hash moves and the blocks are written again: undeclared looks (E21 rule 6). It fails loudly afterwards (the vintage count no longer matches), not before. The hole exists on main, not only on the 775 branch.

## Scope

- Pass the run id into `record_blocks` (`services/ic_sweep_recorder.py`).
- Before the declared-count check, look for an earlier real evidence row of this run's block (same commit, timeframe, horizon, direction and `feature_names`, `started_at` at or after `corpus_run.created_at`) under a different `spec_hash`. On a hit raise `LedgerRefusal`: a moved spec is a new look, start a new run and declare it.
- Test: record with `min_names=10`, resume with `min_names=20`, expect the refusal and no write.

## Gates

Targeted tests, full suite, `tools/gate.py` (research code), independent review. Land only when no run is active.

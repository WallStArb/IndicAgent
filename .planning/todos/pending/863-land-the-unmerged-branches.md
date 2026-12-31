---
objective: O3
status: pending
priority: P1
filed: 2026-12-30
source: branch triage 2026-12-30; owner ruling 2026-12-30 18:52 EST (STATE.md)
---

# Land the unmerged branches that hold needed work

Verdicts and evidence: `logs/lead/branch-triage-1230.md` (on the host). "Merges clean" there is textual; no branch was
tested. Each landing passes the Done-Coding SOP, and the branch is deleted after it (all heads checked then were in the
`~/backups` bundles). Landing window rule: `PRIORITIES.md`.

## Now

- [x] Seven docs branches finished 2026-12-30; delete each once this is on origin/main: `wip/hq-442-cost-correction` (6a8ab0de9),
      `wip/hq-858-revision` (eb16814df), `wip/440-grammar-design` (6e135bb44), `wip/603-ladder-design` (8ad9a2e35),
      `wip/timing-grid-entries-2` (e5a416302), `wip/187-17-replan-1216` (5b26ef760), `wip/187-18-design-draft` (7bc3889cf).
- [x] `wip/hq-overlap-screen` (915254f09; 442, 847). Its tests also pass on the 442 rebuild head f72220696.
- [x] `wip/166a8e-650-heldcount-1226` (acbd52b6b; 650). The selection gate reports the sessions it drops.
- [x] `wip/166a8e-846-t7` (0d552c9bb; 846). The withdrawn list of ledger 25c is
      `docs/research/dividend-withdrawn-events-2026-12-25.csv`. Keep its worktree until the 442 read. Ledger 25c cites
      the branch and 0d552c9bb, so bundle the tip before deleting the branch.
- [x] `wip/827-dead-code-1224` (fbc5eca2c; 827), part one, re-cut: the capture completeness ops script with its test, and
      `read_write_params` in `ohlcv_raw_writer.py`. Keep the branch or its bundle for part two.

## In a window

- [ ] `wip/841-otel` (7e8395ab5; 841), when no `backfill_feature_factory` or `ic_measure` run is pinned or resumable.
      `otel.py` is also imported by the always-on compression auditor and by the timer jobs, so plan the window with a
      restart of that service. Independent review and full suite owed. Its todo 849 list is on main.

## After the 442 read

`457-824-rebased-1223`, `166a8e-dividend-step6`, `dividend-scoring` and `184-batch-prebuilt` were removed from GitHub on
2026-12-30; restore from `~/backups/backed-out-20261230.bundle` (refs/keep/<sha>): 9185d87c6, 2dedfafc0, c80e23ddd, a3562b395.

- [ ] `wip/457-824-rebased-1223` (9185d87c6; 457, then 801 and 832). Re-check of the head, `tools/gate.py`, ledger
      disclosure; conflicts with the 442 rebuild in `spec.py`. About a day plus the proof run.
- [ ] `wip/166a8e-dividend-step6` (2dedfafc0; 846 step 6, cannot be skipped). Migration 697 not applied. Review, suite,
      then a 1d rebuild.
- [ ] `wip/dividend-scoring` (c80e23ddd; 846 step 4). Review owed; V5 is expected to fail, so a note may do instead.
- [ ] `wip/827-dead-code-1224`, part two: `load_scrub_params` and `open_batch_sync`/`close_batch_sync` (feature rebuild
      closure).
- [ ] `wip/184-batch-prebuilt` (a3562b395; 184-13 and 184-14): land or drop when phase 184 is scheduled.
- [ ] Todo 833: see the private runbook.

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

- [ ] `wip/hq-442-cost-correction` (6a8ab0de9; 442, 437). Fix line 91 first: the window price is the mean of minute
      closes from raw minute bars (ruling 12-28 14:10), not of 5-minute closes. Docs only. Main's half-spread table is wrong.
- [ ] `wip/hq-858-revision` (eb16814df; 858, gates the next feature rebuild). Docs only.
- [ ] `wip/hq-overlap-screen` (915254f09; 442, 847). Targeted tests and lint; no suite record for that head. 
- [ ] `wip/166a8e-650-heldcount-1226` (acbd52b6b; 650). Report the sessions the selection gate drops. Review owed.
- [ ] `wip/166a8e-846-t7` (0d552c9bb; 846). The csv only: the 130 withdrawn events of ledger 25c, as a record or as the
      fixture of the open `massive_dividends_v2` fix (the merge conflicts). Keep its worktree until the 442 read.
- [ ] `wip/440-grammar-design` (6e135bb44; 440). Park the draft in `docs/plans/archive/`, repoint owner action sheet 15.
- [ ] `wip/603-ladder-design` (8ad9a2e35; 603). Same, owner action sheet 17.
- [ ] `wip/timing-grid-entries-2` (e5a416302; 832). Fold the 09:31 and 09:35 entries into the archived drafts; 3 conflicts.
- [ ] `wip/187-17-replan-1216` (5b26ef760). Replaces the obsolete plan text; then drop the branch name from ROADMAP and STATE.
- [ ] `wip/187-18-design-draft` (7bc3889cf). Into `docs/plans/archive/` or the phase plan; then drop the branch name from
      ROADMAP and STATE.
- [ ] `wip/827-dead-code-1224` (fbc5eca2c; 827), part one: the capture completeness ops script with its test, and
      `read_write_params` in `ohlcv_raw_writer.py`. Re-cut, do not merge (5 conflicts).

## In a window

- [ ] `wip/841-otel` (7e8395ab5; 841), when no `backfill_feature_factory` or `ic_measure` run is pinned or resumable.
      Independent review and full suite owed. Its todo 849 docs part can go now.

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

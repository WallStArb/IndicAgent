---
objective: O3
status: pending
priority: P2
filed: 2026-12-23
source: owner, relayed by the chief about 02:05Z 2026-12-23
claimable: true
---

# Project housekeeping: worktrees, branches, logs, dead code, memory

Owner: "you need to start doing serious project housekeeping worktrees logs dead code things no longer needed old memory sumnarized consoldated deketed if not necessary". Rule: `CLAUDE.md` "Cleanup (owner 2026-12-05)".

End state: only what the future state needs is kept. Ideas worth keeping are summarized first.

Scope, checkable, one area per pass, listing before deleting:

- [x] Worktrees and branches (local and remote): remove merged and abandoned ones; list each unmerged one with a ruling from the lead.
- [x] `logs/`: delete old run logs and scratch; keep what a ledger entry, gate, plan or todo cites (check by search before deleting).
- [x] Memory: merge and shorten; delete resolved lane and handoff notes; keep the index under its limit.
- [ ] Dead code, scripts and tests of deleted logic: measure reachability first; anything in a fingerprinted or pinned closure waits until E17, Part C and the 442 read are done.
- [ ] Old documents belong to todo 826, not here.

Guards: never a live or locked worktree, a dirty or unmerged one without a ruling, a running job's inputs (E17 worktree and logs, the tape pull and its worktree and data), frozen captures, or anything a ledger entry cites. No data is deleted under this todo: the owner's words do not cover it.

Report: what was removed with counts and sizes, and what was kept and why.

## Progress (lead, 2026-12-23)

- Split: the lead has worktrees and branches; session "Worktrees, logs, and dead code cleanup" has logs, memory and dead code.
- Worktrees and branches done: 3 finished worktrees removed; 35 remote and 1 local wip branch deleted (15 fully on main;
  20 superseded or abandoned; bundles and stubs deleted 2026-12-31, owner). Manifest
  `logs/lead/housekeeping-827-manifest.md`.
- Kept, 21 remote wip branches: pending landing or cited by an open todo, plan or ledger. Re-rule when their todo closes.
  `wip/4b7f-todos-1217` is deleted from origin and needs nothing recovered: main has todos 797 and 799, and 798 was renumbered to 829 (008e34966).
- Kept worktrees: E17, tape pull, tape review, `184batch` (unmerged), `ia-wt-7fbee6c` (panel snapshots for the held timing scan).
- Logs and memory done (session "Worktrees, logs, and dead code cleanup"): 201 uncited log files (7 MB) deleted, list in the
  manifest; memory 168 files to 17, backup `logs/lead/memory-backup-1223.tgz`.
- Dead code open: 53 candidates measured in `logs/lead/dead-code-827.md`, none approved. Dead functions, mutual-import
  clusters and tests of deleted logic are not measured. Pinned closures wait for the 442 read.
- Dead code 2026-12-30: the capture completeness check and `read_write_params` deleted. List with dispositions:
  `logs/lead/827-dead-code-nominations-1224.md`.

## State 2026-12-23 ~12:30Z (lead)

Done: dead worktrees; stale logs and 21 planning files; 228 closed todos; dead code batch A and the two ruled modules.
Open: completed phase directories (senior, worktree ia-wt-332de5-phases); code batch B (7 files, needs an APR
retirement migration; after the 442 read) and the later list in logs/lead/cleanup-code-1223.md; one ruling on the
migration contract tests.

## Open items from the lead notes of 2026-12-23 (added 2026-12-23)

All wait for the 442 read where they touch a pinned or fingerprinted closure.

- [ ] Code batch B (7 files) and the LATER list in `logs/lead/cleanup-code-1223.md`; needs a migration retiring five APR keys and the truncated-bar key.
- [ ] One lead ruling on the migration contract tests.
- [ ] The "lead to rule" items in `logs/lead/cleanup-files-1223.md` (an 84 MB StepM npz, old lead notes, `logs/lead` hits that fail `test_no_self_matching_pgrep` on the primary only).
- [ ] Design ruling on the listing-venue writer and table: its docstring says no price series is wired, while the D7 coverage check still reads the table.

## Merged from todo 601 (2026-12-23): Slop audit: measure the consumer graph, then delete what has no reader

not housekeeping: regime-conditional and incremental IC (`docs/plans/2026-11-09-regime-conditional-and-incremental-ic.md`, IDEAS line); 558 redundancy_group, 652 `structure_integrity`, `bars_since_extreme_move` threshold, column-screen clock > 474; 465 Ring 0 metrics cleanup and pinned-closure dead items stay listed in 827

- [ ] (558) Measure `ret_acf1_z` against `ret_autocorr_1` and fill `redundancy_group` from measured correlations (1d rows before 2025-12-24; a finding drops nothing on its own). The pre-rebuild candidate list stays the owner's to change.
- [ ] (652) `structure_integrity` is 1.0 on nearly every row (no information): retire or redefine it.
- [ ] (652) `feature.bars_since_extreme_move.sigma_threshold` (2.0) applies to the std of absolute returns, about 1.2 sigma of returns, so the event fires on 22 to 30 percent of bars: rule the definition.
- [ ] (652) The column screen's context clock should come from the reference input series, not the screened rows.

Full text: `git show 204020db2:.planning/todos/pending/601-slop-audit-measure-then-delete.md`.

## Merged from todo 805 (2026-12-23): .planning/milestones can be stubbed and deleted once the allow-list expiry test has another source for plan SUMMARY existence

"change the SUMMARY source before deleting milestones"

Full text: `git show 204020db2:.planning/todos/pending/805-planning-milestones-deletion-needs-another-summary-source.md`.

## Database space (merged from todo 850): lead-assigned, not claimable

Owner cleanup request 2026-12-25 07:36 EST; inventory by 7ad43e (`logs/lead/cleanup-inventory-1225.md`). An idle worker's claim on this todo does not cover these; the lead assigns each, behind its own
gate. The no-data guard above still stands. Done 2026-12-25: empty indexes on compressed chunks rebuilt (database 222 to 211 GB).
`feature_vectors` stays uncompressed: a pilot shrank two chunks by only about 17% (about 5 GB over the table), and a
compressed chunk makes `bulk_load` refuse the later rebuild.

- [ ] 11 GB of relation files with no `pg_class` entry (111 files, the large sets written 2026-11-12 19:41). Find the
      cause, then reclaim by a designed procedure with a backup first. Never delete by hand on a running cluster.
- [ ] `integrity_monitor` (1.7 GB) has no compression: a reviewed migration adds it.
- [ ] After the wide tape pull is verified ([830](830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md)):
      delete the superseded narrow tapes (41 GB), only with the owner's confirmation and proof that
      the wide copy covers them. Lossless zstd of the tapes stays with todo 737.
- [ ] After the 442 read: its rerun logs and masks (about 4 GB).

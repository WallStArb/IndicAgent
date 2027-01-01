---
objective: O3
status: pending
priority: P3
filed: 2026-12-23
source: owner, relayed by the chief about 02:05Z 2026-12-23
claimable: false
---

# Project housekeeping: branches, dead code and keys, old documents, disk

Absorbs 826, 780, 863, 733, 737, 685.

Owner: "you need to start doing serious project housekeeping worktrees logs dead code things no longer needed old
memory sumnarized consoldated deketed if not necessary". Rule: `CLAUDE.md` "Cleanup (owner 2026-12-05)".

## What it gets us

Only what the future state needs is kept, ideas worth keeping are summarized first, held branches land or are dropped,
and disk stays free.

## Order and gates

- Code, keys and tables in a pinned or fingerprinted closure wait for the 442 read (and E17 and Part C).
- Guards: never a live or locked worktree, a dirty or unmerged one without a ruling, a running job's inputs (E17
  worktree and logs, the tape pull and its worktree and data), frozen captures, or anything a ledger entry cites.
- The housekeeping words do not cover data. A claim on this todo does not cover the database space items, the lineage
  backfill (733), the tape recompression (737) or a one-way table drop: the lead assigns each behind its own gate, and a
  one-way drop needs the owner.
- One area per pass, listing before deleting.

## Done when

Every listed branch is landed or dropped, dead keys and tables are gone or have a written reason to stay, and the
report says what was removed (counts and sizes), what was kept and why.

## Held branches

Verdicts and evidence: `logs/lead/branch-triage-1230.md` (on the host). "Merges clean" there is textual; no branch was
tested. Each landing passes the Done-Coding SOP and the branch is deleted after it. Landing window rule:
`PRIORITIES.md`. The older heads are held only as local refs `refs/keep/<sha>` (bundles deleted 2026-12-31).

| Commit or branch | Work | Lands with |
|---|---|---|
| `wip/841-otel` (4bafaef4f local; origin 7e8395ab5) | loud collector failure | 841 |
| `wip/059cd5-650-reselect` (85d621a9c, keep ref, this host) | split re-select, migration 715 | 650, after the replay |
| fbc5eca2c | dead code, part two | 844's rebuild batch |
| `wip/166a8e-846-t7` (0d552c9bb) | done; the worktree stays until the 442 read | delete after the read |
| a held local branch | named in the private runbook | 833 |
| 9185d87c6 | slot subsets and the tie-break fix | 614's batch; 457 then only runs |
| 2dedfafc0, c80e23ddd | dividend step 6 and scoring | 846 |
| a3562b395 | economic inputs, 184-13 and 184-14 | 858, second stage |

- [ ] 9185d87c6 (was `wip/457-824-rebased-1223`): re-check of the head, `tools/gate.py`, ledger disclosure; conflicts
      with the 442 rebuild in `spec.py`. About a day plus the proof run. Then 457, 801 and 832 can run.
- [ ] 2dedfafc0 (846 step 6, cannot be skipped): migration 697 not applied. Review, suite, then a 1d rebuild.
- [ ] c80e23ddd (846 step 4): review owed; V5 is expected to fail, so a note may do instead.
- [ ] fbc5eca2c, part two: `load_scrub_params` and `open_batch_sync`/`close_batch_sync` (feature rebuild closure). Part
      one is on main.
- [ ] a3562b395: land or drop when phase 184 is scheduled.
- [ ] After the 442 read: delete the `wip/166a8e-846-t7` worktree and branch. Ledger 25c cites the branch and
      0d552c9bb, so keep a ref to the tip. The withdrawn list of ledger 25c is
      `docs/research/dividend-withdrawn-events-2026-12-25.csv`.
- [ ] Todo 833: see the private runbook.

915254f09 (overlap screen) is already on main as 066938d99 (`scripts/research/overlap_screen.py`).

Old text: `git show fe1ec86f3:.planning/todos/pending/863-land-the-unmerged-branches.md`.

## Dead code, logs and files

Worktrees, stale logs, 228 closed todos, dead code batch A, two ruled modules, the capture completeness check,
`read_write_params` and the memory consolidation are done (manifest `logs/lead/housekeeping-827-manifest.md`).

- [ ] Dead code, scripts and tests of deleted logic: measure reachability first. 53 candidates are measured in
      `logs/lead/dead-code-827.md`, none approved; dispositions in `logs/lead/827-dead-code-nominations-1224.md`. Dead
      functions, mutual-import clusters and tests of deleted logic are not measured.
- [ ] Code batch B (7 files) and the LATER list in `logs/lead/cleanup-code-1223.md`; needs a migration retiring five APR
      keys and the truncated-bar key.
- [ ] One lead ruling on the migration contract tests.
- [ ] The "lead to rule" items in `logs/lead/cleanup-files-1223.md` (an 84 MB StepM npz, old lead notes, `logs/lead`
      hits that fail `test_no_self_matching_pgrep` on the primary only).
- [ ] Design ruling on the listing-venue writer and table: its docstring says no price series is wired, while the D7
      coverage check still reads the table.
- [ ] Completed phase directories (senior): check which remain to be removed.
- [ ] `.planning/milestones` can be stubbed and deleted only after the allow-list expiry test has another source for
      plan SUMMARY existence: change the SUMMARY source before deleting milestones (was todo 805,
      `git show 204020db2:.planning/todos/pending/805-planning-milestones-deletion-needs-another-summary-source.md`).
- [ ] Pinned-closure dead items and the (465) Ring 0 metrics cleanup.

Not housekeeping, kept as a pointer: regime-conditional and incremental IC
(`docs/plans/2026-11-09-regime-conditional-and-incremental-ic.md`). The four feature items of the old todo 601 text
(558, 652) are in [844](844-post-442-feature-layer-batch.md).

## Frozen keys, tables and glossary names

- [ ] 780 (dynamic names first): `tests/unit/test_table_and_apr_key_readers.py` found keys and tables that nothing
      reads. Done when: Every frozen entry is either retired or has a written reason to stay, and the lists are
      correspondingly shorter.
- [ ] For each name, before retiring it: check for a dynamically built name (prefix or f-string reads, JSON lists of key
      names, `get_sync` with a variable), a reader outside `src/` and `services/` (dashboard, Grafana, alert rules,
      scripts),
      and planned work that names it (todos, plans). Keep and say why, or retire by migration and drop it from the
      frozen list.
- [ ] Run between heavy runs. A one-way drop (a table with rows, or anything not rebuildable) needs the owner's
      yes (typed in the acting session, or through the chief); this approval does not give it.
- [ ] 34 keys retired by `production/migrations/676_retire_unread_apr_keys.sql`. HOLD: apply only after
      select_books, the trim-last check and the 746 capture and replays (lead ruling 2026-12-13).
- [ ] 17 `alpha.{equity,rates,commodity,fx}_regime.*` keys are live: `cross_sectional_regime_model`
      reads them by the prefix in `alpha.regime.groups`. Kept in `_KEEP_KEYS`. They retire with that code under
      [858](858-macro-and-sector-regime-layer.md), and the 789 item below with them.
- [ ] `ic_math.SharpeWindowConfig` has no constructor in the repo, so its
      windowed-Sharpe function may be dead (research code, needs the determinism proof to touch).
- [ ] (789) `alpha.commodity_regime.ts_proxy_threshold` has no row in the live `config_state`, `config_schema` or
      `config_history`, and the commodity group is in `alpha.regime.groups`, so the key is used. Find why the live row
      is absent (reset, retirement, or a migration never applied).
- [ ] Re-seed it by a new migration and read it without a default (a missing key fails loudly); retire key and literal
      only
      if the group is found unused.
- [ ] Remove the `.get(..., 0.25)` fallback; add a test that the signal refuses a missing threshold. Check the import
      closure
      of any pinned run first.

Status: the frozen lists are empty and their machinery is deleted; both tables are in `_KEEP_TABLES`. 676 applies after
the 442 read (lead ruling; its earlier holds are met or lapsed, and the 34 keys were still in `config_state` at
2026-12-24). Migration 320 seeded the 789 key; the fallback is still at
`src/intelligence/regime_signals/commodity_momentum_ts.py:115`, a module 858 deletes.

- [ ] (813) Record every APR value a counted run reads: apply 691 (3 keys) after the 442 read; check the
      `apr_guarded_keys` test list at apply
      (`git show 204020db2:.planning/todos/pending/813-record-every-apr-value-a-counted-run-reads.md`).
- [ ] (531) Glossary entries or a rename for `integrity_monitor`, `dlq_events` and `instrument_metadata`; verify then
      drop `parity_certification_state` (one-way, owner)
      (`git show 204020db2:.planning/todos/pending/531-schema-names-without-glossary-entries-rename-or-gloss.md`).
- [ ] (672) `ohlcv_revision_load_id_fkey` is still `ON DELETE CASCADE`: change to RESTRICT, NOT VALID then VALIDATE, in
      a quiet window (`git show 204020db2:.planning/todos/pending/672-ohlcv-revision-load-fk-cascade-to-restrict.md`).
- [ ] (568) Drop outdated thresholds, gates and v2.x content: frozen ledger sections 2 and 4, summary cards, FAMILY2
      files; needs the owner to lift the freeze
      (`git show 204020db2:.planning/todos/pending/568-docs-cleanup-outdated-thresholds-gates-and-v2x-content.md`).

Old text: `git show fe1ec86f3:.planning/todos/pending/780-retire-the-frozen-unread-apr-keys-and-tables.md`.

## Old documents (826)

End state: one refined set of documents for ideas, with replaced documents removed. Later rounds revise the same
documents, never add a parallel copy. Design and platform ideas live in `docs/ideas/platform-blueprint.md`; alpha and
signal ideas in the table of `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` (reasoning in
`docs/ideas/idea-notes.md`). No third home.

- Owner 2026-12-23: "we can delete old ones if we stripped ideas and added to new doc and made it better".
- Owner 2026-12-24: "if it came from an older doc we can get rid of the older doc if all the ideas/conepts are taken out
  and put into a new doc".
- An owner idea is never dropped on a worker's judgment: keep it, or list it for the owner. Say which an adopted design
  supersedes.
- Each area gets an independent opus review before its deletion lands: no idea lost, no protected document touched
  (ledger, preregistrations, adopted designs, frozen records, anything a gate or look count reads), every link resolves,
  nothing in the `research/` closure.

The platform document and the first areas are done. Open:

- [ ] Inventory what is left under `docs/ideas/`, `docs/research/` (including `archive/`), `docs/plans/` and
      `.planning/research/` with one disposition each (keep, merge, stub, delete), merge area by area, one commit each.
      `tests/unit/test_planning_one_home.py` `HELD` lists what remains (`archive_not_prereg`, 37 on main); it only
      goes down.
- [ ] After the 442 read, stub the run documents: 12-06 442 task 5 drafts, combined-feature plan, segment disclosure
      design and plan, and 12-07 442 plan 2. The 12-06 preregistration stays.
- [ ] 11-15 membership amendment and the `CLAUDE.md` Alpaca lines: proposals for the lead and owner.
- [ ] The `concept_registry` rows that name 11 doc paths not on main:
      `production/migrations/710_concept_registry_doc_paths.sql` repoints them and is not recorded as applied.
- [ ] The platform blueprint additions from phases 156 to 159 and design section 18 had no independent review.

Old text: `git show fe1ec86f3:.planning/todos/pending/826-platform-prior-ideas-into-one-design-input.md` (its dated
dispositions, area by area, are there).

## Database space and disk

Owner cleanup request 2026-12-25 07:36 EST; inventory `logs/lead/cleanup-inventory-1225.md`. Lead-assigned, not
claimable. Done 2026-12-25: empty indexes on compressed chunks rebuilt (database 222 to 211 GB). `feature_vectors` is
to be compressed (owner 2026-11-28); the timing, after the intraday stages, is proposed as option (a) in
[844](844-post-442-feature-layer-batch.md), not ruled. Until then `bulk_load` would refuse the compressed chunks. A pilot shrank two chunks by about 17% (about 5 GB over the table).

- [ ] 11 GB of relation files with no `pg_class` entry (111 files, the large sets written 2026-11-12 19:41). Find the
      cause, then reclaim by a designed procedure with a backup first. Never delete by hand on a running cluster.
- [ ] `integrity_monitor` (1.7 GB) has no compression: a reviewed migration adds it.
- [ ] After the wide tape pull is verified ([830](830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md)):
      delete the superseded narrow tapes (41 GB), only with the owner's confirmation and proof that
      the wide copy covers them.
- [ ] After the 442 read: its rerun logs and masks (about 4 GB).

## From 733: store Massive load lineage once per file

`ohlcv_load` is permanent lineage (read by `verdict_gate`, the corpus data gate, `gap_plan` and `bar_derivation`), so it
is never truncated. It was 23 GB (8,895,793 rows) at 2026-12-15, mostly TOAST, because the loaders repeated every day
file's tuple in each symbol's lineage note. The writer is fixed (notes average 221 characters, so growth has stopped),
with 679 GB free: this gains disk only and rewrites permanent lineage, so the lead may drop it. The writer, the
manifest table (migration 652, `ohlcv_load_file`) and the backfill script are on main. Landing window rule in
`PRIORITIES.md`; a quiet window, never beside a pull or corpus run.

- [ ] Reader check, before any row is rewritten: every reader of `ohlcv_load.detail` or its `lineage:` note
      (`verdict_gate`, the corpus data gate, `gap_plan`, `bar_derivation`, `bar_reconciliation_audit`) goes through
      `reconstruct_detail` or reads no file list. A reader of the raw text is changed first.
- [ ] Backfill: `.venv/bin/python -m scripts.ops.bars.ops_load_lineage_compact` (count only), then `--apply` (about 7.3M
      rows, 18.6 GB of TOAST, per-batch transactions each proved byte for byte before commit), then `--verify`. Heavy
      job: check free disk first; a kill resumes with the same command.
- [ ] Reclaim: plain `VACUUM ohlcv_load` frees space for reuse; returning it to the OS is `VACUUM FULL` or a repack in a
      later quiet window, free space first.
- [ ] Recheck by import that the three writer-side files are outside `rebuild_code_key` and `ic_measure` (d88274e18
      changed the contract module).
- [ ] `--verify` passes over the whole proof log; the data gate and `verdict_gate` results are unchanged on the same
      inputs before and after. No further code review unless the backfill script changes.
- [ ] Done when `ohlcv_load` is under 3 GB and each load's file lineage is reconstructible by join (proven equal before
      the old `detail` is rewritten).

Old text: `git show fe1ec86f3:.planning/todos/pending/733-ohlcv-load-lineage-file-manifest.md`.

## From 737: lossless zstd recompression of the Massive tapes

Gate: disk pressure. `data/massive/tapes` is 452 GB (`quotes_v1` 350 GB, `trades_v1` 102 GB) on a 1.9 TB disk. The
owner's standing line is lossless recompression, never deletion. Tick data usually shrinks 2 to 3x, so 150 to 250 GB is
the lever. Heavy I/O, so lead-assigned, with a design review before the first swap.

- [ ] Measure first: `zstd -19 --long=27` on three files per tape kind (size, ratio, seconds). Stop if the ratio is
      under 1.5x.
- [ ] Per file: compress to a sibling temp file, decompress it back through a pipe, compare the sha256 byte for byte
      with the original's recorded sha256, only then swap it in place and update
      `data/massive/tapes/manifest.jsonl` in the same step. A mismatch leaves the original untouched and logs loudly.
- [ ] Readers first: every reader of the tapes (grep `tapes`, `quotes_v1`, `trades_v1`) decompresses transparently or is
      updated, and the ubuntu2 mirror, `--verify` and `--mirror-verify` judge the new files and sizes.
- [ ] A launcher under the heavy slot with `setsid`, resumable per file, one file at a time, after the loads and the
      Massive final passes, never while a tier load or a chain holds the slot. The ubuntu2 copy is recompressed only
      after the ubuntu1 result verifies.

Old text: `git show fe1ec86f3:.planning/todos/deferred/737-massive-tapes-lossless-zstd-recompression.md`.

## From 685: four harness fixes

The method is `docs/foundation/harness-improvement-sop.md`; its open checks and proposals are the first three boxes. The context cost of a cleared
session (about 22 percent, tool and skill listings) is the owner's settings to change.

- [ ] Overdue retro check dates (2026-12-27 and 12-31), for the January 2027 retro: hours a claim blocks a todo after its holder is
      gone (`tools/todo_claims.py`), `starved` snapshots that outlive a heartbeat, hand-written waiters under `logs/lead`, reruns
      at a stale pin (`tools/pin_drift.py`), self-matching process kills (`tools/proc.py`), migrations committed by a dry run
      (`tools/migration_dry_run.py`), hand writes to `corpus_run`, edits to an armed script, idle minutes per covered hour. Read
      already: December same-day closes 11% against a target under 15%, met; pull-based claiming did not lower owner
      interventions, kept on weak evidence.
- [ ] `/simplify` before code commits (`tools/check_simplify.py`): read `tools/simplify_rate.py` on 2027-01-02 (1 of 23 in the 7
      days to 2026-12-26). `CLAUDE.md` size budget of 19 KB: read bytes loaded per session on 2027-01-13.
- [ ] Two hooks proposed to the owner, whose settings they are; neither is built: refuse a Bash command whose `pgrep -f` or
      `pkill -f` pattern can match its own shell; inject the current UTC time so clock labels are read, not guessed.
- [ ] (A2) The landing suite must not depend on untracked files: `tests/unit/test_no_self_matching_pgrep.py` scans
      `logs/lead`, so one commit passes in a clean worktree and fails on the main checkout. Scan `scripts` and `tools`
      only; move the `logs/lead` scan to a host check run by `tools/run_suite.sh` as its own labelled line and by the
      `handoff` skill's inventory step (H2). In the same commit, whatever arms a script from `logs/lead`
      (`scripts/ops/gated_launch.sh`) refuses on a hit, else this loosens a guard. Same treatment for
      `test_entry_points_run_as_module.py`, which reads `logs/lead/chain-*.sh`.
- [ ] (A3) A relay entry counts only while its session lives: `is_relay` in `tools/harness_signals.py` matches a name
      alone, so a later worker with an old relay's name is never counted idle. Add `--relay-register NAME` (writes name
      and pid, refuses when no live session has it); only live entries count; the `/chief` prefix rule stays. Then (C2)
      the chief skill registers with it instead of appending to `logs/harness/relays.txt`.
- [ ] The gate runs the pilot column screen and the `open_tf` first-chunk path on a real 25-name panel when a diff touches the
      launchers, the column screen or `open_tf`: two pilot failures in five days passed unit tests with hand-fed values. The lead
      rules the cost (it needs a database). Before the intraday rerun (584) or not at all.
- [ ] `corpus_run` gains `--abandon <run_id> --reason <text>` in its runner, the table's single writer, instead of a hand UPDATE. It refuses a run with a live step process. With
      the next corpus run.

Old text: `git show 138153a43:.planning/todos/pending/685-harness-signals-logger-and-the-lead-retro.md`.
- [ ] One host guard, after the 442 read (lead 2027-01-01): a single owner of DIMM temperature and memory for every heavy job, with an
      order of priority, built by extending `scripts/ops/guarded_run_common.sh`. It lands only as the change that removes the ad-hoc pause
      scripts (the 442 pause guard, the tape runners) and brings `tools/run_suite.sh` under it. Reason: jobs that each resume at the same
      temperature start together and trip the pause again.

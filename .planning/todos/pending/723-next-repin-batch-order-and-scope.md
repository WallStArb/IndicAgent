---
objective: O1
status: pending
priority: P2
filed: 2026-12-01
source: lead indicagent-f9 lane to indicagent-cb, from logs/lead/plan-next-repin-2026-12.md (closures computed from main 92df4ac5c)
claimable: false
---

# The next re-pin batch: order, scope and gates

## What

Nothing waiting on a re-pin changes a counted number, so no key-moving landing happens before the first counted sweep and the 698 battery are done. This todo orders what lands in the batch after that, and gives each item a checkable scope and a claim status. Each item keeps its own todo; this one only sequences them.

Key facts (closures on main 92df4ac5c): `rebuild_code_key` hashes 73 files (the kernels and the writer closure of `services/backfill_feature_factory.py`); the three ic_measure job keys hash 78 files (`services/ic_measure.py` closure). `services/corpus_rerun*`, `services/ic_sweep_recorder.py`, `scripts/ops` are in neither. Measured 2026-12-02 with a committed code edit (the keys hash code, not comments): only `services/backfill_feature_factory.py` of the files tried moves the rebuild key, and only `services/ic_measure.py` moves the three job keys; `src/intelligence/bars/integrity_checks.py` (in `WRITER_UNHASHED_IMPORTS`), `services/bar_reconciliation_audit.py` and `src/intelligence/bars/daily_rule.py` move none. A rebuild-key move makes the next run recompute the stage (about 7.5 h for 1d) and re-key every unit; an ic_measure job-key move only invalidates a resumable measure.

## Gate for the whole batch

Starts after the 698 battery passes (and 669 smoke and Parts A and B), and after the sweep record and the 1d IC measure have ended. Recorder files (`services/ic_sweep_recorder.py`, `ic_measure.py`, `targets.py`, `label_inputs.py`) stay frozen from dry run A to the record's end. The intraday items (667, 668, 715) are driven by the intraday rerun (584), not by the 1d sweep.

## Order, scope and claim status

Claimable column: none of these is claimable now. Claimable means outside every pin closure (PLANNING-SYSTEM.md), and every item below edits a pinned closure. A worker may build one ahead on a `wip/` branch in a detached worktree (no push to main, no heavy job) only when the lead rules it for that item; the lead writes `claimable: true` then. Each landing records the recomputed `rebuild_code_key` and the ic_measure job keys, and needs one independent review.

| Step | Todo | Key moved | Checkable scope (done when) | Claimable |
|---|---|---|---|---|
| 1 | [703](703-refactor-backfill-feature-factory-rebuild-stage.md) split `run_rebuild_stage` | rebuild key | no function in the file over 100 lines; `--new-run` plan prints the same planned and adoptable counts as before; suite exit 0 | no (closure) |
| 2 | [682](682-skip-the-compression-bound-replan-when-stage-units-are-pending.md) skip the compression-bound replan, with [694](694-compute-tables-compressed-by-default.md) item 1 (all-tf bound vs scope bound), one decision | rebuild key | decision recorded with the measured DML-into-compressed-chunk result; the stage call no longer spends its fixed 600 s when units are pending; applied to the split code from step 1 | no (closure) |
| 3 | [472](472-ctf-source-builder-hard-coded-constants-not-apr.md) (built on wip/rp3: S/R default lookback and strength cap as `feature.sr.*` keys, migration 640), [550](550-promote-research-kernel-rolling-percentile.md) (half: the stored percentile vectorized, bit-identical to the retired loop; the research copy stays, deleting it needs a new column), [680](680-feature-code-audit-delete-dead-helpers-one-config-declaration-split-on-seams.md) (items 1, 2, 4 and 9 built; the rest later), [475](475-macro-kernels-branch-on-symbol-and-timeframe-names.md) (built on wip/rp5b: a16a0e3e0, c125d8a5d, d031a1c28, migration 641; moves the rebuild key and every unit's input_digest; reviewed clean; ruled 2026-12-02: role names, the basket in the input digest, a later re-pin; follow-ups: the column screen reads the basket, and [727](727-macro-basket-reader-history-coverage-and-membership-by-date.md)) | rebuild key (ic_measure keys too, through `_hmm.py` and the config module); migration 640 moves the apr snapshot | stored values bit-identical under the goldens and the percentile parity oracle; suite and lint_env_check green; migration 640 lands before `--new-run` | no (closure); built ahead on wip/rp3, stacked on wip/703 |
| 4 | [715](715-route-the-finer-source-path-through-intraday-axis.md), [667](667-ic-measure-time-chunk-mode-for-intraday-tfs.md), [668](../completed/668-ic-measure-checkpoint-grain-per-horizon-or-block.md) (already built and closed on main, 370596677: per-block cell spool; its remaining chunk-index part belongs to 667): the intraday scope-all pin | job keys only (667 yes; 668 none; rebuild_code_key stays unchanged, the spool is outside the writer closure) | per each todo's done-when; intraday run fits in memory at full universe; a resume loses no more than one block | no (design, closure) 667 build gated on dry run A fetch throughput; first intraday pin 1h (then 15m; 5m parked until real fetch numbers; design logs/lead/design-667.md approved 2026-12-01); 715 built on wip/rp4. |
| 5 | [108](108-hmm-multi-seed-restart-best-likelihood.md) (687 closed 2026-12-01: 5 of 51 reducible chains, 5 of 12,038 first-segment bars differ, 0 of 379 gate verdicts flip, disclosed) | rebuild key and ic_measure keys (`_hmm`) | deferred, trigger-based: the first regime-conditioned family registered; then a methodology-change entry, a regime-column recompute, `n_restarts` 5 at 1d and measured values at 1h and 15m | no (measured; trigger not fired) |

Already done and needing no code: 691, 684, 692, 710 (landed e0055dd4b; they close at the new run's `feature_complete` and first clean measure), 701 and 704 (704 closes when dry run A completes without PGOPTIONS).

Rides the batch (lead ruling 2026-12-01): migration 642 (`wip/711-642`, todo 711 item 3, drops the empty `system_events` table) is applied and pushed after 640 and 641, so the live database has no numbering gap and the live-catalog gate stays green; renumber if the batch order changes. It touches no pinned closure and no key.

## Built-ahead status (read from origin/wip/* on 2026-12-06, main at the commit that carries this table)

The assembled stack is `origin/wip/batch-723`, tip `51e908051` (25 commits ahead of its base, 186 behind main, so it rebases before it lands). Individual branches (`wip/703`, `wip/rp3`, `wip/rp5b`, `wip/715`) are the earlier, narrower builds of the same commits. Nothing below is on main.

| Step | Todo | Built ahead | Commits on the stack (wip sha) | Keys moved (from the touched files) |
|---|---|---|---|---|
| 1 | 703 | yes | `f81ffe1b2` (earlier build `b3d775411` on `wip/703`) | rebuild key (`services/backfill_feature_factory.py`) |
| 2 | 682, 694 item 1 | 682 yes, 694 item 1 ruled (a) | `ceb0b8f18` (earlier `cadf9cd2f`); the 694 ruling is in the stack's doc commit | rebuild key (same file) |
| 3 | 472 | yes | `837c80b92`, `cfd076a90`; migration 640 | rebuild key; ic_measure keys through the config module; migration 640 moves the apr snapshot |
| 3 | 550 | half (stored percentile vectorized; the research copy stays) | `608839fdd` | rebuild key |
| 3 | 680 | items 1, 2, 4 and 9 | `a2ef8ffdd`, `184187df3` | rebuild key; ic_measure keys where `_hmm.py` is touched |
| 3 | 475 | yes, reviewed clean, ruled 2026-12-02 | `9d93473e2`, `0b20bfca6`, `b8c200baa`, `18e48de36`, `1748d3ed6`; migration 641 | rebuild key and every unit's input_digest |
| 4 | 715 | yes | `11e472444` on the stack (`7bc6cb7f5` on `wip/715`) | ic_measure job keys (`snapshot.py`); lands only with no IC measure running or resumable, then `repro_frozen` |
| 4 | 667 | steps 1 to 4 plus the refusal and log | `c67bc5a93`, `0dbf3336e`, `7648c91d5` (migration 648), `a68426c91`, `795af8660`, `aa588a713`, `51e908051` | ic_measure job keys; `time_chunk_rows` is read but not pinned |
| 4 | 668 | closed on main (`370596677`) | none | none |
| 5 | 108 | no (trigger not fired) | none | rebuild key and ic_measure keys (`_hmm`) when built |
| after the sweep | 725 | no | none | none (recorder closure file; lands after the record ends) |
| rides | 711 item 3 (migration 642) | yes, separate branch | `f39a4f270` on `wip/711-642` | none |
| later | 709 calendar axis, with the `dropped_off_grid_bars` refusal | yes, parked | `c3c163c84`, review `515fc0153` on `wip/709-calendar-axis` | `snapshot.py` bytes (ic_measure job keys); lands with its own `repro_frozen` run |

### Keys moved, measured (2026-12-06)

Method: a detached worktree per commit, `services.backfill_feature_factory.rebuild_code_key()` and `services.ic_measure.job_code_key(job)` for the three jobs, stepping the stack's 25 commits from its merge-base with main (`e99fbcbde`). The method reproduces the pinned value at the base (`rebuild_code_key` 24513ef6, the re-pin batch's key). Read only; no run touched.

| Keys | Base `e99fbcbde` | Stack `51e908051` | Main `03e62c8ad` |
|---|---|---|---|
| rebuild | 24513ef6 | da3cadf7 | 0de904b9 |
| ic_measure monitoring | 4eae6ae8 | b47ea19f | 4f67daf5 |
| ic_measure proposer | 8dc8abc6 | c314a87c | 6c0c367d |
| ic_measure regime_volatility | 70e97d0d | 70d60271 | d276d141 |

Per commit, which keys move (R = rebuild, J = the three ic_measure job keys):

| Todo | Commit | Moves |
|---|---|---|
| 703 | `f81ffe1b2` | R |
| 682 | `ceb0b8f18` | R |
| 680 items 1, 2, 4 | `a2ef8ffdd` | R and J |
| 472 | `837c80b92` | R and J (the config module) |
| 550 | `608839fdd` | R |
| 680 item 9 | `184187df3` | R and J |
| 472 mypy fix | `cfd076a90` | R |
| 475 | `9d93473e2`, `0b20bfca6`, `b8c200baa` | R each |
| 475 column screen, review nit test | `18e48de36`, `1748d3ed6` | none |
| 715 | `11e472444` | J only (not R) |
| 667 steps 1 to 4 | `c67bc5a93`, `0dbf3336e`, `7648c91d5`, `a68426c91` | J only |
| 667 refusal and logging | `795af8660`, `aa588a713`, `51e908051` | J only |
| intraday recorder, ratchet, status commits | `607ec2784`, `0c4964196`, `81a735644`, `16409d5ee`, `5d2d25918` | none |

The whole stack moves all four keys relative to its base: 550, 703, 682, 472, 475 and 680 move the rebuild key (one recompute of the stage, once); 715 and 667 move job keys only, so they invalidate only a resumable measure. Main's keys already differ from the base's on all four (main has moved 186 commits since), so the stack's final keys are not comparable to main's until the stack is rebased; recompute then.

The stack also carries migrations 648 and 649 (`ic_sweep_min_bar_fraction`) and intraday recorder commits for the 1h, 15m and 5m sweeps. Migration numbers are provisional until the landing order is fixed. Before it lands the stack needs a rebase onto main, the recomputed `rebuild_code_key` and ic_measure job keys, and an independent review.

## Post-sweep recorder fix

[725](725-ic-sweep-recorder-repeated-symbols-flag-drops-names.md) (a repeated `--symbols` flag silently drops names; one line in `services/ic_sweep_recorder.py`, a recorder-closure file) lands in this batch after the sweep record has ended, with its test.

## Deferred past the batch

658 (research typing debt, with the next planned research edit), 644 (now holding 643), 397 (they avoid the closures by design), 614 rows 1 and 20 (config keys in the closures) unless a step above already edits those files.

Carried from the 2026-12-05 workers ruling (indicagent-3b, lead 45): the launchers' `apr_value_gate` pin is the
defect class. A ruled APR value cannot reach a pinned literal: `infra.feature_factory.workers` was raised to 8 and
both launchers would have refused the pilot and the stage. In this batch, for any key that is an ops tunable rather
than a pre-registered constant (workers is one), replace the literal with a schema-bounds read (`apr_int` already
bounds through `config_schema`); the batch moves job keys anyway, so it is the right key-move window.

Carried from todo 709 (closed 2026-12-03), a later key move, not this batch (lead e2 ruling 2026-12-03):

- [ ] The intraday target axis from the calendar: `wip/709-calendar-axis` (c3c163c84 off a51cca9b8, review 515fc0153: nothing material, its nits listed there). It equals the scanned axis on chunks 60 and 6 with a byte-identical panel, and saves about 13 min per 5m build. It moves the `snapshot.py` bytes, so it lands with its own `repro_frozen` run.
- [ ] With it, `build_panel` refuses `dropped_off_grid_bars > 0` on the intraday target path. Today the count goes only to the manifest, which nothing reads. Runbook step B1d (sweep all 104 chunks of the 5m tier, pass at zero dropped) covers the current scanned axis until this refusal lands.

Carried from the 2026-12-05 planning review (indicagent-3b, from the owner's question about the order of feature compute and IC), a later key move, not this batch:

- [ ] One IC pass per sweep. `services/ic_measure.py` and `services/ic_sweep_recorder.py` both rebuild the panels and call the same `session_rank_ic`; the measure keeps only `feature_ic_scores` and the recorder keeps the per-session series as counted attempts. Measured on 1d: 5.1 h for the measure and about 3.3 h for the record; the intraday records are about 89 h. Record the series once and derive the measure's outputs (proposer, term structure, monitoring) from them. Needs its own design and a proof that the derived scores equal the measured ones, and it moves the job keys.

## Done when

1. Steps 1 to 3 are on main in order, each with its recorded keys and review, in one batch so the stage recomputes once.
2. Step 4 is on main before the intraday rerun is pinned; step 5 is landed or recorded as not needed.
3. STATE.md and the rows of the items above are updated, and this todo moves to completed.

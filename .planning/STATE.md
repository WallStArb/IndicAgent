---
gsd_state_version: 1.0
milestone: v3.5
milestone_name: Unified Research Pipeline
status: in_progress
last_updated: "2026-12-05T21:25:00.000Z"
progress:
  total_phases: 9
  completed_phases: 3
  total_plans: 162
  completed_plans: 150
  percent: 33
---

# Project State

Current position only. History: git, `.planning/MILESTONES.md`, and the archived state at v3.4
close (`.planning/milestones/v3.4-STATE.md`). Earlier handoff text is in git (`git log -p .planning/STATE.md`).
Replace stale bullets with current facts; no dated narrative.

## Strategic plan (read first)

- Design: `docs/plans/2026-09-26-unified-research-to-production-design.md` (ADOPTED, E18; section 16 owns the
  sequence). One pipeline from data to a frozen book; costs never enter a test statistic but promotion needs
  positive net expectation; every look is counted and selection is Romano-Wolf StepM; each book gets its own
  forward span; raw data is permanent, derived data is cache. Evidence rules E15-E18 (E21 adopted 2026-11-13).
- Milestone v3.5 Unified Research Pipeline, phases 183-188 (ROADMAP.md). Goal: test families on features,
  factors and regimes as soon as the data is complete. Order: data gate (Massive admission, step 7) -> 186
  rebuild and the 584 pin -> 184 on the rebuilt table -> 187 selection core -> feature and regime families ->
  188 on a candidate book. Operative path: `docs/plans/2026-11-03-path-to-first-counted-test.md`.
  Since the owner's 2026-12-03 order the first target is the counted answer at every timeframe:
  `docs/plans/2026-12-04-post-alltf-ic-sequence.md`; the steps to the first frozen book are
  `docs/plans/2026-12-05-path-to-first-frozen-book.md`.
- Research record: `docs/research/construction-verdict-ledger.md`; check it before recommending a candidate.
- Owner rule (2026-10-30, 2026-11-04): no real-data hypothesis test and no corpus compute until the data gate passes.

## Handoff (standing lead; the loop is in CLAUDE.md)

Goal (owner 2026-12-03, refining 2026-11-15): the counted answer at every timeframe as soon as possible; the 1d answer is a step. Pick every assignment by whether it shortens that path. The clean-data rule (E21) holds: no real-data hypothesis test and no corpus compute until the data gate passes.

Position:
- Data layer: the Massive archive (2003-09-10 to 2026-11-18, 82 GB, `--verify` and `--verify-etag` exit 0, a second copy on ubuntu2, no off-site copy by owner decision) is loaded raw. Canonical is Massive to the pinned seam 2026-11-16 (`config/bars/massive_archive_end.json`), then Alpaca; no IBKR (code, units and raw from 2003-09-10 deleted, the 672,245 earlier rows stay, ledger E22); 1m and 4h are not canonical. The Massive step 7 canonical rebuild, D5 timers and Part F are done ("step 7" below means the stage 2 membership rebuild and re-pin).
- Rulings in force: Massive is the yardstick (an incumbent-defect call needs a third witness); survivorship is measured and disclosed, never a gate; extended hours are raw only; low-value names (owner 2026-11-15) get no more effort.
- Stage 2 universe (todo 609, s0 to s8 done): the s5 rebuild and re-pin are done (membership 1,042,561 rows over 12,857 securities; `CLOSED_LIST_CANDIDATES_SHA256` af96da67, `22be5378a`); the data gate at scope 1d passes. Corpus runs are in Lane C below. Todo 648 (`security_type` table, writer, membership wiring) is on main. Years 2003 to 2006 and 2009 stay under the 2,950 member floor and are disclosed, not chased. Both amendments (2026-11-21 and 2026-11-21b, placement rule P1) are adopted (owner veto reserved).
- Dividends (todo 651, closed): Massive is a third dividend coverage source (rule `massive-dividend-coverage-v1`, migration 608), loaded and read by the research snapshot. Measured on the first counted panel: `div_covered` covers 59.7% of member cells (was 23.1% with Yahoo alone), 6,700 of 12,245 names; 5,292 member names stay uncovered (all dead: 5,192 with no events at all, 96 whose coverage misses their member days, 4 with gap rows only); ledger 2026-11-21d (`74bb4ffd0`).
- Pin gate: `d2_landed` passes for all 12,857 members with pinned holds in `infra.corpus_rerun.d2_landed.held_verdicts` (ledger 2026-11-21e, 2026-11-21f, 2026-11-24k); the member verdicts were refreshed 2026-11-28 06:58Z.
- Splits and the A3 sweep: todo 646 landed 3,026 Massive reference rows plus 140 reverse splits, with corrections; the member history audit is clean (0 findings, proven starts written for 11,163 inactive members). The strict sweep is gated by materiality (owner 2026-11-20, CLAUDE.md): split-shaped or wrong-scale breaks in the name-years the compute reads (C for 1d, B for 5m); the rest is disclosed with class counts. Lane A2 landed 31 market split rows, 17 dispositions and two bad bars; the disclosure and the open lists are in todo 629.
- E17 batteries: the statistic memory fix landed (todo 638). Amendment A4 (2026-11-21c) dropped M3 from the daily residual family; the reduced family passed pooled on seed bases 7,000,000 and 8,000,000 and the record `research/battery_passes/daily_residual_2026-11-21.json` is bound (H-C seasonality rebound at the same commit). The family runs of 2026-11-22 to 2026-11-25 were deleted on 2026-12-03 and count toward nothing (ledger 2026-12-03b; archive `logs/archive/reset-2026-12-03/`); the battery records stay, they are null calibrations and not looks. The R-1 and R-2 notes of 2026-11-23b are void with the looks they described.

Counted looks so far: none. The ledger count restarted at zero on 2026-12-03 (ledger 2026-12-03b: `research_run` and `research_run_series` emptied, `alpha.research.budget_m` 30, vintage id `vintage_1` kept; the first counted work is the first IC sweep on the rebuilt corpus). The earlier families (daily residual, H-C seasonality E23, family 9 E26, family 10 E24) are ideas to reopen with their provenance named, not evidence. The order of families after the counted answer is `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` (the single order since 2026-12-05); the rules that bind them are in `docs/plans/2026-11-24-family-order-after-1d-corpus.md`. H-B (persistent) registers after the first sweep (ledger 2026-11-28a). Family 9's close member input (todo 653, P2) edits two runner statistic functions and rebinds both battery records in the same commit.

Queue (one heavy job at a time, detached, under the DIMM watchdog with the host thermal cap on and 8 stage workers):
- Build-ahead lanes (owner 2026-12-05, d4f194a28): 442, the combined-feature ridge book over every admitted daily feature, walk-forward and judged as one attempt (the owner's stated point of the system; unpaused as its home); 747, every family and book test reports by liquidity, size and idiosyncratic-volatility segment, the search steers toward the least efficient segments, the pooled statistic stays the test statistic; 748, daily and intraday clocks by default (5m, 15m, 60m, daily), a family found on an intraday clock registers on that clock and at the daily horizon from the intraday source, the 15m and 5m book certificates and the 5m-to-daily route live there, 1m is not loaded. All three build ahead on wip branches in pinned closures and land in the re-pin window after the scope-all stage's compute.
- Host fault (ledger 2026-11-24b, 2026-11-24g): DIMM overheating on 2026-11-23 corrupted memory and killed the first family 10 runs; the data scan was clean. Standing rules: host thermal cap on (`indicagent-host-thermal-cap.service`), DIMM alerts loaded (`production/alertmanager-rules.yml`; no receiver delivers until the owner supplies credentials), 8 corpus-stage workers (raised 4 to 8 on 2026-12-05, APR version 3, under the owner's measured 85 C gate; the C5a first-hour watch governs; battery workers still 4 pending the stage's first-day p99), guarded launchers. Owner: clean or repaste, airflow.
- Lane A, counted-test path: voided. The four family 10 runs of 2026-11-25 and the StepM read over 16 series were deleted on 2026-12-03 with the other counted rows (ledger 2026-12-03b). Nothing is counted until the first IC sweep on the rebuilt corpus is recorded; new families register in the order of `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.
- Lane B, data integrity: todo 649 detector and timer live (installed 2026-11-26, daily 07:45Z; base rate measured over a month). Todo 600 (owner ruled 2026-11-26: the plan lapses, about 2026-12-10; settled, do not ask the owner): verify, mirror push and mirror verify done 2026-11-26; the 20-session tape slice done 2026-11-27; the final pass is done (37e093ca1: restat, verify, verify-etag, reference capture 20261202, tar, mirror verify, lapse numbers recorded). Still armed: 48's opportunistic passes on 12-08 (massive_lastpass_20261208) and 12-09 (statements capture), with 68's mirror-after-lastpass pull executing on their completion.
- Lane C, corpus rerun, state: run dcb7caa4-b1d0-4736-be54-197c9e521dce (scope 1d, code key 487f4ab434df) owns the stored 1d compute: `stage_1d` 515 units, 24,417,050 rows, 11,887 names (peak 1.77 GiB, floor `infra.run_guarded.mem_floor_gib.stage_1d` = 24). Its `feature_complete` screen failed on 523 cells, ruled and disclosed in ledger 2026-11-27c (none moves a counted test; the kernel `zero_is_state` declarations landed with the re-pin batch). The first 1d IC measure ran on successor run 903dd334 (adopted all 515 units; 5 h 9 min; peak 32.4 GiB, so `mem_floor_gib.ic_measure` = 34) and is complete: the recorder refuses a run whose measure has completed, so 903dd334 and be3a2921 can no longer be swept. Runs 04db3930 and 0e020c5a stay as evidence until released; earlier runs are superseded. Resume after a stop: `setsid -f bash scripts/ops/corpus_stage_launch.sh <run> <key prefix>`.
- Landed on main since the measure (CI green at 5fa873da4): 656 (5960920bd, the disposable test cluster), 669 (99a1b527c; migration 624 applied; its battery Parts A, B, C stay open behind the owner's confirmation of draft 2026-11-27b), the re-pin batch with 710 (e0055dd4b, `rebuild_code_key` 24513ef6740e, migrations 634 and 636 applied, ledger 2026-11-30a), 708 and 702 (e1cb4c7c1; 708 moves the ic_measure job keys), 717, 714, 705 (820f49937), 719 (migration 639: recorder floor `ic_sweep_recorder` = 34, `ic_sweep` stays 24 for the StepM modes), 718 (the pilot keeps the run's hold on every exit), 713 (`hold_continuity_gate`: the measure and the recorder modes judge an unbroken hold since the run's pin gate, not wall-clock freshness, so a held window may span session closes and a lapse means start a new run), 709 (progress logging in `open_tf`, the panel build and the recorder pass). 702's code is proven on the 1d half (four stored D7 windows, 0 differences, 2026-12-01; todo 702 holds the result and the owed full intraday replay). Built, reviewed and suite-green, landing after the supersede starts because they edit the supersede's launch path: 720, 721, the re-pin close-out (wip/closeout-repin) and the 702 harness fixes (wip/702-harness). 715 (wip/715 7bc6cb7f5; the finer source onto IntradayAxis) is built and held until after the new run's IC measure, because snapshot.py is under the recorder freeze.
- Landed 2026-12-03: BOW `listing_end` (migration 647, last session 2026-11-27, acquired; ledger 2026-12-03a: a delisted name gets a listing end, not a wider hold); the reset of the counted looks (ledger 2026-12-03b, `research_run`, `research_run_series` and `feature_ic_scores` emptied through `scripts/ops/ops_reset_counted_looks.py`, 18a8e6e7d; archive `logs/archive/reset-2026-12-03/`, verified restore; the count restarts at zero, budget 30, vintage id `vintage_1` kept); the 702 replay launcher (f22a35184; the full intraday replay waits for the heavy slot, todo 723, and is not launched by a worker); the public site copy now explains the method and not the current count (c8eb91dc5); the counted-state docs rewrite (5e8a3785f).
- Now (lead 45, 2026-12-05 15:45Z): the counted 1d record (1,624, ledger 2026-12-03i) and its IC measure are done; chain-post-ic is in runbook Part A, loading the 5m tier year by year (2025, 2024, 2023 done and clean; 2022 loading; years do not shrink, about 1.7 h each; years finish about 12-07 10:21Z with the nightly windows). The DEADLINE_H re-arm (48 -> 96) is armed (`logs/lead/deadline-rearm-waiter.armed.20261205T135929Z.sh`, pid 2496809, procedure `logs/lead/deadline-rearm-note.md`); without it the chain stops itself 12-07 03:00Z. At DONE (about 12-07 13:30Z): the B2 landing starts from the prestage head `be7b165fa` (suite green; PRESTAGE paragraph in `logs/lead/landing-checklist-2026-12-05.md`; rebuild key 7cd366e06267, job keys proposer c314a87c3ec4, regime_volatility 70d6027189f6, monitoring b47ea19f1b58), then B2c (734), the B3 migrations in the B3 order, B3a (733), B3b (571), the hand-close of 0380ad27 (checklist command), then chain-scope-all arms: pin and pilot, the stage through feature_complete (1h, 15m, 5m spans), the intraday records (1h n_looks 820, 15m 1,224, 5m 1,230; the ledger entry appends at the pin), the 698 battery and `select_books` (the counted 1d answer reads before the first intraday record lands), the release, the timers back. All-timeframe counted answer about 12-21 (roughly 12-14 to 12-29; durations in `logs/lead/timing-ruled-order.md`; the earlier 12-15 figure assumed a 12-05 stage start and is corrected): the intraday spans start about 12-07 23:00Z (about 37 h inside the 12-08 12:00Z deadline), feature_complete about 12-16 at the 8.0-day span estimate (3 to 14), the IC measures about 12-16/17 (1d 5.1 h and 1h about 3 h measured, 15m and 5m unmeasured), the battery 18 h, the intraday records about 89 h (65 to 160). Stage workers raised 4 to 8 on 12-05 (lead 45, APR version 3, evidence in the history row): the owner's gate is met by measurement (62 C max through a full heavy run at 4 workers, 23 C under the 85 C line), so the dominant span term may shorten if scaling holds; the pilot's per-unit rate is the first read, and a 92 C pause in the stage's first hour reverts to 4. Owner ruling 2026-12-05 (via 68): old frozen verdicts are no longer valid; `logs/phase179` and `logs/phase181` are deleted, `repro_frozen` is unsatisfiable until re-baselined, `tools/gate.py` fails loudly on research or statistics edits, and old families are to be refined and refreshed on the new data with all counters fresh (family 1's landing proof is re-ruled per the checklist amendment).
- 2026-12-03 22:38Z: the 1d record on 0380ad27 refused before any write: declared n_looks 1888 != the batch of 1624 (E21 rule 6). The 264 missing cells are 33 columns unmeasurable on 1d cross-sectional IC (date-only calendar, intraday-only, the canary) at 4 horizons, both signs. Ledger 2026-12-03i (244c48be2) declares 1624; the record restarted at 22:41Z through `chain-after-stage` in resume mode (SKIP_SMOKE, N_LOOKS, LEDGER_ENTRY), so every time below moves about 4 h later (68, Part C: record about 12-04 01:56Z; the IC measure waits out the 01:00 to 05:00Z nightly window, which stays (lead ruling: it guards the 04:40Z capture lead-in), launches 05:00Z and ends about 10:10Z; chain-post-ic about 12-04 22:10Z; the battery ends about 12-05 16:20Z; s1.1h starts about 12-06 02:05Z, about 58 h inside the deadline, 26 h at the high end). The exact unmeasured set is disclosed under 03i after the record. Lesson: derive the declared bound from measurable columns, not from the admitted width.
- 2026-12-03 23:50Z order change (owner via 48: features, IC and targets across all timeframes as soon as possible; the 1d answer is a step): the 698 battery is re-armed into the scope-all slot (after that run's feature_complete and before its intraday records, because select_books reads every counted attempt of the vintage (48's F1); N_LOOKS 1624), so chain-post-ic DONE leads straight to the B2 landing, the scope-all pin, the pilot and the intraday stage, the features finish about 18 h earlier than in the timeline below, and the intraday IC comes at about the same time. The 01:00 to 05:00Z window stays; its gap is B2's slot (61: rebase, full suite, repro_frozen after the record exits), and 48 reviews B2 and chain-scope-all independently.
- 2026-12-05 (61): short interest build-ahead (todo 736, queue family 1) is rehearsed and held: `wip/short-interest-pit`, migration 654 and `services/short_interest_writer.py`, load proof passed on the real captures (2,286,916 rows, 312 FINRA calendar dates from 96 captured schedule pages, no value change across four Massive captures). It applies in the B3 window as runbook block B3c. EDGAR FSDS (todo 735) is closed: the owner retired fundamentals and earnings-surprise as not core on 2026-12-05 (capture tool unmerged on `wip/735-edgar-fsds-capture` until cleanup, migration 655 not applied, no contact declared to the SEC). Family 1's preregistration draft: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`.
- 2026-12-03 16:34Z: dd6898ae's feature_complete screen failed on three G3 cells (measured zeros on BBBI, INHD, DCRE). They are ruled under ledger 2026-12-03g in e97cccc1e, which also deletes the eight stale G2 dividend_yield rulings; the rebuild key is unchanged. feature_complete reran from 16:40Z (`logs/lead/chain-stage-launch-fc2.out`), and chain-after-stage and the closures watcher are re-armed. The rerun failed at 17:18Z on the same cells, because the run executes the screen from its worktree at the pinned commit (c8eb91dc5), which predates the rulings. dd6898ae is marked failed. The replacement run 0380ad27-d0d0-4119-aec9-3fdcc130d746 (17:29Z) is pinned at 9e5a1ddc4 with the same rebuild key, so it adopts dd6898ae's completed units. chain-stage-0380, chain-after-stage, chain-post-ic and the closures watcher are armed on it (each source script takes RUN=<id>). The 1d record starts about 2 to 3 h later than planned. Lesson: a gate ruling reaches a run only through a new pin, so rule on screen findings before the pin, or plan the replacement run. The daily residual family's pre-registration is frozen at c6f4d1ee9 (ledger 2026-12-03h) before any sweep output; todo 731 holds its battery cell gap. The intraday `--tf` launcher change is ready on `wip/ic-sweep-launch-tf` (127d90290) and lands after the 1d IC measure; measure one intraday dry run's RSS before the record to decide whether it needs its own memory floor key.
- The counted 1d answer (runbook Part C, `logs/lead/prep-sweep-result-read.md`): record (done), IC measure, the 698 StepM battery at block 126 (16 to 20 h, attested at 4,000 sessions per ledger 2026-12-03f), then `select_books --battery`. The lead writes the ledger result entry, citing 2026-11-27a, 2026-11-28a and 2026-12-03i. `chain-battery-698` (re-armed 2026-12-04 03:24Z) takes the scope-all slot: after that run's IC measure completes under KEEP_HOLD, before its intraday records.
- Owner rulings 2026-12-02 (relayed by indicagent-66, ledger line waits for the lead's own session): no manual owner confirmations, so todo 671 item 8 is treated as satisfied by the 2026-11-28 ruling with the owner's veto reserved. Todo filing rule (6c18037d2, `tools/todo_churn.py`): unfrozen work under about an hour goes in the commit, frozen findings are checklist lines in the umbrella todo, numbers are never reassigned; November same-day close share 39%, target below 15% by 2026-12-31. Lanes: indicagent-61 runs the todo consolidation pass, indicagent-68 prepares the 702 replay launcher and reviews 61's batches, 61 reviews the launcher; lane changes go through lead indicagent-e2 only.
- Owner rulings 2026-11-28 (in the lead's session): ledger 2026-11-25c confirmed (regime-origin columns stay out of the IC sweep); ledger 2026-11-28a: the first IC sweep method (1d horizons 1, 5, 21, 63; each cell measured and mirrored; StepM over all attempts), the E21 lift extended to feature-vector families by materiality, persistent members drop to a recorded null if any battery part fails, H-B attested count 6. Also: OBJECTIVES.md active, claims and retro in the lead loop, spawned workers use bypassPermissions.
- Sessions (2026-12-05 21:20Z): indicagent-45 is lead and lands everything; e2, 61 and 48 have ended. 61's handoff is taken by the lead: the 702 claim (judge fold d9089ed79 in the first no-chain window; the 8 to 15 h intraday and coverage_cache replay in the first free 15 h window after the battery and the 1d IC measure). 61's worktrees stay held until their work lands: wt-61b2 now holds the B2 prestage head a6312886d (the workers-8 fix, reviewed), wt-61si (family 1), wt-61fs (statement facts, parked unlanded by ruling), wt-601 (until the key freeze lifts), and indicagent-wt-sweep is protected through the scope-all run's 3c (the 1d recheck worktree; commit 7b66cfecd must stay reachable). indicagent-68: DR and backup lane (the ceiling base, then the restore drill, drop 11-22 and prune, the 12-12 bound check; it holds the 651 class-4 review for A6's list at DONE; its README commit 789efe7ad landed and the tree is probe-clean). indicagent-3b: the owner's planning-doc review lane, now running the owner-requested conflict sweep over plans, concepts and decisions (rulings issued section by section; its 504, 746, 723, stubs and scan work is landed). Shared suite slot: one unit suite at a time, coordinated through `logs/lead/suites/summary.log` lines (never a self-matching pgrep), launched with setsid and never nohup.
- Lane D, hygiene (idle workers, light): worktree dispositions; 656 tasks 3 to 5 land with 669 after the IC measure (task 3 starts a capped test container, task 4 reads production). Todo 654 waits for a planned window.

Timers (live since D5): heavy-slot probe every 5 min (publishes `logs/heavy_slot.state` for the launchers, timer deferral and the spawn gate's floor lookup; the standby it once fed was retired 2026-12-04), Alpaca nightly 04:40Z, derivation 05:20 and 05:45Z, audits 06:00Z, Yahoo dividends 06:30Z, split feed auditor 07:45Z; the ubuntu2 mirror pulls at 04:30Z (`/home/bg/mirror`, no `--delete`).

Massive (todo 600): lapse about 2026-12-10, ruled; the final pass is done (37e093ca1, 2026-12-02). No filings capture from Massive (EDGAR direct if ever needed). The Massive nightly leaf (`ops_massive_nightly`) stays off.

Operator steps (sudo) done 2026-11-28: the bar-writer, cross-asset, macro-compute, roll-batch and hmm-training units removed, wave targets reinstalled from the repo, the two auditor units installed as `User=bg` (todo 479), daemon-reload; user linger is on. Do not start `indicagent-service-auditor`: it restarts any inactive `_DAG_ORDER` unit, the dormant streaming daemons included, and reads a deleted table (todo 693; stopped and disabled).

Working rules (binding): a worker editing anything a timer or service runs (providers, the nightly, bar_derivation, D7, shared writers, the dashboard) works in a detached worktree off origin/main; nothing unpushed stays on shared main; every landing gets an independent review; measure a defect class and its base rate before naming a rule; judge tests by the summary line or exit code, never a tail; one heavy job at a time, detached; after a dashboard package change, `npm ci` before restarting `indicagent-dashboard`.

## Starting a new session

Read this file, then `.planning/todos/PRIORITIES.md`, `ROADMAP.md`, and the design sections for your work. Message
the lead (ListAgents) before starting a lane. Use a detached worktree off origin/main when the shared checkout is
dirty. Never two backfills at once; kill by PID only; never edit a module a live fingerprinted run imports.

## Decisions waiting on the owner

Commands, checks, deadlines and recommendations for the owner-only items below: `docs/operations/owner-action-sheet.md`.

Rulings (checked 2026-11-28):
- Todo 547 (the S1-drift ruling on the reversal members and the S1-dependent set): moot for the deleted looks (ledger 2026-12-03b); the question returns only if a family is reopened on the rebuilt S1 vintage.
- Todo 558: the pre-rebuild feature candidate list is the owner's to change; silence keeps the lane owners' list.
- The 27 `compute_eligible_1d = false` names and the entity classes stay excluded from the E21 lift until the owner rules (ledger 2026-11-22; 2026-11-28a did not cover them). The lead first names the set: 33,886 instruments carry the flag (2026-11-28), so the ledger's 27 is a narrower list (action sheet 6.6).
- Todo 383 (send the GSD upstream feedback or close without sending; lead: close) and todo 509 (`shadow_registry`: lead keeps it until the first book freeze).
- Adopt or reword the 2026-12-05 amendment to the unified design's section 16, which still describes the pre-reset sequence (owner action sheet, section 13).
- CLAUDE.md: the lines in tension with the 2026-12-05 rulings, the vacuous frozen-verdict gate and the same-model review (owner action sheet, section 14).
- Veto windows open, no action unless vetoed: ledger 2026-11-23b (R-1, R-2) and 2026-11-25e (todo 675), plus every "owner veto reserved" entry.
- Todo 650 G0 (the Alpaca batched-ask probe, the first forward-feed step) needs an owner ruling (action sheet section 11; 3b is raising it).
- O1's revised done-criterion (the all-timeframe answer) and the draft O5 bridge await owner confirmation (action sheet section 12).
- The lead's charter rulings of 2026-12-05 (fundamentals stable-key dating is forward-only by default; a charter look stays inside the vintage_1 selection universe) get ledger entries after the owner confirms them in the lead's session.
- Todo 745 (the phase 188 forward-runner slice) is DEFERRED by the owner's 2026-12-05 goal ruling (edge-finding now; capital application is future state behind the OMS, PMS, an order arm and a portfolio management arm). O5 is withdrawn as a retired draft; the freeze-gated todos 650, 437, 536 and 644 return to P2; the path-to-first-frozen-book plan and ROADMAP's phase 188 lines read as future state. Action sheet sections 13 and 14 hold the section-16 amendment and the CLAUDE.md proposals, still awaiting the owner's word.

Physical or credential steps:
- Alert credentials: Alertmanager's receiver is a no-op, so the DIMM alerts reach nobody (action sheet section 3). Before the next unattended heavy run.
- Host cooling (ledger 2026-11-24b): clean the unit and fan path, add airflow over the DIMMs; the move from 4 to 8 workers waits on a full run under 85 C.

Settled and not owner items: the Massive lapse (todo 600, 2026-11-26), the early-year member shortfall (disclosed, ledger 2026-11-21), the E21 lift for price-derived 1d families (2026-11-22) and feature-vector families (2026-11-28a), the corpus rerun start (done). Concept-layer reset (todo 571) runs after the 186-26 rebuild and 584's batch.

## Open items that are not verdicts

- Dashboard v3.5 cockpit closed 2026-10-27; six pages served on :3000, Books is empty until phase 188.
- Midterm spec (committed 2026-10-01): forward window to 2027-05-03, result recorded by todo 483.
- Economic series (todo 480): backfilled FRED availability is assumed, not measured; todo 482 (ALFRED reload)
  is gated on phase 184 B8.
- Todo 248: the 186-26 rebuild is done (2026-12-01), so the HMM exclusion's precondition has lapsed; HMM columns are available to preregistration and stay out of every family until one names them.
- Todo 372: `Panel.sync_shift_null_p` finding 1 lacks independent review; finding 2 (`volume_z` detrending) untouched.
- N1 nonlinear combiner is structurally inconclusive; do not cite as pass or fail.
- Survivorship: every universe reads current state; phase 185 D0 bounds past verdicts.
- E17 battery records are VOID 2026-12-05 (owner: old frozen verdicts are no longer valid). The `failed` exit
  codes were the drivers' pre-registered verdict fails, and the runs completed, but the verdicts and certificates
  (`e17-battery-daily-v2`) are void with the frozen era; the refresh ruling queues the families behind fresh
  preregistrations on the new data with counters fresh.

## Delete-after list (disk housekeeping)

Everything under `data/` and `logs/` is git-ignored. Never delete `logs/research/snapshots` while it holds
snapshots, the step A and B evidence under `logs/research/`, `.venv`. The frozen determinism artifacts
`logs/phase179` and `logs/phase181` were deleted 2026-12-05 under the owner's void ruling (old frozen verdicts
are no longer valid); `repro_frozen` is unsatisfiable until re-baselined, so the Done-Coding SOP's repro gate is
vacuous until then. Worktrees (`git worktree list`) are per-session; remove one only when its branch is merged or
abandoned, and never a held one (the held list is in the Sessions bullet).

| Path | Delete when |
|---|---|
| `data/backups/185-38` | find its phase's retention rule first |

## Process pointers

- `.planning/todos/PRIORITIES.md` is the sole todo priority source; the research ledger is the sole verdict source.
- Methodology changes go through `docs/plans/methodology-change-ledger.md`.

## Key decisions (load-bearing)

- The HMM seed is APR `alpha.hmm.random_state` (initially 42): changing it invalidates every regime-derived output.
- Executable returns only, open to open: `panel.forward_returns` is the one target definition; new code never
  reads a target table.
- `ON CONFLICT` on partial indexes in TimescaleDB: column list plus WHERE clause, not `ON CONSTRAINT`.
- Provider history plane (phase 190): `HistoryProvider` protocol in `src/providers/base.py`, one fetcher with a
  provider registry, per-provider budgets from `infra.<provider>.*`; concrete provider leaves import only inside
  `src/providers/` (test_provider_leaf_boundary).

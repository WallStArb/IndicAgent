---
gsd_state_version: 1.0
milestone: v3.5
milestone_name: Unified Research Pipeline
status: in_progress
last_updated: "2026-12-12T00:00:00.000Z"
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

Counted looks so far: 1,624 on `vintage_1` (verified 2026-12-12: `research_run` holds 1,624 rows, the 1d sweep record of run 0380ad27, ledger 2026-12-03i and 2026-12-04a). The count restarted at zero on 2026-12-03 (ledger 2026-12-03b: `research_run` and `research_run_series` emptied, `alpha.research.budget_m` 30, vintage id `vintage_1` kept) before that record. The earlier families (daily residual, H-C seasonality E23, family 9 E26, family 10 E24) are ideas to reopen with their provenance named, not evidence. The order of families after the counted answer is `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` (the single order since 2026-12-05); the rules that bind them are in `docs/plans/2026-11-24-family-order-after-1d-corpus.md`. H-B (persistent) registers after the first sweep (ledger 2026-11-28a). Family 9's close member input (todo 653, P2) edits two runner statistic functions and rebinds both battery records in the same commit.

Queue (one heavy job at a time, detached, under the DIMM watchdog with the host thermal cap on and 8 stage workers):
- Build-ahead lanes (owner 2026-12-05, d4f194a28): 442, the combined-feature ridge book over every admitted daily feature, walk-forward and judged as one attempt (the owner's stated point of the system; unpaused as its home); 747, every family and book test reports by liquidity, size and idiosyncratic-volatility segment, the search steers toward the least efficient segments, the pooled statistic stays the test statistic; 748, daily and intraday clocks by default (5m, 15m, 60m, daily), a family found on an intraday clock registers on that clock and at the daily horizon from the intraday source, the 15m and 5m book certificates and the 5m-to-daily route live there, 1m is not loaded. All three build ahead on wip branches in pinned closures and land in the re-pin window after the scope-all stage's compute.
- Hypothesis generation (owner 2026-12-05, 6f30e7a79, "absolutely"): a standing program in two halves, the registered grammar (440, queue family 7; its registration inputs are 744) and the scouting ladder (603, steps 2 to 4), both build-ahead lanes landing in the same re-pin window; the first generated families run after the named families. A proposal is a hypothesis, never evidence: pre-registration and a ledger declaration precede its first real-data read.
- Host fault (ledger 2026-11-24b, 2026-11-24g): DIMM overheating on 2026-11-23 corrupted memory and killed the first family 10 runs; the data scan was clean. Standing rules: host thermal cap on (`indicagent-host-thermal-cap.service`), DIMM alerts loaded (`production/alertmanager-rules.yml`; no receiver delivers until the owner supplies credentials), 8 corpus-stage workers (raised 4 to 8 on 2026-12-05, APR version 3, under the owner's measured 85 C gate; the C5a first-hour watch governs; battery workers still 4 pending the stage's first-day p99), guarded launchers. Owner: clean or repaste, airflow.
- Lane A, counted-test path: voided. The four family 10 runs of 2026-11-25 and the StepM read over 16 series were deleted on 2026-12-03 with the other counted rows (ledger 2026-12-03b). Nothing is counted until the first IC sweep on the rebuilt corpus is recorded; new families register in the order of `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.
- Lane B, data integrity: todo 649 detector and timer live (installed 2026-11-26, daily 07:45Z; base rate measured over a month). Todo 600 (owner ruled 2026-11-26: the plan lapses, about 2026-12-10; settled, do not ask the owner): verify, mirror push and mirror verify done 2026-11-26; the 20-session tape slice done 2026-11-27; the final pass is done (37e093ca1: restat, verify, verify-etag, reference capture 20261202, tar, mirror verify, lapse numbers recorded). Still armed: 48's opportunistic passes on 12-08 (massive_lastpass_20261208) and 12-09 (statements capture), with 68's mirror-after-lastpass pull executing on their completion.
- Lane C, corpus rerun: the 1d stored compute and the first 1d IC measure are complete (run 0380ad27, hand-closed 2026-12-09; counted 1d record 1,624 looks, ledger 2026-12-03i). Earlier 1d runs are superseded; the recorder refuses a run whose measure has completed. The intraday rerun is the scope-all run now arming (see Now). Resume after a stop: `setsid -f bash scripts/ops/corpus_stage_launch.sh <run> <key prefix>`.
- Landed 2026-12-03: BOW `listing_end` (migration 647, last session 2026-11-27, acquired; ledger 2026-12-03a: a delisted name gets a listing end, not a wider hold); the reset of the counted looks (ledger 2026-12-03b, `research_run`, `research_run_series` and `feature_ic_scores` emptied through `scripts/ops/ops_reset_counted_looks.py`, 18a8e6e7d; archive `logs/archive/reset-2026-12-03/`, verified restore; the count restarts at zero, budget 30, vintage id `vintage_1` kept); the 702 replay launcher (f22a35184; the full intraday replay waits for the heavy slot, todo 723, and is not launched by a worker); the public site copy now explains the method and not the current count (c8eb91dc5); the counted-state docs rewrite (5e8a3785f).
- Now (lead, 2026-12-11 21:30Z): the scope-all pilot (run 95952bd9) is abandoned: its pin gate refused twice (stale verdicts 12-10, then 5m slot_coverage on 4,492 of 5,192 names, a real defect: the check judges the worst year over the whole raw 5m history and the 5m data has real holes; todo 770, `logs/lead/slot-coverage-scope-finding-1211.md`). Ruling `logs/lead/ruling-1d-first-1211.md`: the counted 1d run goes first at scope 1d, the intraday run follows its own 5m program. The scope-1d pre-check is clean (data gate pass, `d2_landed` 12,857 of 12,857 after migration 672, VNDA held; 670 and 672 on main and live, 48 held entries). The launcher waits for the 12-11 nightly capture; the frozen chain `logs/lead/seq-after-nightly-1212.armed.sh` runs capture, derivations, 1d member refresh, audit, then `corpus_pilot.sh --scope 1d 13a8247b3f76` (output `logs/lead/pilot-1d-1212.out`; the launcher's status is `logs/family10_run_status.txt`). Then: the first-hour thermal watch (92 C pause reverts workers to 4), `chain-battery-698`, `select_books`. Landed 2026-12-11: closures 718, 671, 600; todos 767 to 770 filed. Held behind the pin and slot K: 754 (migration 667), T9b (666, moves job keys), 442 plan 2, short interest (660), 753, 747 runner wiring, 730 call site; order in `logs/lead/post-window-order.md` and `logs/lead/slot-k-day-checklist.md`. Open: the intraday run must state whether counted 1d looks survive its stage_1d rewrite of `feature_vectors` before it launches.
- 2026-12-05 (61): short interest build-ahead (todo 736, queue family 1) is rehearsed and held: `wip/short-interest-pit`, migration 654 and `services/short_interest_writer.py`, load proof passed on the real captures (2,286,916 rows, 312 FINRA calendar dates from 96 captured schedule pages, no value change across four Massive captures). It applies in the B3 window as runbook block B3c. EDGAR FSDS (todo 735) is closed: the owner retired fundamentals and earnings-surprise as not core on 2026-12-05 (capture tool unmerged on `wip/735-edgar-fsds-capture` until cleanup, migration 655 not applied, no contact declared to the SEC). Family 1's preregistration draft: `docs/plans/2026-12-04-family1-short-interest-prereg-draft.md`.
- The counted 1d answer (runbook Part C, `logs/lead/prep-sweep-result-read.md`): record (done), IC measure, the 698 StepM battery at block 126 (16 to 20 h, attested at 4,000 sessions per ledger 2026-12-03f), then `select_books --battery`. The lead writes the ledger result entry, citing 2026-11-27a, 2026-11-28a and 2026-12-03i. `chain-battery-698` (re-armed 2026-12-04 03:24Z) takes the scope-all slot: after that run's IC measure completes under KEEP_HOLD, before its intraday records.
- Owner rulings 2026-12-02 (relayed by indicagent-66, ledger line waits for the lead's own session): no manual owner confirmations, so todo 671 item 8 is treated as satisfied by the 2026-11-28 ruling with the owner's veto reserved. Todo filing rule (6c18037d2, `tools/todo_churn.py`): unfrozen work under about an hour goes in the commit, frozen findings are checklist lines in the umbrella todo, numbers are never reassigned; November same-day close share 39%, target below 15% by 2026-12-31. Lanes: indicagent-61 runs the todo consolidation pass, indicagent-68 prepares the 702 replay launcher and reviews 61's batches, 61 reviews the launcher; lane changes go through lead indicagent-e2 only.
- Owner rulings 2026-11-28 (in the lead's session): ledger 2026-11-25c confirmed (regime-origin columns stay out of the IC sweep); ledger 2026-11-28a: the first IC sweep method (1d horizons 1, 5, 21, 63; each cell measured and mirrored; StepM over all attempts), the E21 lift extended to feature-vector families by materiality, persistent members drop to a recorded null if any battery part fails, H-B attested count 6. Also: OBJECTIVES.md active, claims and retro in the lead loop, spawned workers use bypassPermissions.
- Sessions: lead 3e; workers 8a (chain-scope-all and the battery) and 0f (cleanup and held-branch rebases); ef finished. Protected worktrees: `indicagent-wt-sweep` (the 1d recheck worktree; commit 7b66cfecd must stay reachable through the scope-all run's 3c), the corpus-run-0380ad27 worktree and 8a's live worktrees. Shared suite slot: one unit suite at a time, coordinated through `logs/lead/suites/summary.log` lines (never a self-matching pgrep), launched with setsid and never nohup.
- Owner rulings 2026-12-06 (relayed by indicagent-53, lead 1f accepted): the scope-all pin moves to DONE plus 3 days (about 2026-12-10 midday UTC; recomputed at the actual DONE) so the 69 refused columns (`_inadmissible`: 44 path dependent with 17, 12 builder pass-through with f4, 13 HMM) can be rewritten causally and land in the one 723 re-pin batch; a feature that is not a good idea is dropped, existing or new. The 13 HMM columns do not enter the sweep (ledger 2026-11-25c): the volatility HMM (`regime_volatility`, K=2) is a state conditioner for 747 (plan `docs/plans/2026-12-06-segment-disclosure-plan.md`, landed), the trend HMM is a volatility partition and its retirement waits for the owner (action sheet 19; todos 750 and 751); todo 752 holds the stale 187-08 certificate. 442 tasks 1 to 4 are on `wip/442-ridge-book` (task 4, the second certificate keyed by combiner kind, 3fe19920f; independent review done, pinned keys identical); task 5 (ledger line, smoke, the 208 core-hour run) is the lead's behind chain-scope-all. indicagent-3b has ended; 53 holds 747 and 442 tasks 4 and 5's drafts.
- Lane D, hygiene (idle workers, light): worktree dispositions; 656 tasks 3 to 5 land with 669 after the IC measure (task 3 starts a capped test container, task 4 reads production). Todo 654 waits for a planned window.

Timers (live since D5): heavy-slot probe every 5 min (publishes `logs/heavy_slot.state` for the launchers, timer deferral and the spawn gate's floor lookup; the standby it once fed was retired 2026-12-04), Alpaca nightly 04:40Z, derivation 05:20 and 05:45Z, audits 06:00Z, Yahoo dividends 06:30Z, split feed auditor 07:45Z; the ubuntu2 mirror pulls at 04:30Z (`/home/bg/mirror`, no `--delete`).

Massive (todo 600): lapse about 2026-12-10, ruled; the final pass is done (37e093ca1, 2026-12-02). No filings capture from Massive (EDGAR direct if ever needed). The Massive nightly leaf (`ops_massive_nightly`) stays off.

Operator steps (sudo) done 2026-11-28: the bar-writer, cross-asset, macro-compute, roll-batch and hmm-training units removed, wave targets reinstalled from the repo, the two auditor units installed as `User=bg` (todo 479), daemon-reload; user linger is on. Do not start `indicagent-service-auditor`: it restarts any inactive `_DAG_ORDER` unit, the dormant streaming daemons included, and reads a deleted table (todo 693; stopped and disabled).

Working rules (binding): while the tier load runs, the chain holds priority on the heavy slot and every other heavy job (captures, batteries, replays, build runs) waits for the nightly window or a chain gap; bounded-timeout runs may finish within their cap. A worker editing anything a timer or service runs (providers, the nightly, bar_derivation, D7, shared writers, the dashboard) works in a detached worktree off origin/main; nothing unpushed stays on shared main; every landing gets an independent review; measure a defect class and its base rate before naming a rule; judge tests by the summary line or exit code, never a tail; one heavy job at a time, detached; after a dashboard package change, `npm ci` before restarting `indicagent-dashboard`.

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
- RESOLVED 2026-12-05 (action sheet section 12): the owner set the goal as finding real edge through several strategies, capital application is future state, and O5 is withdrawn as a retired draft; O1's done-criterion is the all-timeframe answer.
- The lead's charter rulings of 2026-12-05 (fundamentals stable-key dating is forward-only by default; a charter look stays inside the vintage_1 selection universe) get ledger entries after the owner confirms them in the lead's session.
- Todo 745 (the phase 188 forward-runner slice) is DEFERRED by the owner's 2026-12-05 goal ruling (edge-finding now; capital application is future state behind the OMS, PMS, an order arm and a portfolio management arm). O5 is withdrawn as a retired draft; the freeze-gated todos 650, 437, 536 and 644 return to P2; the path-to-first-frozen-book plan and ROADMAP's phase 188 lines read as future state.
- Action sheet sections 13 and 14 are RESOLVED: 13 is superseded by todo 749's design rewrite, LANDED as ebdd5d531 (the design states current truth; the lead's read and 68's downstream review both passed; follow-ups: the archive-end clause and citing section 16 when the refresh todos queue), and 14 is applied as CLAUDE.md 5.64.7 (5589a878f; rule 1 refined to a determinism proof with the frozen replay vacuous until todo 746, rule 2 unchanged, the single-vendor situation temporary).

Physical or credential steps:
- Alert credentials: CLOSED, declined by design (owner 2026-12-05: "nothing receives telegram, its just me and i check claude code cli frequently"). The channel is the sessions' status lines and the lead's summaries; the DIMM alerts stay loaded and the Alertmanager receiver stays a no-op.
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

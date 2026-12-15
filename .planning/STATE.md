---
gsd_state_version: 1.0
milestone: v3.5
milestone_name: Unified Research Pipeline
status: in_progress
last_updated: "2026-12-14T00:00:00.000Z"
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
- Research record: `docs/research/construction-verdict-ledger.md` (frozen 2026-10-28; later attempts are in `research_run`); check both before recommending a candidate.
- Owner rule (2026-10-30, 2026-11-04): no real-data hypothesis test and no corpus compute until the data gate passes.

## Handoff (standing lead; the loop is in CLAUDE.md)

Goal (owner 2026-12-03): the counted answer at every timeframe as soon as possible; the 1d answer is the first step. Pick every assignment by whether it shortens that path. The clean-data rule (E21) holds: no real-data hypothesis test and no corpus compute until the data gate passes.

Position:
- Data: the Massive archive is loaded raw. Canonical is Massive to the pinned seam 2026-11-16 (`config/bars/massive_archive_end.json`), then Alpaca; no IBKR; 1m and 4h are not canonical. The step 7 rebuild, D5 timers and Part F are done.
- 5m pin data fixes (2026-12-13, owner agreement relayed, todo 770): read-only prep now; data writes after the 746 replays and slot K.
- Universe: stage 2 membership is 1,042,561 rows over 12,857 symbols (`universe_membership`, verified 2026-12-12). Years 2003 to 2006 and 2009 stay under the 2,950 member floor and are disclosed, not chased.
- Pin gate: `d2_landed` passes for all 12,857 members, with held verdicts pinned in `infra.corpus_rerun.d2_landed.held_verdicts` (migrations 670, 672 and 674 on main).
- Counted looks: 1,624 on `vintage_1` (`research_run`, verified 2026-12-12; the 1d sweep record of run 0380ad27, ledger 2026-12-03i). The count restarted at zero on 2026-12-03 (ledger 2026-12-03b; `alpha.research.budget_m` 30). Earlier families (daily residual, H-C seasonality, family 9, family 10) are ideas to reopen with provenance, not evidence. Order of families after the counted answer: `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`.
- Rulings in force: Massive is the yardstick (an incumbent-defect call needs a third witness); survivorship is measured and disclosed, never a gate; extended hours are raw only; low-value names get no more effort; materiality gates data defects (CLAUDE.md).

Now (the 1d counted answer; mechanics in `docs/foundation/corpus-run-lifecycle.md` and
`docs/foundation/counted-answer-runbook.md`; this block holds only the state):

- The 1d record of run `8432096a-08f9-45b7-8679-8b644afd5e53` is replaced by a re-record on split-fixed data (ledger
  2026-12-14c): canonical 1d carried vendor splits with no `corporate_action` record (todo 781). `select_books` has not
  run on it.
- The StepM null battery fails at block 126, at fwer 0.05 (ledger 2026-12-14a) and at 0.04 (2026-12-15a, two cells).
  No record attests a selection, so the counted 1d read waits on an owner ruling: a diagnostic, a fix (studentization
  modes `draw_overlap[_kappa]`, on main, default unchanged) and one new battery. 679 is not written.
- Landed for the re-record: slot K (d5e6c087c), the 439 date bound, 781 split records (migration 680, 1d re-derived),
  the dividend split basis fix, the volume floor (migration 682, 124 names re-derived), 754 (681 applied; the 1,896 old looks archived and deleted) and the
  `select_books` count and last-session refusals. The 1d data gate passes (13 names without a proven start, disclosed).
- Before the pin, after the battery: the member 1d verdict refresh (about 1 h 50), the
  superseded units of run 8432096a, the n_looks ledger entry (reviewed), then the pilot. Command list:
  `logs/lead/rerecord-preflight-1214.md` (its rebuild key prefix is stale: measure on the pushed head).
- The re-record launches without `--select`; `select_books` is read by hand once the stored series pass the 2026-12-14d
  checks.
- Not closed: run 95952bd9 (the abandoned scope-all pilot, still `started` in `corpus_run`); close it with
  `services.corpus_rerun --close` when no corpus writer runs, then remove its worktree.

Queue (held behind the re-record; order in `logs/lead/post-window-order.md`):
1. 753 (migration 663, `wip/753-grid-budget`, only inside the hold when no derivation runs): no key move.
2. 747 runner wiring (`wip/747-wiring-1214`, state axis blocked by B1g) and 603 ladder design: no key move.
3. 442 ridge book (power-study driver on main): `ridge_multi` battery (23 to 63 h) and 669 Part C (about 34 h) after the re-record's `stage_1d`
   rebuild; readiness and rulings in `logs/lead/442-readiness-1214.md`.
4. `ic_measure` under the slot K key triple and battery re-records.
5. Intraday run (todo 770, `wip/770-lane2`): November 5m fill, `listing_end` migration, thin-trading rule, 32-name Massive 5m load. Todo 786 (5m still steps at the 781 splits and the floored
   rows) precedes its pin. Counted 1d looks survive it (todo 770, 2026-12-13); it launches with `--horizon 2026-12-01`, after the 771 recheck and the slot K replays. Todo 584 gates it; 748 sets its clocks.
6. After the 1d record: todo 571, 669 and 656 items, 670 full run (needs a full-width RSS smoke and a ledger line), 746 Arm 1 retargeted to this run's records, then hygiene (worktrees and `wip/` branches of finished lanes, never an active one).

Build-ahead lanes land in slot K or after it, never inside a run's hold (owner 2026-12-05): 442 (combined-feature ridge book), 747 (segment disclosure), 748 (daily and intraday clocks), 440 and 603 (hypothesis generation). A proposal is a hypothesis, never evidence: pre-registration and a ledger declaration precede its first real-data read.

Timers: the heavy-slot probe every 5 min (publishes `logs/heavy_slot.state`), Alpaca nightly 04:40Z, derivation 05:20 and 05:45Z, bar audit 06:00Z and again 10, 14, 18 and 22Z, regime coverage auditor 06:00Z, Yahoo dividends 06:30Z, split feed auditor 07:45Z; the ubuntu2 mirror pulls at 04:30Z (no `--delete`). The Massive nightly leaf (`ops_massive_nightly`) stays uninstalled.

Service auditor: `services/service_auditor.py` reports health only and restarts nothing (todo 693); restarts belong to each unit's systemd `Restart=` policy.

Working rules (binding): while a run holds the heavy slot every other heavy job waits for a gap; a worker editing anything a timer or service runs works in a detached worktree off origin/main and pushes only `wip/*`; nothing unpushed stays on shared main; every landing gets an independent review; judge tests by the summary line or exit code; one unit suite at a time, logged in `logs/lead/suites/summary.log`; after a dashboard package change, `npm ci` before restarting `indicagent-dashboard`.

## Starting a new session

Read this file, then `.planning/todos/PRIORITIES.md`, `ROADMAP.md`, and the design sections for your work. Message
the lead (ListAgents) before starting a lane. Use a detached worktree off origin/main when the shared checkout is
dirty. Never two backfills at once; kill by PID only; never edit a module an active fingerprinted run imports.

## Decisions waiting on the owner

Commands, checks, deadlines and recommendations for the owner-only items below: `docs/operations/owner-action-sheet.md`.

Rulings:
- Todo 601 (holds the closed todo 558): the pre-rebuild feature candidate list is the owner's to change; silence keeps the lane owners' list.
- The 27 `compute_eligible_1d = false` names and the entity classes stay excluded from the E21 lift until the owner rules (ledger 2026-11-22; 2026-11-28a did not cover them). The lead first names the set: 33,886 instruments carry the flag (2026-11-28), so the ledger's 27 is a narrower list (action sheet 6.6).
- Todo 509 (`shadow_registry`: lead keeps it until the first book freeze).
- Veto windows open, no action unless vetoed: ledger 2026-11-23b (R-1, R-2) and 2026-11-25e (todo 675), plus every "owner veto reserved" entry.
- Todo 650 G0 (the Alpaca batched-ask probe, the first forward-feed step) needs an owner ruling (action sheet section 11; 3b is raising it).
- The lead's charter rulings of 2026-12-05 (fundamentals stable-key dating is forward-only by default; a charter look stays inside the vintage_1 selection universe) get ledger entries after the owner confirms them in the lead's session.
- Todo 745 (the phase 188 forward-runner slice) is DEFERRED by the owner's 2026-12-05 goal ruling (edge-finding now; capital application is future state behind the OMS, PMS, an order arm and a portfolio management arm). O5 is withdrawn as a retired draft; the freeze-gated todos 650, 437, 536 and 644 return to P2; the path-to-first-frozen-book plan and ROADMAP's phase 188 lines read as future state.

Physical or credential steps:
- Host cooling (ledger 2026-11-24b): clean the unit and fan path, add airflow over the DIMMs. No alert receiver exists by owner decision (2026-12-05); the DIMM alerts stay loaded and the channel is the sessions' status lines.

## Open items that are not verdicts

- Midterm spec (committed 2026-10-01): forward window to 2027-05-03, result recorded by todo 483.
- Economic series (todo 480): backfilled FRED availability is assumed, not measured; todo 482 (ALFRED reload)
  is gated on phase 184 B8.
- Todo 248: the 186-26 rebuild is done (2026-12-01), so the HMM exclusion's precondition has lapsed; HMM columns are available to preregistration and stay out of every family until one names them.
- Not citable as pass or fail: the N1 nonlinear combiner (structurally inconclusive) and every E17 battery record and certificate before 2026-12-05 (voided by the owner).
- Survivorship: every universe reads current state; phase 185 D0 bounds past verdicts.

## Delete-after list (disk housekeeping)

Everything under `data/` and `logs/` is git-ignored. Never delete `logs/research/snapshots` while it holds
snapshots, the step A and B evidence under `logs/research/`, `.venv`. The determinism replay is vacuous (CLAUDE.md, "Determinism proof"). Worktrees (`git worktree list`) are per-session; remove one only when its branch is merged or
abandoned, and never a locked one.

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

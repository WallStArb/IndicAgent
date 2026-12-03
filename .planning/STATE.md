---
gsd_state_version: 1.0
milestone: v3.5
milestone_name: Unified Research Pipeline
status: in_progress
last_updated: "2026-12-01T14:55:00.000Z"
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
- Research record: `docs/research/construction-verdict-ledger.md`; check it before recommending a candidate.
- Owner rule (2026-10-30, 2026-11-04): no real-data hypothesis test and no corpus compute until the data gate passes.

## Handoff (standing lead; the loop is in CLAUDE.md)

Goal (owner 2026-11-15): get the compute universe data optimal so the feature and IC work can start; pick every assignment by whether it shortens that path. The clean-data rule (E21) holds: no real-data hypothesis test and no corpus compute until the data gate passes.

Position:
- Data layer: the Massive archive (2003-09-10 to 2026-11-18, 82 GB, `--verify` and `--verify-etag` exit 0, a second copy on ubuntu2, no off-site copy by owner decision) is loaded raw. Canonical is Massive to the pinned seam 2026-11-16 (`config/bars/massive_archive_end.json`), then Alpaca; no IBKR (code, units and raw from 2003-09-10 deleted, the 672,245 earlier rows stay, ledger E22); 1m and 4h are not canonical. The Massive step 7 canonical rebuild, D5 timers and Part F are done ("step 7" below means the stage 2 membership rebuild and re-pin).
- Rulings in force: Massive is the yardstick (an incumbent-defect call needs a third witness); survivorship is measured and disclosed, never a gate; extended hours are raw only; low-value names (owner 2026-11-15) get no more effort.
- Stage 2 universe (todo 609, s0 to s8 done): the s5 rebuild and re-pin are done (membership 1,042,561 rows over 12,857 securities; `CLOSED_LIST_CANDIDATES_SHA256` af96da67, `22be5378a`); the data gate at scope 1d passes. Corpus runs are in Lane C below. Todo 648 (`security_type` table, writer, membership wiring) is on main. Years 2003 to 2006 and 2009 stay under the 2,950 member floor and are disclosed, not chased. Both amendments (2026-11-21 and 2026-11-21b, placement rule P1) are adopted (owner veto reserved).
- Dividends (todo 651, closed): Massive is a third dividend coverage source (rule `massive-dividend-coverage-v1`, migration 608), loaded and read by the research snapshot. Measured on the first counted panel: `div_covered` covers 59.7% of member cells (was 23.1% with Yahoo alone), 6,700 of 12,245 names; 5,292 member names stay uncovered (all dead: 5,192 with no events at all, 96 whose coverage misses their member days, 4 with gap rows only); ledger 2026-11-21d (`74bb4ffd0`).
- Pin gate: `d2_landed` passes for all 12,857 members with pinned holds in `infra.corpus_rerun.d2_landed.held_verdicts` (ledger 2026-11-21e, 2026-11-21f, 2026-11-24k); the member verdicts were refreshed 2026-11-28 06:58Z.
- Splits and the A3 sweep: todo 646 landed 3,026 Massive reference rows plus 140 reverse splits, with corrections; the member history audit is clean (0 findings, proven starts written for 11,163 inactive members). The strict sweep is gated by materiality (owner 2026-11-20, CLAUDE.md): split-shaped or wrong-scale breaks in the name-years the compute reads (C for 1d, B for 5m); the rest is disclosed with class counts. Lane A2 landed 31 market split rows, 17 dispositions and two bad bars; the disclosure and the open lists are in todo 629.
- E17 batteries: the statistic memory fix landed (todo 638). Amendment A4 (2026-11-21c) dropped M3 from the daily residual family; the reduced family passed pooled on seed bases 7,000,000 and 8,000,000 and the record `research/battery_passes/daily_residual_2026-11-21.json` is bound (H-C seasonality rebound at the same commit). Both daily residual specs have run (nine charged vintage_1 looks including three killed attempt rows; ledger 2026-11-22b and 2026-11-22c); `reversal_21` is the only member with a small raw p (0.001 h5, 0.0002 core), before StepM. The phrase "reversal_21 pooled replication" is retired (ledger 2026-11-23b): R-1 is a non-gating, non-independent sub-period disclosure of the two recorded runs (charges no look) and R-2 is the forward confirmation at book freeze; owner veto reserved.

Counted families so far: the daily residual family, H-C seasonality (E23), family 9 (E26) and family 10 (E24), all recorded with their StepM read (ledger 2026-11-25b). The order after the 1d corpus is `docs/plans/2026-11-24-family-order-after-1d-corpus.md`; H-B (persistent) registers only after todo 547 is ruled (ledger 2026-11-28a). Family 9's close member input (todo 653, P2) edits two runner statistic functions and rebinds both battery records in the same commit.

Queue (one heavy job at a time, detached, under the DIMM watchdog with the host thermal cap on and 4 workers):
- Host fault (ledger 2026-11-24b, 2026-11-24g): DIMM overheating on 2026-11-23 corrupted memory and killed the first family 10 runs; the data scan was clean. Standing rules: host thermal cap on (`indicagent-host-thermal-cap.service`), DIMM alerts loaded (`production/alertmanager-rules.yml`; no receiver delivers until the owner supplies credentials), 4 workers, guarded launchers. Owner: clean or repaste, airflow.
- Lane A, counted-test path: done. The four family 10 counted runs completed on 2026-11-25 (07d6dfc3, 38229ce1, 11f2076f, 881528b6) and the StepM read over 16 series is recorded (ledger 2026-11-25b: `reversal_21` twice and `volume_shock_1_50` primary selected). Nothing further is counted until the corpus rerun lands and a new family is registered (order in `docs/plans/2026-11-24-family-order-after-1d-corpus.md`).
- Lane B, data integrity: todo 649 detector and timer live (installed 2026-11-26, daily 07:45Z; base rate measured over a month). Todo 600 (owner ruled 2026-11-26: the plan lapses, about 2026-12-10; settled, do not ask the owner): verify, mirror push and mirror verify done 2026-11-26; the 20-session tape slice done 2026-11-27 (327.2 GB, 0 missing, clean rerun exit 0). Left for the lead: the final pass on the day the 2026-11-30 month-end list is served (2026-12-01 or 12-02), order in `docs/operations/massive-final-capture.md`.
- Lane C, corpus rerun, state: run dcb7caa4-b1d0-4736-be54-197c9e521dce (scope 1d, code key 487f4ab434df) owns the stored 1d compute: `stage_1d` 515 units, 24,417,050 rows, 11,887 names (peak 1.77 GiB, floor `infra.run_guarded.mem_floor_gib.stage_1d` = 24). Its `feature_complete` screen failed on 523 cells, ruled and disclosed in ledger 2026-11-27c (none moves a counted test; the kernel `zero_is_state` declarations landed with the re-pin batch). The first 1d IC measure ran on successor run 903dd334 (adopted all 515 units; 5 h 9 min; peak 32.4 GiB, so `mem_floor_gib.ic_measure` = 34) and is complete: the recorder refuses a run whose measure has completed, so 903dd334 and be3a2921 can no longer be swept. Runs 04db3930 and 0e020c5a stay as evidence until released; earlier runs are superseded. Resume after a stop: `setsid -f bash scripts/ops/corpus_stage_launch.sh <run> <key prefix>`.
- Landed on main since the measure (CI green at 5fa873da4): 656 (5960920bd, the disposable test cluster), 669 (99a1b527c; migration 624 applied; its battery Parts A, B, C stay open behind the owner's confirmation of draft 2026-11-27b), the re-pin batch with 710 (e0055dd4b, `rebuild_code_key` 24513ef6740e, migrations 634 and 636 applied, ledger 2026-11-30a), 708 and 702 (e1cb4c7c1; 708 moves the ic_measure job keys), 717, 714, 705 (820f49937), 719 (migration 639: recorder floor `ic_sweep_recorder` = 34, `ic_sweep` stays 24 for the StepM modes), 718 (the pilot keeps the run's hold on every exit), 713 (`hold_continuity_gate`: the measure and the recorder modes judge an unbroken hold since the run's pin gate, not wall-clock freshness, so a held window may span session closes and a lapse means start a new run), 709 (progress logging in `open_tf`, the panel build and the recorder pass). 702's code is proven on the 1d half (four stored D7 windows, 0 differences, 2026-12-01; todo 702 holds the result and the owed full intraday replay). Built, reviewed and suite-green, landing after the supersede starts because they edit the supersede's launch path: 720, 721, the re-pin close-out (wip/closeout-repin) and the 702 harness fixes (wip/702-harness). 715 (wip/715 7bc6cb7f5; the finer source onto IntradayAxis) is built and held until after the new run's IC measure, because snapshot.py is under the recorder freeze.
- Next, in order: (1) done: the supersede of dcb7caa4's 515 units (exit 0 2026-12-01 05:03Z), the 670 check, D7 and the member verdict refresh (14:06Z). (2) Run 3b16402a stalled at the pilot (G1 to G3; its pin f299ec8759d5 lacked the column screen fix 2d30e83ca; its 63 pilot units were superseded 2026-12-02 12:15Z). Run 3796f2ab-ab69-47e2-becc-8a6bc19c220a (launched 2026-12-02 12:28Z, pin e5ccab88dbe2, key 24513ef6740e; migration 644 holds BIL, SHV and PCVX unexplained_seam, ledger 2026-12-02a) ran its pilot clean but was abandoned and released about 21:25Z: the stage was never launched (my pgrep self-match hung the auto-launcher) and the 30 h member-verdict window lapsed at 20:06Z. Recovery: the unattended chain logs/lead/chain-2026-12-03.sh (armed 21:33Z, output chain-2026-12-03.out) waits for the 04:40Z nightly and the daily derivation, quiesces, refreshes the member verdicts (about 1.8 h), supersedes 3796f2ab, relaunches the pilot (about 1.6 h) and the stage (about 5.7 h, ends near 15:00Z); the stage launcher now refuses past the verdict deadline (a01a0ca72) and todo 675 is landed (7665b172f); a repo test fails on self-matching pgrep (76b81d2dc). The rp5b stack (703, 682, 550, 472, 680, 475) and 715 stay held until the counted sweep ends (todo 723). Inside its hold: the 25-name recorder check (timed), dry run A (all horizons; est. 4 to 7 h, the panel build is about 17 min since 701), todo 671 item 8 (the filled ledger entry 2026-11-27a) is satisfied by the owner's 2026-11-28 ruling, relayed 2026-12-02 through indicagent-66 (no manual confirmation, veto reserved; the ledger line waits for the owner to confirm in the lead's own session), the horizon-1 volume pilot, the record of horizons 5, 21 and 63, then the IC measure. The record's per-block (spec_hash, series_digest) pairs must equal A's block for block (no dry run B); a mismatch stops the line, supersedes the rows and is disclosed. Dry run A and the record run at one recorder commit: the recorder files (`services/ic_sweep_recorder.py`, `ic_measure.py`, `targets.py`, `label_inputs.py`) stay frozen from A to the record's end. Launch dry run A without `PGOPTIONS='-c idle_session_timeout=0'`: its completing is todo 704's proof (903dd334 was launched with it). (3) After the record: the 698 StepM battery at block 126 (16 to 20 h at 4 workers; `logs/lead/prep-698-battery.md`), then 669's smoke and Parts A and B (Part C only if both pass); the 702 full intraday replay runs beside the battery after todo 721. The 600 Massive final pass (2026-12-01 or 12-02) is downloads, not a heavy slot.
- Owner rulings 2026-12-02 (relayed by indicagent-66, ledger line waits for the lead's own session): no manual owner confirmations, so todo 671 item 8 is treated as satisfied by the 2026-11-28 ruling with the owner's veto reserved. Todo filing rule (6c18037d2, `tools/todo_churn.py`): unfrozen work under about an hour goes in the commit, frozen findings are checklist lines in the umbrella todo, numbers are never reassigned; November same-day close share 39%, target below 15% by 2026-12-31. Lanes: indicagent-61 runs the todo consolidation pass, indicagent-68 prepares the 702 replay launcher and reviews 61's batches, 61 reviews the launcher; lane changes go through lead indicagent-e2 only.
- Owner rulings 2026-11-28 (in the lead's session): ledger 2026-11-25c confirmed (regime-origin columns stay out of the IC sweep); ledger 2026-11-28a: the first IC sweep method (1d horizons 1, 5, 21, 63; each cell measured and mirrored; StepM over all attempts), the E21 lift extended to feature-vector families by materiality, persistent members drop to a recorded null if any battery part fails, H-B attested count 6. Also: OBJECTIVES.md active, claims and retro in the lead loop, spawned workers use bypassPermissions.
- Sessions: indicagent-e6 is lead and lands everything; indicagent-21: 720 and the 670 waiter; indicagent-7a: 721, the supersede waiter and the new-run prep; indicagent-cb: the 702 replay harness fixes and the re-pin close-out. Shared suite slot: one unit suite at a time, coordinated through `logs/lead/suites/summary.log` lines (never a self-matching pgrep), launched with setsid and never nohup.
- Lane D, hygiene (idle workers, light): worktree dispositions; 656 tasks 3 to 5 land with 669 after the IC measure (task 3 starts a capped test container, task 4 reads production). Todo 654 waits for a planned window.

Timers (live since D5): standby probe every 5 min, Alpaca nightly 04:40Z, derivation 05:20 and 05:45Z, audits 06:00Z, Yahoo dividends 06:30Z, split feed auditor 07:45Z; the ubuntu2 mirror pulls at 04:30Z (`/home/bg/mirror`, no `--delete`).

Massive (todo 600): lapse about 2026-12-10, ruled; the final pass is 2026-12-01 or 12-02 (above). No filings capture from Massive (EDGAR direct if ever needed). The Massive nightly leaf (`ops_massive_nightly`) stays off.

Operator steps (sudo) done 2026-11-28: the bar-writer, cross-asset, macro-compute, roll-batch and hmm-training units removed, wave targets reinstalled from the repo, the two auditor units installed as `User=bg` (todo 479), daemon-reload; user linger is on. Do not start `indicagent-service-auditor`: it restarts any inactive `_DAG_ORDER` unit, the dormant streaming daemons included, and reads a deleted table (todo 693; stopped and disabled).

Working rules (binding): a worker editing anything a timer or service runs (providers, the nightly, bar_derivation, D7, shared writers, the dashboard) works in a detached worktree off origin/main; nothing unpushed stays on shared main; every landing gets an independent review; measure a defect class and its base rate before naming a rule; judge tests by the summary line or exit code, never a tail; one heavy job at a time, detached; after a dashboard package change, `npm ci` before restarting `indicagent-dashboard`.

## Starting a new session

Read this file, then `.planning/todos/PRIORITIES.md`, `ROADMAP.md`, and the design sections for your work. Message
the lead (ListAgents) before starting a lane. Use a detached worktree off origin/main when the shared checkout is
dirty. Never two backfills at once; kill by PID only; never edit a module a live fingerprinted run imports.

## Decisions waiting on the owner

Commands, checks, deadlines and recommendations for the owner-only items below: `docs/operations/owner-action-sheet.md`.

Rulings (checked 2026-11-28):
- Todo 547: certify the reversal members and book now, or hold the S1-dependent set (the daily residual family and family 10 both read S1 vintage_1). Must be ruled before H-B registers (ledger 2026-11-28a). Lead recommendation: hold (option b, 2026-10-31) until the rebuilt S1 vintage and a fresh preregistration.
- Todo 558: the pre-rebuild feature candidate list is the owner's to change; silence keeps the lane owners' list.
- The 27 `compute_eligible_1d = false` names and the entity classes stay excluded from the E21 lift until the owner rules (ledger 2026-11-22; 2026-11-28a did not cover them). The lead first names the set: 33,886 instruments carry the flag (2026-11-28), so the ledger's 27 is a narrower list (action sheet 6.6).
- Todo 383 (send the GSD upstream feedback or close without sending; lead: close) and todo 509 (`shadow_registry`: lead keeps it until the first book freeze).
- Veto windows open, no action unless vetoed: ledger 2026-11-23b (R-1, R-2) and 2026-11-25e (todo 675), plus every "owner veto reserved" entry.

Physical or credential steps:
- Alert credentials: Alertmanager's receiver is a no-op, so the DIMM alerts reach nobody (action sheet section 3). Before the next unattended heavy run.
- Host cooling (ledger 2026-11-24b): clean the unit and fan path, add airflow over the DIMMs; the move from 4 to 8 workers waits on a full run under 85 C.

Settled and not owner items: the Massive lapse (todo 600, 2026-11-26), the early-year member shortfall (disclosed, ledger 2026-11-21), the E21 lift for price-derived 1d families (2026-11-22) and feature-vector families (2026-11-28a), the corpus rerun start (done). Concept-layer reset (todo 571) runs after the 186-26 rebuild and 584's batch.

## Open items that are not verdicts

- Dashboard v3.5 cockpit closed 2026-10-27; six pages served on :3000, Books is empty until phase 188.
- Midterm spec (committed 2026-10-01): forward window to 2027-05-03, result recorded by todo 483.
- Economic series (todo 480): backfilled FRED availability is assumed, not measured; todo 482 (ALFRED reload)
  is gated on phase 184 B8.
- Todo 248: HMM columns carry the todo 451 mask and stay out of every family until the 186-26 rebuild.
- Todo 372: `Panel.sync_shift_null_p` finding 1 lacks independent review; finding 2 (`volume_z` detrending) untouched.
- N1 nonlinear combiner is structurally inconclusive; do not cite as pass or fail.
- Survivorship: every universe reads current state; phase 185 D0 bounds past verdicts.
- E17 battery units show `failed` because the drivers exit non-zero on a pre-registered verdict fail; the runs
  completed and the verdicts are the record (canonical: `e17-battery-daily-v2`). Do not rerun seeds for a pass.

## Delete-after list (disk housekeeping)

Everything under `data/` and `logs/` is git-ignored. Never delete `logs/phase181`, `logs/phase179` (`repro_frozen`
replays frozen verdicts from them), `logs/research/snapshots`, the step A and B evidence under `logs/research/`,
`.venv`. Worktrees (`git worktree list`) are per-session; remove one only when its branch is merged or abandoned.

| Path | Delete when |
|---|---|
| `data/backups/185-38` | find its phase's retention rule first |

## Process pointers

- `.planning/todos/PRIORITIES.md` is the sole todo priority source; the research ledger is the sole verdict source.
- Methodology changes go through `docs/plans/methodology-change-ledger.md`.

## Key decisions (load-bearing)

- `HMM_RANDOM_STATE = 42`: changing it invalidates every regime-derived output.
- Executable returns only, open to open: `panel.forward_returns` is the one target definition; new code never
  reads a target table.
- `ON CONFLICT` on partial indexes in TimescaleDB: column list plus WHERE clause, not `ON CONSTRAINT`.
- Provider history plane (phase 190): `HistoryProvider` protocol in `src/providers/base.py`, one fetcher with a
  provider registry, per-provider budgets from `infra.<provider>.*`; concrete provider leaves import only inside
  `src/providers/` (test_provider_leaf_boundary).
- Corpus pipeline: `--compute-only` silently skips every symbol if `backfill_status` is empty; seed it first
  (query in `.planning/milestones/v3.4-STATE.md`, "Corpus Pipeline Gotcha").

---
gsd_state_version: 1.0
milestone: v3.5
milestone_name: Unified Research Pipeline
status: in_progress
last_updated: "2026-11-28T13:00:00.000Z"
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
- Lane C, corpus rerun: run dcb7caa4-b1d0-4736-be54-197c9e521dce (scope 1d, code key 487f4ab434df, commit 86161748e) is the compute record: pilot passed G1 to G6, `stage_1d` completed 2026-11-27 (515 units, 24,417,050 rows, 11,887 names, peak 1.77 GiB, stage floor `infra.run_guarded.mem_floor_gib.stage_1d` = 24, migration 622); `feature_complete` failed the column screen on 523 cells, which ledger 2026-11-27c rules and discloses (none a bar defect or compute bug that can move a counted test; kernel `zero_is_state` declarations land at the next re-pin). Runs 04db3930 and 0e020c5a stay as evidence until released; a4f6ad40, 252928d9, e8f95b33, eca9e854 and f9f69166 are superseded. Resume after a stop: `setsid -f bash scripts/ops/corpus_stage_launch.sh <run> <key prefix>`. After `feature_complete`: the 1d IC measure (width 16, `ic_tfs` 1d only, todo 471) under the method of ledger 2026-11-28a. Todo 669 (persistent h5 route, migration 624 influence series, stepm_persistent and its 20-cell attestation) is unpushed at 65d9b9a07 in /home/bg/dev/indicagent-wt-669 and the 656 task 3 harness at b1f0629ea in /home/bg/dev/indicagent-wt-656; both land after the IC measure (steps in that worktree's docs/research/handoff-669-656-landing-2026-11-27.md; its four owner rulings were given in ledger 2026-11-28a).
- Lane C (lead indicagent-ea since 3d ended about 19:40Z; written 2026-11-29 09:40Z by 3d): run be3a2921-1523-49da-9970-cbf1a688d9d7, created 22:08Z at 907303195 (code key 487f4ab434df; APR horizons 1d 1, 5, 21, 63, version 3; StepM block 126, ledger 2026-11-28b). Its pilot passed at 23:05Z on timing inherited from dcb7caa4 (d239de3d7, disclosed in measured), stage_1d adopted all 515 units, and feature_complete completed 23:55:59Z; the six blocking timers stay held until the IC measure releases them. Running: IC sweep recorder dry run A, relaunched 2026-11-29 14:40Z with PGOPTIONS='-c idle_session_timeout=0' (report logs/ic_sweep_dry_a_2026-11-29.json, expected about 23:15Z). The first A (PID 897188, launched 23:58Z) FAILED at 09:45:53Z with IdleSessionTimeout and wrote no report: open_tf's psycopg read_conn sat idle through the 8.5 h panel build (todo 701's lineage read) past the database's 60 min idle_session_timeout (migration 078). The slot then sat empty until 14:40Z because the lead session was at its usage cap. The IC measure launches with the same PGOPTIONS; the durable fix (reopen read_conn after the panel build) is todo 704 and rides the re-pin batch. Dry run B is DROPPED (lead 3d, 2026-11-29 08:15Z; chain parent killed): it repeated A's 8.5 h only to prove determinism, so instead the real recording run's per-block (spec_hash, series_digest) pairs must equal A's report block for block, and its attempt count must equal A's (check by 91's review). The recorder has no --expect-report flag (adding one is a closure edit), so the comparison runs after the rows are written; a mismatch is a nondeterminism finding that stops the line, supersedes the rows and is disclosed. Count matching alone would prove only the number of attempts. Next, in order (draft `docs/research/draft-ledger-2026-11-27a-first-ic-sweep.md`): fill the count from A, correct the draft's 670 line (block 126, horizons 1, 5, 21, 63) and record the dropped B, then append 2026-11-27a (no owner look, 2026-11-28a); record the horizon-1 volume pilot block; the IC measure's 25-name RSS check and floor; `ic_measure_launch.sh` (refuses starts 01:00 to 05:00Z). After the IC measure, in order (the full verified sequence with commands, migrations 624/634/636/638, code-key moves and repro_frozen needs is logs/lead/landing-runbook-after-ic-measure.md, de 2026-11-30, untracked; nothing moving ic_measure job keys reaches the shared checkout while the measure is running or resumable; 624 only with no sweep or measure writing; prep notes logs/lead/prep-656-669-2026-11-29.md): land 656 from origin/wip/656-prep-r3 e738bce6f (rebased on 0f8249915, tree equal to a clean merge of wip/656-rebased, unit suite exit 0; owed: container check (a) to (e), gate.py, push; keep the 5442 test container up for 669's gate), then 669 from origin/wip/669-prep-r3 17683fde5 (20 commits, no conflicts, migration 624 still free, unit suite exit 0, clean over 656 and the batch; independently reviewed by 91 2026-11-29; ledger 2026-11-28c appended, 9063088e4, owner confirmed with seed base 0; owed: lint_env_check, repro_frozen bit-identical, apply 624, gate.py, push in one breath), then the re-pin batch (wt-repin2 250119483, key 150d22633f3c; migrations 634 then 636 after the measure; 635 is already live), then the StepM batteries at block 126 (todo 698 item 4, seed base 0). dcb7caa4 stays as the owner of the adopted rows.
- 2026-11-30 12:10Z (lead e6): the IC measure on 903dd334 is alive (4 h 56 m; 3 units done: the dry preflight's two and the proposer, loaded 10:33Z with 1220 rows into feature_ic_scores in 12,105 s); `regime_volatility` runs, streaming its cursor (FETCH FORWARD 200000), about 4 cores. Memory: the peak is 32.4 GiB at 07:54Z, spikes holding near 31.9 GiB to 08:54Z, minimum MemAvailable 10.7 GiB, swap free down to 1.1 GiB; todo 471's 1.25x floor would be about 40.5 GiB, close to the roughly 41 GiB free at rest, so it is recorded as a finding and set only on a lead ruling at the exit.
- 2026-11-30 07:11Z (lead ea): the 1d IC MEASURE IS RUNNING on successor run 903dd334-1f8d-4d03-899e-b93e0f732dfa (code_commit e10bd7602, key 487f4ab434df and apr_hash ec57ee96192a equal to be3a2921's; stage_1d adopted 515 of 515 units from dcb7caa4, 0 computed; feature_complete's screen is identical to be3a2921's: 24,417,050 rows, 523 ruled cells, G1/G2/G3/G6 0). Launched 07:11:18Z with PGOPTIONS, floor infra.run_guarded.mem_floor_gib.ic_measure 24 (was 40, ConfigService.set, outside the pin), services.ic_measure pid 2725501, cwd the run worktree; the launcher releases the six timers on a clean exit. Branch (a), lead ruling: the 25-name RSS check measured 46 s (peak 0.36 GiB), so a new dry run projects to 3.7 to 6.6 h, over the 3 h threshold. The IC measure therefore went first, and the sweep (new dry run baseline, 670, recorder blocks, ledger 27a/29b/29c) moves to the next held window; 670 gates only the counted sweep. be3a2921 is superseded (its worktree stays until this measure completes). Landed on main this window: 1a75dbacc (the 1d S0 grid is calendar-complete), a5aa55ea2 (todo 708), e10bd7602 (corpus_pilot releases only its own hold), 1993b47da (todo 709, open_tf builds silently), 0b348c3d0 (todo 707: D7 After= every bar writer, installed; the catch-up burst at the release is ordered), eeca6d07c (todo 706: the DB contention probe in the launch preflights and watchdog, migration 638 applied). Held for after the measure: logs/lead/landing-runbook-after-ic-measure.md (656, 669, the re-pin batch, 708, 702, the gate summary line).
- 2026-11-30 00:30Z (lead ea): dry run A FAILED with no report after 9 h 50 m. stack_grid (src/intelligence/measure/targets.py:124, via ic_measure.open_tf) raised 'chunk starting ZY skips grid row 2013-03-18 inside its span'. The sparse last name chunk (ZY to Z~1334814) has a gap inside its span; the guard is right to refuse. The IC measure runs the same path, so it is blocked until a fix lands. Ruling, path B (e0's closure read): fix it outside the writer closure, so rebuild_code_key stays 487f4ab434df; the IC measure refuses any commit but corpus_run.code_commit, so a SUCCESSOR run at the main fix commit (which also carries 701 and 704 scope 1) adopts be3a2921's units, then feature_complete, a new dry run as the block-compare baseline, 670, the recorder blocks, then the IC measure, all before the Mon 21:00Z deadline. Rewriting be3a2921's code_commit is refused. 3b debugs and builds; e0 reviews. The schedule below is superseded where it names be3a2921 or A. Fix c34809583 (S0 1d session axis calendar-complete over the data span; calendar check 5,842 = 5,842 sessions, zero mismatches) is in review by e0. Plan (3b, 01:30Z): verdict refresh until about 02:20Z, gate and repro_frozen, push about 02:40Z; successor --new-run 05:00Z (about 1 h 45 min to feature_complete); new dry run baseline about 1 h; 670; pilot and recorder blocks; RSS check, floor, IC measure about 10:45Z. Latest safe starts: successor 10:30Z, dry run 12:30Z, 670 13:45Z, pilot block 15:30Z, remaining blocks 16:15Z (sweep cutoff: all blocks recorded by 17:00Z, else the IC measure goes first and the sweep moves to the next window), RSS check 20:15Z, IC measure 20:45Z (hard deadline 21:00Z).
- Lead plan to the first counted 1d sweep (e6, 2026-11-30 12:45Z). Ruling: the counted sweep runs on a NEW run at the re-pin head (origin/wip/710-on-repin, key 24513ef6740e), not on 903dd334. Why: the recorder refuses once a run's ic_measure has completed, so 903dd334 can no longer be swept, and a new run is owed anyway; the re-pin batch changes stored values of columns the sweep counts (684 dividend_yield on Massive coverage, 691 the trend trio's no-legs zeros to NaN, 710 deletes days_to_month_end), and counting looks on superseded values would spend looks twice. Sequence: (A) now, light lanes only: 21 rebases 656/669, 7a rebases 708/702, todo 713 (wip/preflight-in-window) decouples the measure and recorder launches from wall-clock capture and verdict freshness, so a held window can span session closes; this removes the 21:00Z-style deadline that otherwise makes a 25 to 30 h window unschedulable. (B) measure exit: record the 471 peak; the launcher releases the timers, and tonight's 04:40Z nightly is 707's measured night; land 656, 669 (repro_frozen, migration 624 with no writer active), the re-pin batch with 710 (migrations 634, 636), 708, then repro_frozen on the combined head, then 713. (C) heavy slot tonight: the 670 sweep-scale StepM check (about 1.6 h; its settings ledger line first) and 702's D7 replay. (D) after the 2026-12-01 derivations and audits (about 06:30Z): the new run at the new pin (data_gate to feature_complete, about 7.5 h measured on dcb7caa4), then inside its hold the draft-27a run section: the 25-name recorder check, dry run A (about 10 h), the owner confirms the filled 2026-11-27a entry (671 item 8, the one owner gate, to be asked ahead), the volume pilot, the horizons 5, 21 and 63 record, then the IC measure. (E) after the record: the 698 StepM battery at block 126 (about 32 h), which select_books needs before any selection; the 600 Massive final pass on 2026-12-02 fits around it (downloads, no heavy slot).
- Owner rulings 2026-11-28 (in the lead's session): ledger 2026-11-25c confirmed (regime-origin columns stay out of the IC sweep); ledger 2026-11-28a: the first IC sweep method (1d horizons 1, 5, 21, 63; each cell measured and mirrored; StepM over all attempts), the E21 lift extended to feature-vector families by materiality, persistent members drop to a recorded null if any battery part fails, H-B attested count 6. Also: OBJECTIVES.md active, claims and retro in the lead loop, spawned workers use bypassPermissions.
- Sessions (2026-11-30 12:10Z): indicagent-e6 is lead (owner direction about 10:50Z, after the 09:00Z SSH drop ended ea, 3b and de) and holds Lane C: the only watch on the IC measure (pid 2725501; 2 s RSS sampler `logs/lead/ic_measure_903dd334_rss_2s.log`, setsid, gap 09:00 to 10:48Z), then the landings. Workers (every head pushed to its wip branch; resume from the branch if a session drops): indicagent-21 rebases 656 then 669 (wip/656-r4 0eafb6804, wip/669-r4 6e7155a5e; suites not yet judged); indicagent-7a rebases 708 and 702 (wip/708-r2 142192d0a, wip/702-r2 e58f468d0; rebased clean onto d7da588b9, lint and suite not yet run; 708's follow-up todo takes 712); e6 subagent on todo 713 (wip/preflight-in-window, worktree indicagent-wt-preflight). Todo 710 is done on the re-pin head: origin/wip/710-on-repin 26505cb71 (also fixes the batch's two lint_env_check failures; unit suite 9695 passed, exit 0; rebuild_code_key 487f4ab434df -> 24513ef6740e); land the batch from this branch. indicagent-72 (owner's interactive session) ended about 12:05Z; it landed todo 711 (layer map, 682b5f07f, CI green), which stays pending P3 with four follow-ups. No worker pushes to main, runs repro_frozen, gate.py or the 5442 container, or applies a migration while the measure runs; one unit suite at a time and only with MemAvailable at least 12 GiB. Post-measure order: `logs/lead/landing-runbook-after-ic-measure.md` (656, 669, re-pin batch with 710, 708, 702, then 713), plus the lead plan bullet below. Update this line when the roster changes.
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

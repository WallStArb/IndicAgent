---
objective: O1
status: pending
priority: P1
filed: 2026-11-30
source: lead indicagent-e6 brief (the 21:00Z IC measure deadline in STATE "IC measure schedule")
claimable: false
---

# Held-window steps judge the hold since the pin gate, not wall-clock freshness

## What

`ic_measure_launch.sh` called `verdict_preflight`, which refuses while the last completed NYSE session's 1d bars are not captured (`ops_capture_delivered.py`, todo 675) or while any member 1d verdict is older than `threshold.bar_integrity.report_max_age_hours` (30 h). Inside a corpus run's held window both conditions fail by design once the wall clock passes a session close: the held nightly does not capture it and the verdicts age. So the measure had to start before the first session close after the window opened (the 2026-11-30 21:00Z deadline), and the next counted sweep window (about 25 to 30 h: stage, recorder dry run, recording, measure) could not be scheduled.

Why the measure called it: no recorded reason. The launcher was written (2e4c5ffa5) with the corpus pilot's preflight set; the capture check reached it later through `verdict_preflight` (ec5f850da). Neither the IC measure nor the sweep recorder reads member verdicts (`services/ic_measure.py`, `services/ic_sweep_recorder.py`; only `snapshot.membership_inputs`), and the verdicts were judged by the run's pin gate before any feature was computed. Worse, the freshness rule pushed toward releasing the hold to recapture, which moves the bars under features already built.

## Rule

`hold_continuity_gate <run_id>` in `scripts/ops/guarded_run_common.sh` replaces it in `ic_measure_launch.sh` (also in `PREFLIGHT_ONLY`) and the `dry-run`/`record` modes of `ic_sweep_launch.sh` (where it replaces the bare `timers_quiesced_gate`). From the `started_at` of the run's completed `pin_gate` step: no system-journal entry for any timer the run pinned (which must still equal APR) or the service it triggers (the journal must hold an entry before the pin gate), no `bar_derivation_batch` started or finished, no canonical (non-raw) `ohlcv_load` row, and every blocking timer disabled and inactive now. Any lapse, an unreadable journal, or a missing pin gate refuses. `corpus_pilot.sh` and `corpus_stage_launch.sh` keep `verdict_preflight` unchanged. (Superseded by todo 720: the stage and a resume after the pin gate now use it too.)

Checked read-only against live state 2026-11-30: run 903dd334 (the live measure) passes; runs be3a2921 and b226f775 refuse (18 journal entries, first the 2026-11-28 23:05Z release), which the old rule would have passed after a recapture.

## Done when

- [x] wip/preflight-in-window lands on main after review (launchers only: outside `rebuild_code_key` and the ic_measure job keys)
- [x] the lead drops the 21:00Z deadline from STATE "IC measure schedule"
- [x] the next window's IC measure launches after a session close with the gate passing
- [ ] follow-up (after the freeze on the corpus_rerun closure): the same since-the-pin-gate check inside `CorpusRerun.pin_checks` for the non-compute steps, so `--through ic_measure` run by hand is covered too (review finding, 2026-11-30)

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-30, P1 (lead e6), critical path to the counted sweep. The IC measure refused once the wall clock passed a session close inside its run's held window (capture and verdict freshness), forcing a launch deadline the 25 to 30 h sweep window cannot meet. The measure and the recorder modes now judge the hold since the run's pin gate (journal, derivation batches, timers) instead. Landed (launchers only). Not claimable.

## State verified 2026-12-11 (fa616a)

Done-when 1: landed in 3f2deea55 (`hold_continuity_gate` in `scripts/ops/guarded_run_common.sh`, called at `ic_measure_launch.sh:79` and `ic_sweep_launch.sh:196`), extended to the stage and a resume by 9599d702d (todo 720); both on main. 2: STATE.md no longer carries the 21:00Z deadline. 3: run 0380ad27's IC measure launched through the gate and completed (ledger 2026-12-03i). Open: item 4 only, the same check inside `CorpusRerun.pin_checks` for the non-compute steps; it is a P3 follow-up; the lead reranks the row.

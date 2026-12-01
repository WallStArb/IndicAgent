---
objective: O1
status: pending
priority: P2
filed: 2026-11-30
source: independent review of todo 718 (finding 1); lead indicagent-e6 ruling 2026-11-30
claimable: true
claimed_by: indicagent-21
claimed_at: 2026-12-01T01:18:11+00:00
---

# The stage launcher and the pilot resume judge capture freshness inside a hold

## What

`scripts/ops/corpus_stage_launch.sh` and `corpus_pilot.sh --resume` run `verdict_preflight`, which starts with `ops_capture_delivered.py`: a wall-clock check that the last completed session is captured, then the 30 h member verdict freshness. Once a run's pin gate has completed, the timers stay held for the run (todo 718), so no nightly can capture inside the hold. A stage or a resume launched after the next 21:00Z session close refuses ("wait for the nightly capture"), and the only way out is `--release`, which lapses the hold and costs a new run. Todo 713 removed the same conflict from the IC measure and the sweep recorder.

## Scope

1. In `corpus_stage_launch.sh`, and in `corpus_pilot.sh --resume` when the run's pin gate has completed: `hold_continuity_gate "$RUN"` in place of `verdict_preflight`. The verdicts were judged at the run's data and pin gates, and an unbroken hold proves the bars have not moved since.
2. A resume whose pin gate has not completed keeps `verdict_preflight`: no hold window exists yet, and the pin gate will judge the verdicts again.
3. Tests in `tests/unit/test_guarded_run_launch_paths.py`: a stage after a session close passes on an unbroken hold and refuses a lapsed one; a resume before the pin gate still runs the capture check.
4. `docs/operations/guarded-run-runbook.md`: the stage and resume preflights.

## Done when

- A stage launched inside an unbroken hold after a session close passes its preflight, and a lapsed hold refuses with "start a new run".
- The unit tests pass and an independent review converges.
- Until it lands, a stage runs the same day as its pilot, before the 21:00Z close (the 2026-12-01 plan does).

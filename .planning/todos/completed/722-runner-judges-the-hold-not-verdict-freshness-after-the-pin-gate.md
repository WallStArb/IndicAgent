---
objective: O1
status: done
priority: P2
filed: 2026-12-01
source: independent review of todo 720 (finding 1) and the new-run pre-mortem (logs/lead/premortem-new-run-2026-12-01.md, cause 3); lead indicagent-e6 ruling 2026-12-01
claimable: false
---

# The runner judges the hold, not verdict freshness, once the run's pin gate has completed

Not claimable until the first counted record exists. Lands at the next re-pin: the code is fingerprinted, and an edit inside a live or resumable run discards its completed units.

## What

`services/corpus_rerun.py` repeats the pin checks before the `pilot` and `stage_1d` steps (`_require_pin(step)`, called from `_step_pilot` and `_step_stage_1d`; `pin_checks` adds `_disk_and_preconditions` for PILOT, STAGE_1D, SPAN and PIN_GATE). Those include `d2_landed` with the 30 h verdict age (`threshold.bar_integrity.report_max_age_hours`) and `freshness_1d`. Todo 720 made the launchers judge the hold after the pin gate, but the runner does not, so it still refuses.

## Failure condition and symptom

Condition: the pilot or `stage_1d` is started or resumed more than 30 h after the last member verdict refresh, inside a hold that is otherwise unbroken. Example: refresh done 2026-12-01 about 11:00Z, so a resume after 2026-12-02 about 17:00Z.

Symptom: the launcher logs `hold continuity ok` and `stage preflight ok`, the runner starts, then stops with `pin gate: d2_landed: ...` (verdicts older than 30 h) or `freshness_1d`, and the step is not completed. `corpus_stage_launch.sh --check` shows the same refusal through `services.corpus_rerun --check --step stage_1d`. Nothing wrong is written; the run is not lapsed, but it cannot continue: refreshing verdicts inside the hold judges the uncaptured session as missing (todo 675), and ending the hold lapses the run (todo 713). `feature_complete` and `ic_measure` run no such check.

If this appears: do not release the timers. The run's remaining path is `feature_complete` onward if `stage_1d` completed; otherwise a new run.

## Scope

1. In `pin_checks` for PILOT and STAGE_1D, when the run's `pin_gate` step is completed: replace the `d2_landed` freshness and `freshness_1d` with the hold proof (the Python twin of `hold_continuity_gate`: journal, `bar_derivation_batch`, non-raw `ohlcv_load`, timers), or skip them and record the reason in the step's `pin_checks`.
2. Tests: a stage after 30 h on an unbroken hold passes; a lapsed hold refuses; before the pin gate the freshness check stands.
3. Runbook: delete the "Limit of the launcher change" bullet added by todo 720.
4. Keys: the edit is in `services/corpus_rerun.py`; check `rebuild_code_key` and the run's pin before landing, and land only when no run is live or resumable.

## Done when

The runner and the launchers agree: after the pin gate, a pilot or stage resume at any age passes on an unbroken hold and refuses on a lapsed one.

## Done 2026-12-03 (indicagent-68, lead e2, wip/launcher-scope-all; reviewed by indicagent-61)

Widened to every span step and to the intraday verdict scan (the scope-all stage runs for days). After a completed pin gate, `pin_checks` for PILOT, STAGE_1D and SPAN add `hold_since_pin_gate` (`hold_breaks`) and judge the verdict scans as of the pin gate's start; the stage launcher's verdict deadline applies only until stage_1d completes; the runbook bullet from todo 720 is replaced. Keys: `services/corpus_rerun.py` is outside the rebuild and job-key closures, so the rebuild key does not move.

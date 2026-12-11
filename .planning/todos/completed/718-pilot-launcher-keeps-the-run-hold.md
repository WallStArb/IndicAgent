---
objective: O1
status: completed
priority: P1
filed: 2026-11-30
source: indicagent-7a's prep for the new run at the re-pin head (logs/lead/prep-new-run-2026-12-01.md, flag 1); lead indicagent-e6 ruling 2026-11-30
claimable: false
---

# The pilot launcher releases the run's timer hold on success, which lapses it

## What

`scripts/ops/corpus_pilot.sh` released the blocking timers after a clean pilot (`release_own`) unless a quiesce record existed before its own quiesce. Since todo 713 the sweep recorder and the IC measure judge `hold_continuity_gate`: an unbroken hold since the run's pin gate, with no timer or service journal entry after it. A release after the pilot writes those entries, so a run launched the normal way would be refused by the sweep and the IC measure ("start a new run"). Run 903dd334 escaped it only because an earlier run's quiesce record already existed.

Ruling (lead e6, 2026-11-30): a pilot under a run that a later step will hold never releases the timers on success. The hold belongs to the run and ends only at its IC measure's clean exit or an explicit operator `--release`. It is mechanized in the launcher, not left to a hand quiesce.

## Scope

1. `corpus_pilot.sh`: once the run's pin gate has completed (read from `corpus_run_step` after the pilot exits), every exit keeps the timers held and logs `timers held by run <id> (pilot exit=<rc>)` with the release command (and the resume command after a failure). A failure before that (failed quiesce or `--new-run`, no run id, no worktree, a data or pin gate refusal) releases a hold the launch took, and never an earlier run's. An unreadable pin-gate status holds. `--resume` quiesces again first (a gate refusal may have released the timers) and decides the same way; a quiesce record that existed before it (an earlier run's window, or this run's own hold kept because its pin-gate status was unreadable) is never released. A failed release is logged as failed, with the command.
2. Unit tests on the release decision (`tests/unit/test_guarded_run_launch_paths.py`): a completed pin gate keeps the hold on success and failure (fresh hold, earlier hold, resume); a gate refusal releases the launch's own hold and keeps an earlier one; an unreadable status holds; failures before the run exists release; a resume quiesces before its pilot.
3. `docs/operations/guarded-run-runbook.md` describes the new rule.

## Failure semantics

Before this change a failed pilot already held the timers once the run existed; only failures before the run existed released. The boundary moves to the pin gate (independent review, finding 2). Once the pin gate has completed, the run's hold window is open, and a release on failure would lapse it, so a resumed run could never be swept; resuming is the point of holding. Before the pin gate completes (a data gate or pin gate refusal included) no hold window exists, and the fix often needs the nightly (fresh capture, fresh verdicts), so a hold the launch took is released. An unreadable pin-gate status holds, because a wrong release lapses a run while a wrong hold only waits for an operator. A failed run that is abandoned stays held until the operator runs `--release`, which the status line names.

Not in scope (independent review, finding 1): `corpus_stage_launch.sh` and the pilot's `--resume` still run `verdict_preflight`, whose capture check is wall-clock. Inside a hold the nightly cannot deliver, so a stage or resume launched after the next session close refuses. The 2026-12-01 plan launches the stage the same day, before 21:00Z. The durable fix, `hold_continuity_gate` in place of capture and verdict freshness once the pin gate has completed, is its own todo.

## Done when

- The tests pass and fail when the old release-on-success branch is restored (mutation check).
- Landed on main before the 2026-12-01 launch (`logs/lead/prep-new-run-2026-12-01.md`).
- `corpus_pilot.sh` is a shell launcher outside `rebuild_code_key()`'s import closure, so the run's pin key does not move.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-30, P1 (lead e6), critical path to the counted sweep, not claimable (indicagent-7a). `corpus_pilot.sh` released the timers after a clean pilot, which lapses the run's hold that 713's `hold_continuity_gate` judges, so the sweep and the IC measure would refuse the run. The pilot now keeps the run's hold on every exit once its pin gate has completed; a failure before that releases only the launch's own hold. Landed before the 2026-12-01 launch.

## Closed 2026-12-11 (fa616a, verified against origin/main)

Landed in 2be164fdf (`scripts/ops/corpus_pilot.sh`: `timers held by run <id> (pilot exit=<rc>)` on every exit once the run's pin gate has completed, line 38). Tests in `tests/unit/test_guarded_run_launch_paths.py`: `test_new_run_walks_quiesce_new_run_pilot_and_keeps_the_hold`, `test_a_gate_refusal_before_the_pin_gate_releases_the_launchs_own_hold`, `test_an_unreadable_pin_gate_status_holds`. The live proof is the pilot run 95952bd9: its failed pin gate kept the hold and the resume is armed.

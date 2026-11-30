---
objective: O1
status: pending
priority: P1
filed: 2026-11-30
source: indicagent-7a's prep for the new run at the re-pin head (logs/lead/prep-new-run-2026-12-01.md, flag 1); lead indicagent-e6 ruling 2026-11-30
claimable: false
---

# The pilot launcher releases the run's timer hold on success, which lapses it

## What

`scripts/ops/corpus_pilot.sh` released the blocking timers after a clean pilot (`release_own`) unless a quiesce record existed before its own quiesce. Since todo 713 the stage, the sweep recorder and the IC measure judge `hold_continuity_gate`: an unbroken hold since the run's pin gate, with no timer or service journal entry after it. A release after the pilot writes those entries, so a run launched the normal way would be refused by the sweep and the IC measure ("start a new run"). Run 903dd334 escaped it only because an earlier run's quiesce record already existed.

Ruling (lead e6, 2026-11-30): a pilot under a run that a later step will hold never releases the timers on success. The hold belongs to the run and ends only at its IC measure's clean exit or an explicit operator `--release`. It is mechanized in the launcher, not left to a hand quiesce.

## Scope

1. `corpus_pilot.sh`: once the pilot step has started (new run and resume alike), every exit keeps the timers held and logs `timers held by run <id> (pilot exit=<rc>)` with the release and resume commands. A failure before the pilot step (failed quiesce or `--new-run`, no run id, no worktree) still releases a hold the launch took, and never an earlier run's.
2. Unit tests on the release decision (`tests/unit/test_guarded_run_launch_paths.py`): success keeps the hold (fresh hold, earlier hold, resume), failure after the pilot starts holds, failure before it releases, an earlier quiesce record is kept.
3. `docs/operations/guarded-run-runbook.md` describes the new rule.

## Failure semantics

Before this change a failed pilot already held the timers once the run existed; only failures before the run existed released. That stays, because it is right. Once the pilot step starts, the pin gate may have opened the run's hold window. A release on failure would lapse it, so a resumed run could never be swept, and resuming is the point of holding. Before the pilot step no hold window exists and the bars are free to move, so releasing a hold the launch took restores the nightly. A failed run that is abandoned stays held until the operator runs `--release`, which the status line names.

## Done when

- The tests pass and fail when the old release-on-success branch is restored (mutation check).
- Landed on main before the 2026-12-01 launch (`logs/lead/prep-new-run-2026-12-01.md`).
- `corpus_pilot.sh` is a shell launcher outside `rebuild_code_key()`'s import closure, so the run's pin key does not move.

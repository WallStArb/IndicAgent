---
objective: O3
status: pending
priority: P2
filed: 2026-12-20
source: harness retro 2026-12-20 (todo 685), shape (e); lead 6d75f2
claimable: true
claimed_by: indicagent-4bcddb
claimed_at: 2026-12-21T12:56:34+00:00
---

# Tracked gated launcher: one waiter for a released heavy job

End state: a session that must start a heavy job once an event has happened and the lead has said go arms a tracked launcher, and no session hand-writes a waiter gate again.

Why: on 2026-12-20 the hand-written step 1 waiter (`logs/lead/step1-waiter-1220.sh`, git-ignored) counted every running `indicagent-*` unit as a heavy job. `indicagent-api`, `indicagent-compression-auditor` and `indicagent-dashboard` always run, so its gate could never open and the timed session it was to launch would never have started. The lead found it before it fired and re-armed a copy that asks the tracked guard. The waiter is on its second copy, and the lead loop's rule says a scratch chain re-armed twice becomes a todo.

Scope, checkable:

- [ ] A launcher under `scripts/ops/` waits for two named events (a file that must exist and a line pattern in a log), then checks the launch window (not 01:00 to 05:00Z), MemAvailable against a floor, and `scripts/ops/timer_defer_if_heavy.sh` exit 0 with its own defer log.
- [ ] It refuses, with a logged reason and a non-zero exit, when any gate cannot be judged, as the timer guard does.
- [ ] Before it runs the command it checks the sha256 of the launched script against a pinned value; a mismatch stops it.
- [ ] It runs the command once under `nice`, with a result line (`exit=`, wall seconds) in its own log, and it arms from a frozen copy, so no edit reaches a running launcher.
- [ ] Unit tests with a fake clock, a fake meminfo and a fake guard cover each gate, each refusal and the one-run rule.
- [ ] `docs/reference/gotchas.md` names it as the way a released heavy job is armed.

Gates: one independent review (a launcher is a run start), `tools/lint_env_check.sh` and the full suite. Build in a detached worktree off `origin/main` and push `wip/*`. Nothing here touches a module a run in flight imports, and the build needs no heavy job.

Out of scope: the launchers already under `scripts/ops/` and the chain scripts; the waiter copies armed on 2026-12-20.

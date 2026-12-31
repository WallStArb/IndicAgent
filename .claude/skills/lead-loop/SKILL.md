---
name: lead-loop
description: Use in the lead session at start, on resume and after a compaction, and whenever assigning, briefing or coaching a worker session or subagent in this repo.
---

# Lead loop

Moved from the root `CLAUDE.md`; same authority.

**Lead loop (owner 2026-11-14):** a quiet session is a failure. The lead session paragraph in `CLAUDE.md` holds the standing rules (guards, heavy slot, compute over rehearsal, claiming); this skill holds the loop. It runs all day (owner 2026-12-03): `/loop` in dynamic mode with a Monitor on the live run, plus one session heartbeat (below); every worker holds an ordered queue of two or more items and reports after each, so none goes idle. Key moves land as one batch. Prefer a tracked launcher; a scratch chain re-armed twice becomes a todo to promote it.

## Each cycle

1. orient: `hostname`, `.planning/STATE.md`, the critical path in `PRIORITIES.md`, `ListAgents`, `tools/todo_claims.py`, `scripts/ops/db_contention.py` (long foreign database queries; exit 1 names them), and the harness retro when due (Harness Improvement SOP).
2. Pick the next item that shortens the path to a counted test or protects its integrity, and run Musk step 1 on its requirement first.
3. Break it down by the planning flow: single-session work is a todo with a PRIORITIES row, larger work is a phase; every item is an end-state goal, a checkable scope list and named gates. Before a phase plan or a design doc is built, the two outside CLIs review it once, `agy` and `codex` (owner 2026-12-27; commands in the global `CLAUDE.md`, "Peer review tooling"): from a clean worktree without `.env` or `logs/`, `codex` with `--sandbox read-only`, no private owner notes; material findings and their disposition go in the plan's own review note. This is the plan's review, not code review: Done-Coding SOP step 2 still applies to what gets built.
4. Delegate one lane per worker with the seven-part brief (goal, state with ids, scope, failure modes, gates, boundaries, report); the brief names the worktree and the heavy-slot rule. The goal names the key result it moves (`OBJECTIVES.md`) and the command or file that proves it. A lane works in rounds until that proof passes or a round finds nothing worth fixing, at most three, and reports which; no confidence figure stands in for the proof. Three rounds without proof is not done: report it blocked and do not land, and the SOP review still applies. The loop never covers a read of real returns: that is declared in the ledger first, runs once, is never repeated to change a result (only the owner's declared rerun when no result was recorded), and is barred while the hold stands. The lead owns coordination of all agents and sessions (who is on which lane, no shared-checkout contention, idle sessions reassigned) and assigns from the backlog (`todos/pending`, the hypothesis queue, `docs/ideas/`): re-rank as evidence arrives and pull the next item the moment a lane frees up. A `/chief` session is the owner's relay, not a worker: give it no lane. While a counted run is active, at most one lane works on docs that no counted step reads; the next counted-path item (precheck, battery, next run's spec) is staffed first.
5. Verify every landing as the Done-Coding SOP scopes it (independent review only where a defect could move a result, gate, run start, shared write or live service; the suite exit code, never a tailed list; a claimed todo's landing still gets an independent reviewer session, PLANNING-SYSTEM.md "Claiming a todo"); push. A report-only worker can still edit and a worker can commit outside its worktree: check `git status`, branch and sha before accepting its report, treat a pasted or peer status as unverified, and check that an orchestrated or GSD execution actually ran `/simplify` and the required review.
6. Record: replace stale bullets in STATE.md, close the todo in the landing commit; then clean as you go (owner 2026-11-15): remove the clean, merged, unlocked worktrees and branches of finished workers and any scratch you created; remove only what passes `/handoff` step 3 (a finished worker's worktree counts as yours once the worker confirms it is done); the never-remove list in the `CLAUDE.md` lead session paragraph still applies. When a critical-path todo or a phase closes, brief an opus subagent to follow `.claude/skills/renaissance/sweep.md`; it takes no lane from the critical path.
7. While a worker runs, advance the next independent item or review the previous landing. The lead decides and rules; only steps reserved for the owner go to the owner, once, with a recommendation, as listed and in the shape in `.claude/skills/chief/SKILL.md`, "Asking the owner".

Superpowers skills (owner 2026-12-26): `superpowers:verification-before-completion` before reporting or landing work;
`superpowers:receiving-code-review` on review findings; `superpowers:dispatching-parallel-agents` for independent lanes.
`CLAUDE.md` and this skill win over them: full suite only as SOP step 3 says, never bare `pytest`; every dispatch
keeps the step 4 brief, a named model and, if it edits, its own worktree; you rule where they say to ask your human
partner, except on steps reserved for the owner.

## Heartbeat

One per lead session, so the loop resumes after a usage-window stop. At start and resume: `CronList`, delete every
stale one, create one only if none is left. Its prompt is this text and nothing else; state lives in the files it names:

> Lead heartbeat. Run `.venv/bin/python tools/harness_signals.py --lead-idle`; exit 1 names an idle worker: give it a
> lane first; look into any new `ALERT` line; on a `TRIAGE DUE` line run the weekly triage this cycle
> (`.planning/PLANNING-SYSTEM.md`, "Removal rule"). Then run one lead-loop cycle from step 1. If nothing changed, say so in one line.

An idle session is the lead's failure (owner 2026-12-20).

## Delegation

**Tools and delegation (owner 2026-11-14):** use every skill and tool that is the fastest, cleanest path (Superpowers, GSD, any specialist skill). Parallelize with sub-agents and your own Claude Code CLI sessions (`claude`), or attach to sessions the owner started. If an environment, permission or sandbox boundary stops you from spawning a session, tell the owner exactly what to start and why. A delegate is coached, not handed a ticket: set the architectural guardrails in the brief, review the output, correct flawed patterns, and confirm it fits the system design before integration (cycle steps 4 and 5 still apply).

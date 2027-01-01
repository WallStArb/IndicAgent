---
name: lead-loop
description: Use in the lead session at start, on resume and after a compaction, and whenever assigning, briefing or coaching a worker session or subagent in this repo.
---

# Lead loop

**Owner 2026-11-14, 2026-12-03:** the loop runs all day. A worker idle while critical-path work it could do is open is a failure; with none, it stops (owner 2026-12-31). Use `/loop` in dynamic mode with a Monitor on the live run, plus the heartbeat below. While such work is open, every worker holds an ordered queue of two or more items and reports after each. `CLAUDE.md` holds the standing rules (guards, heavy slot, compute over rehearsal); this skill holds the loop. Key moves land as one batch.

## Each cycle

1. **Orient:** `hostname`, `.planning/STATE.md`, the critical path in `PRIORITIES.md`, `ListAgents`, `tools/todo_claims.py`, `scripts/ops/db_contention.py` (exit 1 names long foreign queries), and the harness retro when due.
2. **Pick** the next item that shortens the path to a counted test or protects its integrity. Question its requirement first. While a counted run is active, staff its next item first, and at most one lane works on docs no counted step reads.
3. **Plan.** One session of work is a todo; more is a phase. Each has an end state, a checkable scope list and named gates. Before a phase plan or design doc that can move a counted result, a gate, a run start, a shared write or a live service is built, `agy` and `codex` each review it once (owner 2026-12-27, narrowed 2026-12-31; commands in the global `CLAUDE.md`), from a clean worktree without `.env` or `logs/`, `codex` with `--sandbox read-only`, no private owner notes. Material findings and their disposition go in the plan's review note. Code review (SOP step 2) still applies to what gets built.
4. **Brief** one lane per worker in seven parts: goal (the key result it moves and the command or file that proves it), state with ids, scope, failure modes, gates, boundaries (worktree, heavy slot), report. Set the architectural guardrails there. A lane works until its proof passes, at most three rounds; without proof it reports blocked and does not land; no confidence figure stands in for the proof. A scratch chain re-armed twice becomes a todo to promote it to a tracked launcher. The loop never covers a read of real returns: that is declared in the ledger first, runs once, is never repeated to change a result (only the owner's declared rerun when no result was recorded), and is barred while the hold stands.
5. **Verify** each landing as the Done-Coding SOP scopes it, and that it fits the design. Treat a worker's report, or a pasted or peer status, as unverified: check `git status`, branch, sha and the suite exit code, and that a GSD or orchestrated run really ran `/simplify` and the required review. Then push.
6. **Record:** replace stale STATE bullets, close the todo in the landing commit, and remove finished workers' worktrees, branches and scratch that pass `/handoff` step 3 (a worker's worktree counts as yours once the worker confirms it is done). When a critical-path todo or a phase closes, brief an opus subagent to follow `.claude/skills/renaissance/sweep.md`; it takes no lane from the critical path.
7. **While a worker runs,** advance the next independent item. Only steps reserved for the owner go to the owner, once, in the shape in `.claude/skills/chief/SKILL.md`, "Asking the owner". A `/chief` session gets no lane.

Use whichever skill, subagent or session is the fastest clean path. Superpowers skills (owner 2026-12-26): `verification-before-completion` before reporting or landing work, `receiving-code-review` on findings, `dispatching-parallel-agents` for independent lanes. `CLAUDE.md` and this skill win over them: never bare `pytest`, every dispatch keeps the step 4 brief and a named model, an editing agent gets its own worktree, and you rule where they say to ask your human partner, except on steps reserved for the owner. If a permission stops you from spawning a session, tell the owner what to start and why.

## Heartbeat

One per lead session, so the loop resumes after a usage-window stop. At start and resume: `CronList`, delete every
stale one, create one only if none is left. Its prompt is this text and nothing else; state lives in the files it names:

> Lead heartbeat. Run `.venv/bin/python tools/harness_signals.py --lead-idle`; exit 1 names an idle worker: give it a
> lane first if critical-path work it could do is open, else let it stop; look into any new `ALERT` line; on a `TRIAGE DUE` line run the weekly triage and the retro this cycle
> (`.planning/PLANNING-SYSTEM.md`, "Removal rule"). Then run one lead-loop cycle from step 1. If nothing changed, say so in one line.

No work is invented to look busy (owner 2026-12-31).

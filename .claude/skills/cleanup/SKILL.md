---
name: cleanup
description: Use when asked to clean up, tidy or do housekeeping on the project, get rid of old or unneeded things (worktrees, branches, logs, docs, plans, todos, memory, code, tests, data), cut clutter, disk use or context load, align or reconcile docs and plans that conflict or are out of date, or asked whether the project needs a cleanup. Not for saving one session's state before a clear (use handoff).
---

# Cleanup

The value is in the ideas. Keep each useful one in one current home and delete everything else: old plans, failed
runs and concepts, stale history. Git is the archive for tracked files
only: a deleted log, memory file, `data/` file or table is gone, so back it up first (never a credential file) or be
certain. CLAUDE.md "Cleanup" is the authority; this is how to apply it.

## Scope

- A question ("do we need to clean up?"): measure, answer yes or no with the biggest items and their size, change nothing.
- An instruction: do it now. "Light" or a named area limits it to that.
- One pass, largest clutter first. Stop when what is left costs less to keep than to judge.
- The lead session rules and deletes. Any other session deletes only what it made and sends the lead the rest.

## Measure first, and again at the end

`df -h .`, `du -sh logs`, `git worktree list | wc -l`, `git branch -a | wc -l`, the count of pending todos, and `wc -c`
on the files every new session loads (`CLAUDE.md`, `MEMORY.md`, `.planning/STATE.md`).

Read `logs/lead/handoff-current.md`, the STATE "Delete-after list" and the open housekeeping todos (827, 850) first;
their holds win.

## Areas

| Area | Find and judge with | Action |
|---|---|---|
| Worktrees, branches | `git fetch`, `tools/worktree_check.py`, `handoff` step 3; another session's counts only once it confirms it is done, or is gone and the lead has read its handoff and the ignored files the check names. Search `logs/lead` notes, not only `*.sh` | remove as in `docs/reference/gotchas.md` "Removing a session worktree"; never `--force`; an unmerged branch, local or remote, stays |
| Logs, scripts, failed-run output | `handoff` step 3, plus a search of code, tests, units and memory for the name without its timestamp. Keep what a service or timer writes, an open lane made, or the "Delete-after list" protects | one-line lesson if it still teaches something, then delete |
| Docs, plans, ideas | `.claude/rules/doc-disposition.md` | harvest, independent check, delete or stub; a doc absorbed by a new one goes |
| Todos, priorities | `.planning/PLANNING-SYSTEM.md` | merge duplicates, close done, drop dead, file and row together; re-rank by CLAUDE.md "Goal" |
| Memory, STATE | each bullet against the repo | merge duplicates, drop resolved history, never open a credential file |
| Code, tests, services, APR keys | `.venv/bin/vulture`, references, units and timers; `code_identity.import_closure` for anything a live, resumable or pending counted run imports (wait until it is quiet) | delete the dead (APR keys by migration), then Done-Coding SOP |
| Database, disk | largest relations and directories | compress (a heavy job: one at a time, never a table a pending run writes); drop derived data only after its summary card |
| Context load | sizes above | trim memory and skills; propose `CLAUDE.md` cuts, the owner holds the veto |

Clean up as you go: no new todo for something that can be judged now.

## Align docs and plans

Part of every cleanup that touches docs or plans: one concept, one source of truth, all pointing at CLAUDE.md "Goal".

1. Look for two docs saying different things, text the code or data no longer matches, plans in conflict or tension with
   the goal, and retired terms (`tools/check_glossary.py`, glossary).
2. `.planning/PLANNING-SYSTEM.md` says which file is the home of each kind of fact. Correct the home file; elsewhere
   replace the copied text with a link. Removing a whole file follows `doc-disposition.md`. Changes to `CLAUDE.md` or
   `OBJECTIVES.md` are proposed to the owner, never made to settle a conflict: a plan that conflicts with the goal
   changes, not the goal.
3. Decide a conflict by evidence: the newest owner ruling or ledger entry for what should be, code and data for what is.
   Code that breaks a rule is a defect to file, not a reason to rewrite the rule. If only the owner can decide, ask once.
4. Frozen text and the "Never cut" list are not rewritten. A gate, threshold or pass rule is never loosened to make two
   docs agree.
5. Then `tests/unit/test_no_dangling_references.py`, `tests/unit/test_planning_one_home.py` and
   `tests/unit/test_todo_priorities_link_integrity.py`, and after a STATE edit the two tests CLAUDE.md "Docs" names.

## Never remove

- What CLAUDE.md "Cleanup" lists (live or resumable run inputs, frozen captures, locked, dirty or unmerged worktrees).
- The "Never cut" list in `doc-disposition.md`, and counted research records. A failed result stays a record.
- Raw market data (only the written data-quality exclusion rule removes it).
- Hypothesis queue rows (park or drop with a reason), owner ideas without the owner's word, and ruled-out research
  families the owner wants retested.
- Without the owner's confirmation: counted records, or data that cannot be rebuilt.

When unsure, keep it and name it in the report.

## Report

Plain words, no jargon. First line: what got cleaner, or why nothing needed to. Then before and after numbers, what
was deleted and why, where kept ideas went, what was kept or nominated, and anything waiting on the owner. Name every
deleted service, table or dataset, so nothing disappears unannounced. Make tracked deletions in a detached worktree off `origin/main` and
land them by the Done-Coding SOP.

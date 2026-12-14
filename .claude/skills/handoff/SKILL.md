---
name: handoff
description: Save this session's state so it can be cleared or closed safely. Use when the owner asks to save state, hand off, pause, or whether the session can be cleared or restarted.
---

# Handoff

Record only what a fresh session cannot derive from git, STATE.md or the todos. Report only what you measured.

1. Inventory: your branches and worktrees (`git worktree list`, `git status -sb`), unpushed commits, detached jobs and
   waiters you launched, claims (`tools/todo_claims.py`), crons and monitors.
2. Make it durable: push every commit of yours that is not on `origin/main` to a `wip/` branch, finished or not (never
   another session's files). Say what stays uncommitted.
3. Clean up what this session made and no longer needs (CLAUDE.md "Cleanup"). A branch or worktree is removable only
   if all of these hold:
   - `git -C <wt> status --porcelain` is empty;
   - `git -C <wt> cherry origin/main HEAD` prints no `+` line (a `+` is unlanded work, even if the todo is closed);
   - no process runs in it or on a file under it (`readlink /proc/[0-9]*/cwd | grep -F <wt>` and `pgrep -af <wt>`);
   - it is not locked, and not the input of a resumable fingerprinted run.

   A script or log is removable only if `pgrep -af <file>` finds nothing, it is not an armed copy (`*armed*`), and
   `grep -rF <name> logs/lead docs .planning` finds no citation. Frozen captures stay. When in doubt, keep it and list
   it. Where the idea is worth keeping, leave a short archive stub first. Do not delete what another session made: list
   it for the lead (the lead rules on it directly).
4. Write it down. A chief of staff (`/chief`) does only this: save the owner's open list to memory, tell the lead, and
   answer whether it is safe to clear (then `/chief`). It skips every other step here.
   - Lead: overwrite `logs/lead/handoff-current.md` (running jobs with log paths, lanes and owners, next items in
     order, what waits on the owner). Record that the cron and monitors must be re-created.
   - Worker: update your lane's memory file, then tell the lead by `SendMessage` what you hold and what is open
     (load it with `ToolSearch("select:SendMessage")`; the lead's name is in `ListAgents`).
5. Delete memory bullets this session made stale. For STATE.md, edit in a detached worktree off `origin/main`, run
   `tests/unit/test_doc_schema_numbers.py` and `tests/unit/test_rebuild_preconditions.py`, and commit only that file,
   or list the stale bullets for the lead.
6. Answer in one line first: safe to clear, or not and why. Safe means every commit not on `origin/main` is on a pushed
   `wip/` branch, everything uncommitted is listed, every detached job you launched has a named owner watching its
   result line (log path in the handoff or the message to the lead; your own waiters and monitors die on clear), and
   every claim is recorded. Then what was deleted and what is nominated. Then what a new session types (`/cto` or
   `/senior-dev`).

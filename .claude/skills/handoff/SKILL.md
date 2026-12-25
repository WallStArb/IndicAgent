---
name: handoff
description: Save this session's state so it can be cleared or closed safely. Use when asked to save state, hand off, leave a handoff note, stop or pause, whether the session can be cleared or restarted, or which worktrees or branches can be removed, and before saying a session is safe to clear or a worktree or branch is free to remove.
---

# Handoff

Record only what a fresh session cannot derive from git, STATE.md or the todos. Report only what you measured.

1. Inventory: `git fetch`, then `.venv/bin/python tools/worktree_check.py` (every worktree with why it must be kept) and
   `git status -sb`; your branches with no worktree (`git branch -vv`); detached jobs and waiters you launched, claims (`tools/todo_claims.py`), crons and monitors.
2. Make it durable: push every commit of yours that is not on `origin/main` to a `wip/` branch, finished or not (never
   another session's files). Say what stays uncommitted.
3. Clean up what this session made and no longer needs (CLAUDE.md "Cleanup"). Never call a worktree or branch free
   to remove without a check run now. A worktree qualifies only if all of these hold:
   - `tools/worktree_check.py <wt>` prints `pass` (a commit pushed to `wip/` but not on main is still `KEEP`);
   - this session made it (if you cannot tell, it is another session's), it is not the input of a resumable
     fingerprinted run, and no armed or running script names it (`grep -rlF <wt> logs/lead --include='*.sh'`).

   A branch with no worktree qualifies only if `git cherry origin/main <branch>` prints no `+` line and
   `git rev-list --merges origin/main..<branch>` prints nothing.
   A script or log is removable only if `pgrep -af <file>` finds nothing, it is not an armed copy (`*armed*`), and
   `grep -rF <name> logs/lead docs .planning` finds no citation. Frozen captures stay. When in doubt, keep it and list
   it. Where the idea is worth keeping, leave a short archive stub first. Do not delete what another session made: list
   it for the lead (the lead rules on it directly).
4. Write it down. A chief of staff (`/chief`) does only this: save the owner's open list to memory, tell the lead, and
   answer whether it is safe to clear (then `/chief`). It skips every other step here.
   - Lead: overwrite `logs/lead/handoff-current.md` (running jobs with log paths, lanes and owners, next items in
     order, what waits on the owner). Name the watches a new session
     must arm; the heartbeat follows `lead-loop`, "Heartbeat".
   - Worker: update your lane's memory file (anything longer than a short note goes in `logs/lead/handoff-<lane>.md`,
     named in that file and in its `MEMORY.md` line), then tell the lead by `SendMessage` what you hold and what is open
     (load it with `ToolSearch("select:SendMessage")`; the lead's name is in `ListAgents`).
5. Delete memory bullets this session made stale. For STATE.md, edit in a detached worktree off `origin/main`, run
   `tests/unit/test_doc_schema_numbers.py` and `tests/unit/test_rebuild_preconditions.py`, and commit only that file,
   or list the stale bullets for the lead.
6. Answer in one line first: safe to clear, or not and why. Safe means every commit not on `origin/main` is on a pushed
   `wip/` branch, everything uncommitted is listed, every detached job you launched has a named owner watching its
   result line (log path in the handoff or the message to the lead; your own waiters and monitors die on clear), and
   every claim is recorded. Then what was deleted and what is nominated. Then what a new session types (`/cto` or
   `/senior-dev`).

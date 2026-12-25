# Sweep mode (owner 2026-12-24)

Finds what to delete, merge or rewrite in code and plans, in rounds, until a goal is met. Not the counted IC sweep.

Trigger: a todo in the `.planning/todos/PRIORITIES.md` critical path closes, or a phase completes. The lead briefs one
subagent (`model: opus`) to follow this file, one sweep at a time, with three inputs: the goal line, the hotspot list from `.venv/bin/python tools/code_health.py`, and the output of
`git log origin/main --grep='^renaissance-sweep'` (earlier rounds and dropped findings).

Goal line: `<todo or objective id>: <end state>, proven by <command or file>`. A todo close takes the first open critical-path todo with fewer than three rounds in the log; a phase close takes
the highest-priority active objective in `.planning/OBJECTIVES.md` with fewer than three, so architecture gets looked
at. For either, if it states no end state and
proof, the lead writes them into the todo first. If none has rounds left, there is no sweep. A todo filed by a sweep is
neither a trigger nor a goal. The owner or lead may name another todo or an objective in `.planning/OBJECTIVES.md`.

Review (the subagent): read only: no edits, jobs, database writes or large database reads, and no read of returns, IC, selection or book
results, a held-out sample or a forward span. Judge the goal line from output already recorded; if its proof needs a
job or a counted read, it is unproven until that output exists. Start from what the goal's remaining steps touch, run each candidate through "Pass, in order" in `SKILL.md` beside this file, and search `pending/` and `deferred/` for it first, and run `.venv/bin/python tools/todo_claims.py --built <n>` on the
goal's todo, since work on an `origin/wip/*` branch counts as filed. In place of the "Output" section there, return whether the goal line is proven, then zero
to five findings, ranked by how directly each shortens the path to a counted test or protects its integrity. Each has:

- the file and line evidence;
- delete, merge or rewrite, and what goes away (on an owner-filed item, a nomination for the owner);
- how it moves the goal line;
- the check that will show it is done.

Leave out a finding that does not move the goal line, is already filed, or loosens a guard, gate, hold or threshold.

Record (the lead): keep or drop each finding. A kept one follows the filing rule in `.planning/PLANNING-SYSTEM.md` (a
line in an open todo before a new one). The commit body (`git commit --only --allow-empty` if no file changed; without `--only` it also commits
whatever a peer has staged) carries these lines, and
nothing else tracks the sweep:

    renaissance-sweep: <goal id> round <n>/3, <kept> kept, <dropped> dropped
    renaissance-sweep-kept: <todo id or path>: <finding>
    renaissance-sweep-dropped: <path>: <finding>; <reason>

A dropped finding is raised again only with evidence its reason did not consider.

Loop: devs fix under the Done-Coding SOP; when the round's fixes have landed, or at the next trigger if that comes first, the lead runs
the next round. An unlanded fix stays an ordinary todo and never holds a sweep open. Stop at the
first of:

1. the goal line is proven;
2. a round keeps nothing that can be fixed now (a finding that waits on a frozen window, a hold or the owner stays an
   ordinary todo, and the loop does not wait for it);
3. the goal has had three rounds, counted from the log across triggers; the lead reports what is still open.

A sweep and its fixes never delay critical-path work or take a lane from it, unless the lead shows that a finding
blocks it.

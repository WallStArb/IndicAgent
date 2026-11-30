---
status: pending
objective: O3
priority: P3
filed: 2026-11-29
source: harness retro 2026-11-29 (todo 685), signal 3
owner: lead
claimable: true
claimed_by: indicagent-7a
claimed_at: 2026-11-30T21:57:17+00:00
---

# Flag a pending todo whose cited work is already on main

## What

Twice on 2026-11-29 a pending todo described landed work as open: todo 614 rows 9 and 11 said READY
on a branch whose commits (7bb84a7ba, c4504e30b) were already on main, and todo 603 steps 1 and 5
were briefed as new work though da2f91042 had landed them on 2026-11-09. The lead briefed a worker
on the stale text, and the worker found it.

## Scope

1. A unit test (or a `tools/todo_claims.py` mode the test calls) that scans pending todos and the
   PRIORITIES rows for short shas next to a "ready", "unpushed", "on branch" or "wip" phrase, and
   fails when such a sha is an ancestor of origin/main.
2. No network: read the local refs; a sha the clone does not know is reported, not failed.
3. A planted fixture of each case (the ready-but-landed sha, an unknown sha, a landed sha cited as landed).

## Done when

The check runs in the unit suite and fails on a planted ready-but-landed row.

## Prediction

Zero briefs on stale todo text in the month to 2026-12-29 (retro check date 2026-12-13).

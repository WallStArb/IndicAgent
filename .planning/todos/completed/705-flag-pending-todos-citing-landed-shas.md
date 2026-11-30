---
status: completed
objective: O3
priority: P3
filed: 2026-11-29
source: harness retro 2026-11-29 (todo 685), signal 3
owner: lead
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

## Closure 2026-11-30 (indicagent-7a)

Built as scoped. `tools/todo_claims.py` gains `landed_citations` (and `--landed` on the command line), and `tests/unit/test_todo_priorities_link_integrity.py::test_no_todo_cites_a_landed_commit_as_open_work` runs it over every pending todo and PRIORITIES.md in the unit suite.

- What counts as an open citation: a short sha (7 to 40 hex digits, at least one letter and one digit) in a sentence that says ready, unpushed, not pushed, on a branch or wip (the word, not a `wip/` branch name). Hard-wrapped prose is joined first into blocks (a paragraph to its blank line, a list item, a table row), and a sentence ends at '.', '!' or '?' or a table cell border; the sha is reported on its own line.
- What exempts it: a sentence that also calls the work landed ("landed", "after landing", "merged", "reached main", "already on main", "is on main", "on main as", "fixes"), or a sha cited as a base or a predecessor ("on origin/main 00b49fc9f", "rebased on", "based on", "off origin/main (...)", "branched from", "onto", "from", "follow-up to").
- Landed means an ancestor of the main this tree is built on, merge-base(HEAD, origin/main) (HEAD when there is no origin/main), and not reverted there. A tree behind origin/main is judged on its own base, so it never goes red for text a later main commit fixed. Todo 588 cites aad05bea7, which reached main and was reverted by 2ba4455d3, and the check passes it.
- No network. A sha the clone does not know (a hex key such as 150d22633f3c) is listed by `--landed`, never failed. A shallow clone, or a directory git cannot read, raises rather than passing with every sha unknown. CI's unit job checks out with fetch-depth 0, so it has the history and origin/main.
- Not caught: a wip commit that lands after a rebase gets a new sha, so text calling the old sha ready passes. A patch-id match (`git cherry`) would catch it; left out until a stale brief of that shape is seen.

Tests in `tests/unit/tools/test_todo_claims.py` plant each case in a throwaway git repo: the ready-but-landed sha in a todo and in a PRIORITIES row (flagged), an unknown sha (reported), a landed sha cited as landed, a history sentence ("said READY after landing"), a base sha, open work that is open, a reverted commit and a hex key (all pass), per-sentence judging, a hard-wrapped sentence each way, list items as blocks, six base and predecessor phrasings from the review, the merge-base ref on a tree behind origin/main, and the shallow-clone refusal. Each rule was mutation-checked: removing any one of them fails a test.

On main at the build (9d72bdaf6) the check finds no landed citation. Building it found three near misses that shaped the rules: the reverted aad05bea7 in todo 588, "reached main" in 588's history of that revert, and a 584 sentence whose "LANDED" sat before a semicolon. The independent review (a subagent of indicagent-7a) found the merge-base, wrapping and base-phrase false positives; all three are fixed with planted cases.

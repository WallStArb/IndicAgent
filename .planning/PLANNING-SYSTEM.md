# Planning System Guide

Where each kind of planning fact lives, and how an idea, a plan and a todo begin and end.

---

## Objectives (above the backlog)

**File:** `.planning/OBJECTIVES.md` (owner ruling 2026-11-27)

The owner gives the system objectives; the lead turns each into todos and phases and assigns or spawns the workers.

- The owner writes OBJECTIVES.md: each objective has an id (`O1`, `O2`, ...), an outcome, a measurable done-criterion, constraints and vetoes, a priority, a status and its source. The lead proposes a new or changed objective in a commit for the owner to confirm; it never invents one.
- Every todo names the objective it serves: `objective: O<n>` as a top-level key of its line-1 frontmatter. Required on every todo numbered above 687 (the highest number when the layer landed, `OBJECTIVE_REQUIRED_AFTER` in `tools/todo_claims.py`), optional on older ones, and checked wherever it is set. A todo that serves no objective is a question for the owner, not a todo.
- Enforced by `tests/unit/test_todo_priorities_link_integrity.py` through `tools/todo_claims.py`: ids unique in OBJECTIVES.md, one `objective:` line per todo, its value an id of the table.

---

## One fact, one home

Ideas and concepts are what we keep; plans are disposable and change (owner 2026-12-26). Each kind of fact is written in
one file; the others link to it and never restate it.

| Fact | Home |
|---|---|
| Goals, done-criteria, key results | `OBJECTIVES.md` |
| The plan and all order: dated table, ranks, later milestones | `todos/PRIORITIES.md` |
| Position, holds and standing rulings | `STATE.md` |
| A piece of work: scope, steps, boxes | its todo |
| An idea to test: status, looks, link | its row in the [hypothesis queue](../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md); reasoning in `docs/ideas/` |
| A platform idea | [the blueprint](../docs/ideas/platform-blueprint.md) |
| Looks charged and counted results | `docs/plans/methodology-change-ledger.md`, `research_run` |
| Phase goals and plan boxes | `ROADMAP.md` |

No static planning doc carries a live-progress snapshot (percent, count, ETA): say "in progress" or "complete as of
DATE" and point at `STATE.md`. Being unblocked makes a phase eligible, not important: rank by reward and risk, not by
the dependency graph alone. A plan that names a ROADMAP phase number is no registration; the ROADMAP entry lands in the same
commit.

`logs/lead/` is scratch and private notes. Evidence may be cited there; an order, a ruling or an idea is never held only
there. `tests/unit/test_planning_one_home.py` holds what a test can see; its `HELD` numbers only go down.

---

## An idea

- A new idea is a row the same turn, status `not started`. There is no inbox.
- Statuses: `not started`, `drafted`, `filed`, `running`, `read`, `parked`, `dropped`. The commit that changes the
  state changes the row. A row that is parked or dropped says why, with its screen date or ledger entry.
- A row is never deleted. Merged ideas share one row that names what it absorbed.
- Reasoning goes in `docs/ideas/idea-notes.md`, or its own file when long. It holds no status and no order.
- An owner idea is marked "(owner)" and is dropped only on the owner's word.

---

## A plan

- A plan (`docs/plans/YYYY-MM-DD-<topic>-plan.md`) is live while an open todo, PRIORITIES, ROADMAP or STATE links to it.
- The landing that finishes, replaces or abandons it also retires it: ideas to their rows, binding rules to
  `docs/foundation/` or a rule file, then stub or delete under `.claude/rules/doc-disposition.md`.
- An executed phase plan is deleted once its SUMMARY exists and nothing open cites it. Once the phase's open items have
  a home (a todo or a queue row), its research, pattern, summary and evidence files go too (owner 2026-12-31). What stays:
  battery files, counted-look results and their disclosures, open plans, and any file that code, a migration, a ledger, a
  preregistration or a summary card cites (stubbed if long, by `.claude/rules/doc-disposition.md`). A live doc's citation,
  open plans included, is repaired before the file goes. A completed phase directory drops its `-planned` suffix in the same session.

### Preregistration drafts

A draft of a counted test lives here as `docs/plans/YYYY-MM-DD-<topic>-prereg-draft.md`
(`tests/unit/test_prereg_drafts.py` enforces the rules below).
- A `Status:` line in the first lines, its first word `DRAFT` (with the date, `unapplied`). A draft may be `PARKED`; once filed the status
  moves to `ADOPTED`, `REGISTERED`, `COUNTED` or `VOIDED` with the ledger entry that governs.
- Every number not read from a named file is marked `TO FILL`. A draft past DRAFT has none left, and has a section whose
  heading names its looks (the series it adds to the count, and where they enter).
- Prior looks are read from the ledger (`docs/research/construction-verdict-ledger.md`, `docs/plans/methodology-change-ledger.md`)
  and disclosed with `informed_by`; a look taken before filing is a counted attempt, never a quiet one.
- An independent opus review reads the draft before it is filed; a register todo carries the filing.
- An unfiled draft is linked from its queue row. A parked one keeps its text; it moves to `docs/plans/archive/` only if
  nothing immutable cites it.

---

## A todo

A todo has a known problem, a known solution and steps to do. Without steps it is an idea, so it is a row.

- Frontmatter on line 1: `objective`, `priority`, `filed`, `source`, and `claimable` when the lead sets it. The folder is
  the status.
- `deferred/` needs `gate:`, naming the open todo, event or date that reopens it. A gate that has been met moves the todo
  back or closes it.
- Numbers are sequential and never reused.

### Filing rule (retro 2026-12-03)

Todo churn (`tools/todo_churn.py`): 39% of the todos filed in November closed the day they were filed
and 57% within a day. Those were one-commit changes that paid for a file, a PRIORITIES row and a claim.

- Work that is unfrozen and takes under about an hour is done in the current commit. Name the finding
  in the commit body; no todo. A review nit follows the same rule.
- A finding that waits on a frozen window (a live run, the recorder freeze, the next re-pin batch) is
  one checklist line in that window's umbrella todo (the open re-pin umbrella; none open: file one), not its own file.
- A todo is for work that needs its own session, a gate or an owner decision, or that more than one
  session must coordinate on. "Capture immediately" means a line in the right place the same turn: the
  fix, the umbrella checklist, or a queue row.
- Numbers are never reused or reassigned (1,000+ files cite them); consolidate by merging into a
  survivor and deleting the rest, naming the survivor in the closure note.
- Retro signal: same-day close share from `tools/todo_churn.py`, read beside critical-path landings.
  Target: below 15% by 2026-12-31; if it has not moved, the rule is replaced, not argued.

### Removal rule (owner 2026-12-13)

The backlog is refined as work goes, so it shrinks: 88 open on 2026-11-15, 130 on 2026-12-13.

- A landing that closes, supersedes or makes a todo irrelevant deletes that todo and its PRIORITIES
  row in the same commit. Git holds the history; an idea worth keeping goes to its home.
- A landing that resolves a gate also updates every todo, plan or ledger note that names it as a blocker,
  todos in `deferred/` included (frozen or append-only text gets an appended note, never an edit).
- A todo that cannot change a counted result, a gate, a run start, a shared write or a live service,
  and that no one plans to do, is deleted. One blocked by a named gate, or an owner idea not being
  done now, moves to `deferred/`. Causal and lookahead bugs are neither.
- Todos of one workstream merge into one survivor.
- Weekly, the lead triages every open todo: done (proved from code or git), stale, drop, merge,
  defer, close now, or keep with a priority and next action, and reads every deferred gate and every plan in `docs/plans/`
  that is not a record: met, dead or finished ones are closed that day. P3 rows untouched for 30 days are
  deleted unless the triage states why they stay. Causal, lookahead, data-integrity and gate defects
  are never deleted for age.
  - Trigger (owner 2026-12-31, a weekly cadence to review and act on open items): the lead's heartbeat
    (`tools/harness_signals.py --lead-idle`) prints `TRIAGE DUE` from the date in `PRIORITIES.md`; the triage's commit moves it to the
    first Monday after both that date and the day it ran (the line is on UTC, so it appears Sunday evening in New York).
  - It also reads each `## From N` section inside a merged todo: done, stale or due, the same as a todo of its own.
  - It ends with a short note to the chief: closed, added, re-ranked, stuck and why.
- Retro signal: open count at most the previous week's, read with the deferred count so that moving
  a file is not read as progress. Target: under 90 open by 2026-12-20.

### Claiming a todo (idle workers)

An idle worker session claims light work itself instead of waiting for the lead.

- Who marks work claimable: only the lead, by adding `claimable: true` to a todo's frontmatter. It fits a todo that is light, outside every pin closure (no module a live or resumable run imports), needs no heavy job and no owner ruling. Heavy, pinned or owner-ruled work stays lead-assigned.
- A claimed todo is unavailable: a todo carries at most one `claimed_by` line, and a claim commit only adds the two fields to an unclaimed todo; it never edits or replaces someone else's claim (only its holder or the lead changes it; this is procedure, since one valid line after an overwrite looks like any other claim).
- How to claim: `git fetch --prune`, run `.venv/bin/python tools/todo_claims.py --built <number>` (exit 1 means the todo is closed or has work on an `origin/wip/*` branch, a partial landing included: do not start it, ask the lead), check that the todo on `origin/main` has no `claimed_by`, then in a detached worktree off `origin/main` (never on the shared checkout's main) add `claimed_by: <your ListAgents name, without the [ref]>` and `claimed_at: <UTC ISO time, e.g. 2026-11-27T08:00:00+00:00>` as top-level keys of the frontmatter block that starts on line 1 (a claim field anywhere else is no claim), commit only that file and `git push origin HEAD:main`. If the push is rejected, drop your commit and start again from the fetch; never rebase or merge a claim, since resolving that conflict is how two names end up on one todo.
- How to renew or release: a holder still on the work after three days rewrites `claimed_at`; a release removes both fields (finished work closes the todo instead, and a todo in `deferred/` carries no claim). A claim whose `claimed_at` is more than three days old is stale and is released by its holder or the lead. A claim whose holder is no longer a live session is orphaned and reported at once by the same tool; the lead releases it.
- Landing: every claimed landing still passes the Done-Coding SOP, is reviewed by an independent reviewer session and is reported to the lead with its sha and that reviewer's session name. Timer-run code is still edited only in a detached worktree off `origin/main`.
- Enforced by `tests/unit/test_todo_priorities_link_integrity.py` through `tools/todo_claims.py`: claim fields only as top-level keys of the line-1 frontmatter, one of each, only on a pending `claimable: true` todo, `claimed_by` a session name as ListAgents shows it, without the [ref], `claimed_at` in UTC and not in the future. Staleness is not tested, so an abandoned claim never turns an unrelated worker's suite red: `.venv/bin/python tools/todo_claims.py` lists every claim with its age and exits 1 on a stale or broken one, and the lead runs it in the orient step (1) of every lead-loop cycle and releases or reassigns what it flags.

### Spawning workers (lead)

The lead starts its own headless worker sessions with `scripts/ops/spawn_worker.sh` instead of waiting for the owner to open one.

- Which path: a lead-assigned lane that needs a session of its own and no idle session can take it: spawn. Light work marked `claimable: true`: an idle session claims it. A bounded read, search or review inside the lead's own task: a subagent.
- How: `scripts/ops/spawn_worker.sh --name <name> --todo <N> --brief <file> --model <model> --permission-mode <mode>`. It creates a detached worktree off `origin/main` (`../indicagent-wt-<name>`), runs `claude -p` with the brief on stdin, detached with `setsid`, logging to `logs/agents/<name>.log`, and appends the worker to `logs/agents/workers.jsonl` (append-only). `--list` shows every worker not yet reaped; `--reap` removes the worktree (and its local branch, when merged) of a finished worker once no process runs in it, it is clean (ignored files count, bar tool caches), unlocked and every commit on it has landed on `origin/main`. The registry lives in the primary checkout; one lock serialises spawn and reap.
- Capacity gate: it refuses when the brief lacks one of the seven parts, the todo is not pending on `origin/main`, is claimed or already has a live worker, the name is taken, the live workers reach `infra.spawn_worker.max_workers`, or MemAvailable is under `infra.spawn_worker.mem_margin_gib` plus, while a heavy job is live, the largest `infra.run_guarded.mem_floor_gib.*` floor. A missing APR key refuses (migration 625).
- Permission mode: there is no default. A headless worker cannot answer a prompt, so what it may run is set by the mode and the settings the owner chooses; no session picks a wider mode for itself or a peer (harness SOP guards). Owner ruling 2026-11-28: spawned workers run with `--permission-mode bypassPermissions`, the mode the interactive sessions use; the brief's boundaries and the gates contain the worker.
- A spawned worker's landing is reviewed independently like any other (Done-Coding SOP, suite exit code), and the lead reaps it after the landing.
- Usage budget (lead review of 9c6813fa0): the binding limit on 2026-11-27 was the claude.ai usage cap (every session stalled at 11:50Z), not memory, and a spawned worker spends the same budget. Spawn only for a lane no idle interactive session can take; an idle session takes a claimable todo before any spawn; the lead counts live sessions plus spawned workers against the cap.
- Review before push: a worker's landing is reviewed independently before it is pushed, not after (9c6813fa0 landed first; not to be repeated).

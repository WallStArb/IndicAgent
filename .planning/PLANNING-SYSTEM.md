# Planning System Guide

How ideas, todos, roadmap, and phases relate and flow into each other.

---

## Objectives (above the backlog)

**File:** `.planning/OBJECTIVES.md` (owner ruling 2026-11-27)

The owner gives the system objectives; the lead turns each into todos and phases and assigns or spawns the workers.

- The owner writes OBJECTIVES.md: each objective has an id (`O1`, `O2`, ...), an outcome, a measurable done-criterion, constraints and vetoes, a priority, a status and its source. The lead proposes a new or changed objective in a commit for the owner to confirm; it never invents one.
- Every todo names the objective it serves: `objective: O<n>` as a top-level key of its line-1 frontmatter. Required on every todo numbered above 687 (the highest number when the layer landed, `OBJECTIVE_REQUIRED_AFTER` in `tools/todo_claims.py`), optional on older ones, and checked wherever it is set. A todo that serves no objective is a question for the owner, not a todo.
- Enforced by `tests/unit/test_todo_priorities_link_integrity.py` through `tools/todo_claims.py`: ids unique in OBJECTIVES.md, one `objective:` line per todo, its value an id of the table.

---

## One fact, one home

Each kind of fact is written in one file; the others link to it and never restate it (owner 2026-12-25, asking whether
the planning docs would drift).

| Fact | Home |
|---|---|
| Goals, done-criteria and key results | `OBJECTIVES.md` |
| Milestone order, done-when and blockers | `ROADMAP.md` |
| Todo order | `todos/PRIORITIES.md` |
| Current position and standing rulings | `STATE.md` |
| A piece of work: its scope, steps and boxes | its todo |

`tests/unit/test_planning_one_home.py` holds that STATE and ROADMAP do not wait on a completed todo, that every todo
ROADMAP names has a file, and that STATE stays within its line budget: a new position replaces an old one.

---

## The Five Layers

```
Observation / Inspiration
        │
        ▼
  .planning/IDEAS.md          ← quick capture, no commitment, no structure
        │
        │  (when worth fleshing out)
        ▼
  docs/ideas/<topic>.md       ← strategy, vision, research — NOT a todo
        │
        │  (when ready to execute: clear problem + solution)
        ▼
  docs/plans/<topic>-plan.md  ← implementation specs, dated, task breakdown
        │
        │  (when actionable and prioritized)
        ▼
  .planning/todos/pending/    ← scoped, actionable, will become a phase
        │
        │  (when prioritized into a milestone)
        ▼
  .planning/ROADMAP.md        ← milestone-ordered list of committed phases
        │
        │  (when ready to execute)
        ▼
  .planning/phases/phase-NNN/ ← PLAN.md files, execution, SUMMARY.md, VERIFICATION.md
```

---

## Layer 1 — IDEAS.md (Inbox)

**File:** `.planning/IDEAS.md`

A capture inbox and an index. No structure required, no commitment to act.

**Rules:**
- A new capture is one bullet under "New captures"; no frontmatter, no priority, no deadline
- A kept idea moves to its home (design and platform: `docs/ideas/platform-blueprint.md`; alpha and
  signal: the table in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`) or to its own
  `docs/ideas/` doc linked from the index, and the bullet goes

**When to add here:** Any time you have an idea worth not losing.

---

## Layer 2 — docs/ideas/ (Strategy & Vision)

**Directory:** `docs/ideas/`

Narrative docs for ideas worth thinking through. Not todos — some of these
are pure vision (TradeAgent, AegisAgent), some are research (renaissance principles,
regime-adaptive trading), some are architectural analysis (weakness assessment).

An idea doc does NOT mean the work is planned or committed.

**When to create a doc:** When an idea is complex enough that bullet notes won't capture it,
or when you want to think through design, tradeoffs, and priorities in writing.

**Contents:** Problem background, proposed approach, priorities, open questions, files affected.
Use Status frontmatter: `Idea`, `Research`, `Approved`, `Deferred`.

**Relationship to todos:** A todo may reference an idea doc (`files:` field), but an idea doc
does not imply a todo exists. Many idea docs will never become todos — they're strategy
reference or vision that may never ship.

---

## Layer 3 — docs/plans/ (Implementation Specs)

**Directory:** `docs/plans/`

Implementation specs with task breakdowns, migration strategies, and execution plans.
When `docs/ideas/` research has a clear implementation path, write it here as a dated plan.

**When to create docs/plans/:**
- When `docs/ideas/` research has a clear implementation path
- Before creating a phase — write the plan first
- When you need to sequence tasks and estimate effort

**Contents:** Task breakdown, migration strategy, testing approach, rollback plan.
Dated format: `2026-MM-DD-<topic>-plan.md` (e.g., `2026-05-04-structural-zone-engine-plan.md`)

**Relationship:**
```
docs/ideas/<topic>.md (research) → docs/plans/2026-MM-DD-<topic>-plan.md (spec) → .planning/todos/NNN-<topic>.md (actionable)
```

**Preregistration drafts.** A draft of a counted test lives here as `docs/plans/YYYY-MM-DD-<topic>-prereg-draft.md`
(`tests/unit/test_prereg_drafts.py` enforces the rules below).
- A `Status:` line in the first lines, its first word `DRAFT` (with the date, `unapplied`). A draft may be `PARKED`; once filed the status
  moves to `ADOPTED`, `REGISTERED`, `COUNTED` or `VOIDED` with the ledger entry that governs.
- Every number not read from a named file is marked `TO FILL`. A draft past DRAFT has none left, and has a section whose
  heading names its looks (the series it adds to the count, and where they enter).
- Prior looks are read from the ledger (`docs/research/construction-verdict-ledger.md`, `docs/plans/methodology-change-ledger.md`)
  and disclosed with `informed_by`; a look taken before filing is a counted attempt, never a quiet one.
- An independent opus review reads the draft before it is filed; a register todo carries the filing.

**Key distinction from `docs/ideas/`:**
- `docs/ideas/` = Research, vision, exploration (may never ship)
- `docs/plans/` = Implementation specs, task breakdowns, ready to execute

---

## Layer 4 — .planning/todos/pending/ (Actionable Backlog)

**Directory:** `.planning/todos/pending/`

Scoped, actionable items. A todo means: we know the problem, we know the solution,
and this will eventually become a phase. It is a commitment to act — just not yet.

**Format (Renaissance-grade frontmatter):**
```markdown
---
**Created:** YYYY-MM-DD
**Area:** intelligence | infra | ml | data | operations | ui | tooling
**Type:** bug_fix | improvement | optimization | new_feature | refactor | tech_debt
**Priority:** P0 | P1 | P2 | P3 | P4
**Effort:** ~4 hours | 1-2 days
**Benefit:** What value this delivers (one-line)
**Risk:** low | medium | high (with brief context)
**Gate:** After XXX complete | None
---

# NNN — <title>

## Problem
<What's broken or missing — specific and observable>

## Solution / Fix / What / Why
<Implementation details — specific enough to become a plan>
```

**Frontmatter fields explained:**
- **Created** — Age tracking. A 6-month-old P2 deserves scrutiny.
- **Area** — Domain filtering. "Show me all intelligence todos."
- **Type** — What kind of work. Determines code review focus.
- **Priority** — P0 bugs before P3 features. P0/P1 = blockers; P2 = next milestone; P3/P4 = backlog.
- **Effort** — Expected cost. Know before you start.
- **Benefit** — Payoff. Why do this at all.
- **Risk** — Danger level. Affects review rigor and rollback planning.
- **Gate** — Dependencies. What must complete first.

**Numbering:** Sequential (`018-topic.md`). Don't renumber when todos complete; a closed todo is deleted (Removal rule).

**When to create a todo:** When an idea has a clear problem statement and solution scope,
and you intend to execute it within the next 1-3 milestones.

**Key distinction from idea docs:** A todo has a defined problem + solution. An idea doc
may just be exploration or vision without a clear "do this" action.

---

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

---

## Layer 5 — ROADMAP.md + phases/ (Committed Execution)

**Files:** `.planning/ROADMAP.md`, `.planning/phases/phase-NNN/`

The roadmap organizes committed phases into milestones. A phase on the roadmap means
it is planned for a specific milestone and will be executed.

**Flow from todo → roadmap:**
1. Todo is prioritized during milestone planning
2. It gets a phase number and added to the relevant milestone in ROADMAP.md
3. `/gsd-plan-phase` creates the `phases/phase-NNN/` directory with PLAN.md files
4. Execution produces SUMMARY.md per plan and VERIFICATION.md for the phase
5. Todo is deleted from `pending/` (Removal rule)

**STATE.md** tracks the current active phase and overall milestone progress.

**Archiving rule (added 2026-08-11, after the gap it closes let 8 completed phase dirs and 6
completed `docs/plans/` docs drift unarchived for weeks):**
- **Phase directories** (`.planning/phases/NNN-slug/`) are created with a `-planned` suffix
  while unstarted. The moment ROADMAP.md marks the phase ✅ COMPLETE, rename the directory to
  drop the `-planned` suffix in the same session — `git mv`, then fix any internal
  self-references (frontmatter `phase:` fields, `@`-includes, "create X when done" pointers)
  that cite the old path. Do not defer this to a later cleanup pass; it accumulates silently
  because nothing else forces it.
- **`docs/plans/` root files** move to `docs/plans/archive/` once the plan's own stated
  verdict/decision is final and the phase(s) it fed are ROADMAP.md-complete. A plan doc with
  unresolved checkboxes, an explicit "not yet implemented" status line, or no stated verdict at
  all stays at root even if it's old — age alone is not a completion signal. `git mv`, then fix
  any cross-references to the old (non-archive) path the same way as phase directories above.

---

## Decision Guide

| Situation | Action |
|-----------|--------|
| Flash of insight, half-formed thought | Add bullet to `IDEAS.md` |
| Interesting pattern or technique worth remembering | Create `docs/ideas/` doc |
| Architectural vision not on roadmap yet | Create `docs/ideas/` doc, link it from the `IDEAS.md` index |
| Clear problem + solution, will build eventually | Create `todos/pending/` entry, reference idea doc (see Filing rule) |
| Research ready to execute as implementation plan | Create dated plan in `docs/plans/` |
| Todo is ready to schedule this milestone | Add to `ROADMAP.md`, assign phase number |
| Phase is planned and ready to execute | Run `/gsd-plan-phase` |

### Filing rule (retro 2026-12-03)

Todo churn (`tools/todo_churn.py`): 39% of the todos filed in November closed the day they were filed
and 57% within a day. Those were one-commit changes that paid for a file, a PRIORITIES row and a claim.

- Work that is unfrozen and takes under about an hour is done in the current commit. Name the finding
  in the commit body; no todo. A review nit follows the same rule.
- A finding that waits on a frozen window (a live run, the recorder freeze, the next re-pin batch) is
  one checklist line in that window's umbrella todo (the open re-pin umbrella; none open: file one), not its own file.
- A todo is for work that needs its own session, a gate or an owner decision, or that more than one
  session must coordinate on. "Capture immediately" means a line in the right place the same turn: the
  fix, the umbrella checklist, or `IDEAS.md`.
- Numbers are never reused or reassigned (1,000+ files cite them); consolidate by merging into a
  survivor and deleting the rest, naming the survivor in the closure note.
- Retro signal: same-day close share from `tools/todo_churn.py`, read beside critical-path landings.
  Target: below 15% by 2026-12-31; if it has not moved, the rule is replaced, not argued.

### Removal rule (owner 2026-12-13)

The backlog is refined as work goes, so it shrinks: 88 open on 2026-11-15, 130 on 2026-12-13.

- A landing that closes, supersedes or makes a todo irrelevant deletes that todo and its PRIORITIES
  row in the same commit. Git holds the history; an idea worth keeping goes to its home or in as a new capture (`IDEAS.md`).
- A landing that resolves a gate also updates every todo, plan or ledger note that names it as a blocker,
  todos in `deferred/` included (frozen or append-only text gets an appended note, never an edit).
- A todo that cannot change a counted result, a gate, a run start, a shared write or a live service,
  and that no one plans to do, is deleted. One blocked by a named gate, or an owner idea not being
  done now, moves to `deferred/`. Causal and lookahead bugs are neither.
- Todos of one workstream merge into one survivor.
- Weekly, the lead triages every open todo: done (proved from code or git), stale, drop, merge,
  defer, close now, or keep with a priority and next action. P3 rows untouched for 30 days are
  deleted unless the triage states why they stay. Causal, lookahead, data-integrity and gate defects
  are never deleted for age.
- Retro signal: open count at most the previous week's, read with the deferred count so that moving
  a file is not read as progress. Target: under 90 open by 2026-12-20.

---

## What Doesn't Belong

- **todos/pending/** is not a wishlist. If there's no clear solution or no intention to build
  within 2-3 milestones, it belongs in `docs/ideas/` or `IDEAS.md` instead.
- **docs/ideas/** is not a phase plan. No PLAN.md-style task breakdowns go here.
- **IDEAS.md** is not a structured backlog. Keep it loose — that's the point.
- **ROADMAP.md** is not a speculative list. Only committed phases with known milestone targets
  belong here. "Maybe someday" goes in the todo or idea layers.

---
objective: O2
gate: "the 442 counted read (owner 2026-12-24 moved the whole window after it)"
priority: P3
filed: 2026-12-23
source: owner 2026-12-23 (STATE.md, strategic plan)
claimable: false
---

# Approved security hardening steps and per-writer database roles

## What it gets us

The owner approved the hardening steps on 2026-12-23. Step A is done. Steps B and C follow the lead's local, gitignored
runbook (`logs/lead/security-bc-runbook-1223.md`), which holds the details; none are repeated here because this
repository is public. The database also enforces one writer per table (ROADMAP plan 187-17).

## Order and gates

Gate: the 442 counted result is read (owner 2026-12-24, relayed by the chief: "ok keep pushing", to moving the whole
security window after it); then a quiet window between heavy runs.

## Done when

Each step in the private runbook is verified, and 187-17's success criteria are met.

## Hardening window

- [ ] Run the first window and verify each step.
- [ ] Run the deferred parts after the 442 read, with their code change. A held local branch: see the
      private runbook.
- [ ] Owner steps listed in the runbook confirmed done.
- [ ] Owner step on the standby: create its host settings file before the next hand install of `production/standby`
      (commands in `logs/lead/handoff-744284-1223c.md`).

## ROADMAP 187-17: one database role per writer

Full plan, risks and test plan:
[187-17-PLAN.md](../../phases/187-research-core-recipe-book-selection-construction/187-17-PLAN.md) (re-planned
2026-12-16, effort 2 to 3 days).

- [ ] Steps 1 to 3 (generator from `docs/foundation/layer-map.md` with `--diff`, migration applying roles and grants,
      integration test that a writer role is refused a table it does not own): additive, no owner confirmation.
- [ ] Step 4, moving services to their roles one unit at a time with auto-revert: the owner confirms it, typed in the
      lead window. Never during a heavy run.
- [ ] Step 5, close: no service connects as postgres except named deferred lanes, each with a dated exception and a
      todo.

Old text: `git show fe1ec86f3:.planning/todos/deferred/833-approved-security-hardening-steps.md`.

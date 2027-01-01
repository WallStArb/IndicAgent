---
name: renaissance
description: Pressure-test a design, diff, todo or question against the project's design charter and give one verdict. The owner runs it as /renaissance [target]. The lead runs its sweep mode through a subagent when a critical-path todo or a phase closes.
disable-model-invocation: true
---

# Renaissance review

Target: the arguments. With none, the proposal or work currently under discussion in this session. `sweep [goal]`
selects sweep mode: follow `sweep.md` beside this file.

The charter is `CLAUDE.md` ("Design mindset", "5-Step mandate", "Research invariants"). This skill applies it; it does
not restate it. Judge as a council of senior quantitative architects and engineers would, on evidence from the code and
data: open the files the target touches before judging them.

## Pass, in order

1. Requirement: who needs it, and does it shorten the path to a counted test or protect its integrity? If neither, say
   "not now" and stop.
2. Musk: delete, then simplify, accelerate, automate. Name what gets deleted before proposing anything new.
3. The four design questions: survives 10x volume, what fails silently or adds hidden bias, does the DAG still hold,
   which manual step goes away.
4. Reuse: find the existing module that already does part of it.
5. Research or statistics work only: `.claude/rules/research.md` (counted looks, executable returns, controls are never
   members) and the determinism proof, which is `.venv/bin/python tools/gate.py` (full rule: `.claude/rules/research.md`).
6. Preregistration draft only: every look declared and counted (series count, where it joins the StepM universe, prior
   looks read from the ledger and disclosed with `informed_by`), no `TO FILL` past DRAFT, the sign and horizon fixed before
   any return is read, costs outside the test statistic, a register todo for the filing.

When a defect could move a result, a gate or a shared write, get an independent check from a subagent with `model: opus`.

## Output

- Verdict first: build, change, not now or drop, with the one reason. A "drop" on an owner-filed item is a nomination
  for the owner, not a retirement.
- Delete list.
- What fails silently, and the check that would make it loud.
- What you did not verify.

One recommendation, not a menu. "It is already right" is a valid verdict; do not invent findings.

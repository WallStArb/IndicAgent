# Rehearse before certify: design

Date: 2026-12-24. Status: approved by the owner, typed in the lead window about 11:00 EST: "ok lets make these
refinements/changes - refacotr as needed - make the process Jim Simons and Renaissance grade. Use Opus and superpowers
as needed". Reviewed by Opus the same day (`logs/lead/rehearse-design-review-opus-1224.md`); its five changes are
folded in below. Nothing built.

## Why

The 442 book needed three fixes above certified code: split-segment columns refused at S2, the ledger recipe pointer and
vocabulary row were missing, and `dividend_yield` fell under its coverage floor. Each was found only when real data or
the real ledger path first ran, after the batteries had certified the code. The owner added the same morning: "We also
need to fix/correct our dividend data if you are planning to use it as a feature".

## Goals and non-goals

Goals: a defect that real data or the real record path can trigger is found before any battery or pin; data rules are
applied by code, never decided after a number is seen. Non-goals: no change to any bar for calling a result an edge; no
change to what counts as a look.

## Parts

1. Rehearsal: a new script, `rehearse_book.py` under `scripts/research/`, calling the real `runner.run_book(mode="real")` against a scratch
   database it creates itself (it takes no ledger DSN). Live input connections are read-only. Behaviour changes only
   through one pinned substitution list: both residual arrays (`bar` and `fwd`) become seeded noise on their own gap
   masks, so no real return reaches any test statistic (noising the target alone leaks through the lag term structure); no
   battery-pass requirement; admission compares settings with the battery's config instead of a certificate; power runs
   2 replicates with the decision forced; the narrow tier picks its names and records, not raises, coverage shortfalls;
   it also records the E17 static-size verdict without its numbers, and refuses only when the check could not run (the
   narrow names are odd by choice). So that verdict at full width is not rehearsed, and the record says so. The full
   tier also records coverage shortfalls. The list as built is `SUBSTITUTIONS` in the tool, pinned by a test.
   The `select_books` read uses generated peer rows: real `d_s`, influence, t and p never arrive, and StepM does not run.
2. Steps, cheapest first: record checks (recipes, identities, vocabulary and recipe checks read-only against the live
   database, every member recipe distinct); narrow tier of about 300 names (split, dividend-gap, late-listed and
   delisted ones) from S0 to S8, the ledger and the read; full tier, the run's own shape bound and memory budget at the
   `book_run` worker key, then S0 and every input read at full width, reporting all shortfalls before failing. A nested `error` entry anywhere fails the run. Peak memory is recorded.
3. The record, `research/rehearsals/<book>_<key>.json`, is bound to the closure hash (of `run_spec`, `select_books` and
   the tool, family and battery modules listed as entries) and the spec hash; the snapshot hash is recorded, not gated.
4. Gate, after the 442 bind: `rehearsal_refusals` in `book_launch_check.py`, checked at the battery head and, the one
   that matters, at the book run.
5. Input qualification, before the member set is resolved (a drop changes the certified count). Reads inputs only, never
   a return; uses S0's own coverage count on the names `total_return` keeps, plus constant and duplicate columns; logs
   every drop and writes the frozen list. S0's refusal stays as the backstop.
6. Standing rule: "Nothing is certified until a rehearsal with no real results passes on that code. Data rules fixed
   beforehand apply without asking. A fix that loosens a rule after a number was seen still comes to the owner."
   Recorded in the ledger, `.claude/rules/research.md`, the counted-answer runbook and one `CLAUDE.md` line, reconciled
   with "compute over rehearsal" (that bans new rehearsals after a pin; this one comes before it).
7. After the 442 read, design only until then: extract `run_spec`'s context assembly, and split data loading out of the
   statistics code identity so a loading fix does not void a 35 h battery (with todos 820 and 844).

## Approaches considered

- A runbook checklist only: cheapest, but today's defects show a remembered step is not enough. Rejected.
- Rehearsal tool plus a gate that refuses (chosen): mechanized, small.
- Splitting the code identity first: removes reruns but finds no defect earlier, and it moves every pin while 442 is
  pending. Deferred to part 5.

## Constraints

Until the 442 read, only new files that no certified closure imports may land on main. Edits to existing pipeline files
stay on `wip/*`. Before each landing, merge with `d748d7092` in a scratch worktree and confirm persistent StepM
`65e35ba3...` and E17 key `fc1ee3dd...` are unchanged. The gate leaves
442's completed E17 certificate standing; Part C needs a passed rehearsal at 442's final head (lead ruling 2026-12-24).

## Acceptance

Planted split segments, a missing recipe pointer or vocabulary row, a coverage shortfall and identical member recipes
each fail the rehearsal. Two sets of real prices with the same masks and features give byte-identical outputs, and the
same test with `bar` left real fails. The substitution list equals a pinned set.

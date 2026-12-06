# Path to the first frozen book

Status: future state (owner 2026-12-05: the present goal is to find real edge; capital comes later, behind the OMS, PMS and the portfolio management arm). Written 2026-12-05 by indicagent-3b; it applies when the owner opens the capital phase.
It starts where `docs/plans/2026-12-04-post-alltf-ic-sequence.md` ends, at the counted answer per
timeframe. Not a preregistration: no look is charged and no book is chosen here. The lead keeps it
current.

Goal: the first selected book is frozen and accrues its forward span as soon as the counted answer
is read. A forward span only accrues for frozen books (unified design section 16), and a
power-dated test more than 3 years out refuses promotion (section 7.3.5). Calendar time is the one
resource no compute can compress, so everything the freeze needs is built while the corpus computes.

## What stands

- The counted answer is one StepM read over all 4,898 vintage_1 attempts (ledger 2026-12-04b). Its
  selection set is a candidate list for books, not a promotion.
- Design (sections 7.3.3 to 7.3.6): every book in the selection set runs forward in sealed shadow;
  the promoted book is chosen by pre-declared net expectation from the cost model; each book gets
  one confirmation on its own forward span.
- Code: no `BookTracker` or `BookPositionWriter` exists (the only mention is an API route), so
  today the forward span cannot start on the day a book is selected.
- Forward data: since the 2026-11-16 seam only the 1,529 active names are asked for bars. Canonical
  1d holds 1,514 names a session against 5,996 holdable members trading on 2026-11-18 (4,498 of
  them inactive), and the month-end membership build refuses until the catch-up lands (todo 650). A
  panel cannot run past the last built month-end, so a forward book stops in November 2026 without
  phase 2 of that todo.

## The chain

| # | Step | Waits on | State 2026-12-05 |
|---|---|---|---|
| 1 | The counted answer per timeframe: the final `select_books --battery` read over 4,898 attempts | the intraday records and their rechecks, the block-126 battery (post-alltf plan, steps 1 to 9) | `chain-scope-all`, armed after the tier load |
| 2 | Books from the selection set: each construction is an attempt (equal weight with in-fold signs; the costed variant once the cost model exists), then the S8 book test | step 1 and the heavy slot | the runner's S7 and S8 are built |
| 3 | Freeze: spec hash, code key, member list, the closed-list disclosure (todo 644), the confirmation test and its power-dated test date | step 2 | no freeze record is defined |
| 4 | Sealed shadow: the frozen book runs forward each night on the code that tested it, `BookPositionWriter` writes its positions, positions parity with research holds | the phase 188 minimum slice (todo 745) and the forward feed (todo 650 phase 2) | not planned, not built |
| 5 | Promotion: the book with positive net expectation at a conservative quantile | the first-cut cost model (todo 437) | P2, unscheduled |
| 6 | One confirmation on the promoted book's forward span, on the pre-registered statistic | the test date of step 3; the read guard (todo 536) | the hook awaits the owner's settings step |

## Build now, beside the compute

None of these needs the heavy slot or edits a pinned closure. Ordered by what delays the first
freeze most:

1. Phase 188 minimum slice (todo 745): `BookTracker`, `BookPositionWriter`, the sealed shadow and
   the positions parity test, in a detached worktree. The input is the frozen book the runner
   already emits (combiner weights, construction rule, horizon), so the slice does not wait for a
   candidate.
2. Forward feed (todo 650 phase 2): P2-1 is built on `wip/650-capture-universe`; P2-2 opens with
   gate G0, the batched-ask probe (`docs/plans/2026-12-02-alpaca-batched-ask-g0-measurement.md`),
   which waits on the owner's ruling (owner action sheet, section 11). Its design is
   `docs/plans/2026-11-29-batched-capture-and-forward-identity-design.md`.
3. First-cut cost model (todo 437): Alpaca commission is zero, so the terms are the sell-side fee
   and a spread validated on the tape slice.
4. The confirmation test design: the fixed-date power test of E16 and E17, or sequential
   confirmation (`.planning/IDEAS.md`, 2026-11-09). It is declared per book at the freeze, so its
   study, synthetic power check and ledger entry come before the first freeze.
5. Owner steps: the read-guard hook (owner action sheet, section 10) and the G0 ruling (section 11).

## What runs beside it

Families register in the order of `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`. A family
member that reaches a book goes through the same steps 2 to 6.

## Review focus

1. A freeze without its feed loses span: every night the capture set or the month-end build lags is
   a night no book accrues.
2. A confirmation rule chosen after the span is read is not a confirmation: the test is written at
   the freeze.
3. A shadow book read before its test date is a look at the forward span: `book_position` stays
   sealed, and the read guard's allow-list names the forward runner and the confirmation test only.

# Path to the first frozen book

Status: operative, rewritten 2026-12-23 as the single sequence (todo 826). One owner per question:
`.planning/STATE.md` says where we are, this file says what comes next, `.planning/todos/PRIORITIES.md`
ranks todos, `.planning/ROADMAP.md` lists phases. Not a preregistration: no look is charged and no
book is chosen here. The lead keeps it current. The capital phase (order, portfolio and execution
arms) stays future state (owner 2026-12-05).

Goal: the first selected book is frozen and accrues its forward span as soon as it is read. A forward
span only accrues for frozen books (unified design section 16), and a power-dated test more than
3 years out refuses promotion (section 7.3.5).

## What stands

- The 1d counted answer is read: 1,896 attempts, 62 selected (ledger 2026-12-16a). Selection is not
  a claim of edge.
- The next counted test is the combined-feature ridge book (todo 442). The owner waived the
  all-timeframe condition for it: it registers and is judged on the 1d attempts only.
- No look-charging step runs until the owner lifts the hold of 2026-12-22. His bar: the read script
  fixed and reviewed, the 442 path rehearsed uncharged, Part C passing, and a question to him first.
- Forward data: Alpaca pulls stopped (owner 2026-12-23). Massive daily files become the forward
  feed (todo 650); it is not built and the selection policy still ranks Alpaca from 2026-11-16, so no
  new canonical bars arrive until both change.
- No `BookTracker` or `BookPositionWriter` exists. The owner ruled the sealed forward test (todo 745)
  built now (2026-12-23).

## The sequence

One heavy slot; the lanes beside it use none. Sizes are estimates.

| # | Step | Size | Beside it |
|---|---|---|---|
| 1 | E17 certificate battery ends (about 2026-12-24) | running | cost model (437), Massive feed code (650), tape windows (830) |
| 2 | Security window (833), then the book smoke | small | the 442 outcome branches written: not selected; selected but too slow; strong |
| 3 | Dry S0 build of 442's exact panel at the bind commit: snapshot and memory only, no position, target or statistic. Declare the scope in writing first; a refusal is a finding, not a pin to edit | small | |
| 4 | Part C (about 35 h) | heavy | the simple-return net expectation rule; a count of member cells with no exit bar, by cause |
| 5 | Bind, migration 692, guard audit, registration entry, the owner lifts the hold, one run, one read | medium | todo 745 text (phase 188) |
| 6 | One push: 457, 824, 820, then `tools/gate.py` on the final head | small | |
| 7 | Data window: Massive splits (649), selection policy to Massive from 11-16 (650), derivation, post-read migrations (780) | medium | captures that expire with the Massive plan on 2027-01-09 (830, 836) |
| 8 | `book_eligible` and membership rebuild (837), then the batch of small key-moving edits (614) | medium | |
| 9 | Books from the selection set, families and the intraday program (584) | large | |

Proposed, not ruled: make the next counted book after 442 one that could be promoted, and run it
before the intraday program. It departs from the owner's every-timeframe order of 2026-12-03, so it
needs his yes; until then step 9 keeps that order (`docs/plans/2026-12-04-post-alltf-ic-sequence.md`).

Three dependencies fix the order:

- Step 6 moves the persistent StepM key. With todo 820's re-attestation, which needs the owner's yes,
  it needs no new Part C; without it, about 35 h more. Step 8 moves the key again
  (`universe_membership.py` is in the closure), so certify once, after step 8.
- The membership rebuild comes before any intraday pin, or the intraday run uses a universe about to
  be replaced.
- No raw 1d catch-up before the 442 read: a new split row plus the derivation timers can rescale
  history. Before the bind, check that the nightly derivation timers do not move 442's snapshot hash;
  if they do, hold them through the run.

## Book steps, for every book that is selected

1. Books from the selection set: each construction is an attempt (equal weight with in-fold signs;
   the costed variant once the cost model exists), then the S8 book test.
2. Freeze: spec hash, code key, member list, the closed-list disclosure (todo 644), the confirmation
   test and its power-dated test date.
3. Sealed shadow: the frozen book runs forward each night on the code that tested it,
   `BookPositionWriter` writes its positions, and positions parity with research holds (todo 745,
   forward feed todo 650).
4. Promotion: positive net expectation at a conservative quantile (cost model, todo 437).
5. One confirmation on the book's own forward span, on the pre-registered statistic, on the test
   date (read guard, todo 536).

Families register in the order of `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`; a family
member that reaches a book takes the same steps.

## Review focus

1. A freeze without its feed loses span: every night the capture set or the month-end build lags is
   a night no book accrues.
2. A confirmation rule chosen after the span is read is not a confirmation: the test is written at
   the freeze.
3. A shadow book read before its test date is a look at the forward span: `book_position` stays
   sealed, and the read guard allow-lists only the forward runner and the confirmation test.

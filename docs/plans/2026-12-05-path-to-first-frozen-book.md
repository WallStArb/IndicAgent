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
- E17 and the 442 book smoke passed (2026-12-24). 442 is held until the dividend data is fixed (todo 846).
- Forward data: Alpaca pulls stopped (owner 2026-12-23). Massive daily files become the forward
  feed (todo 650): part A is on main, no unit is installed and the selection policy still ranks Alpaca from
  2026-11-16, so no new canonical bars arrive until part C.
- No `BookTracker` or `BookPositionWriter` exists. The owner ruled the sealed forward test (todo 745)
  built now (2026-12-23).

## The sequence

One heavy slot; the lanes beside it use none. Sizes are estimates.

| # | Step | Size | Beside it |
|---|---|---|---|
| 1 | Dividend data fix: source, held-out validation, delete on the owner's yes, digest, 1d rebuild, dry S0 (846) | heavy at the rebuild | Massive captures due 2027-01-09 (830, 836, 843), sealed forward test code (745), feed code (650) |
| 2 | Merge 820 (owner yes pending) | small | the 442 outcome branches written: not selected; selected but too slow; strong |
| 3 | Full dry S0 and rehearsal of 442 at the final head (ledger 2026-12-24e) | small | the simple-return net expectation rule; a count of member cells with no exit bar, by cause |
| 4 | Part C (about 35 h) | heavy | |
| 5 | Bind, migration 692, guard audit, registration entry, the owner lifts the hold, one run, one read | medium | security window after the read (deferred 833) |
| 6 | 457 and 824 on top of 820, `tools/gate.py` on the final head | small | |
| 7 | Data window: feed part C with Massive splits (650), derivation, post-read migrations (780) | medium | |
| 8 | The next tradeable daily book (847); `book_eligible` and membership rebuild if it is the route (837), then the batch of small key-moving edits (614) | medium | |
| 9 | Books from the selection set, families and the intraday program (584) | large | |

A daily book comes before intraday: asked "Should we aim for a tradeable daily book before any intraday work?", the owner
typed "yes" (2026-12-24).

Three dependencies fix the order:

- 820 merges before Part C, so the pin is taken with it. Anything that changes the 442 panel or canonical data lands
  before the dividend rebuild or after the 442 read (rule in `PRIORITIES.md`).
- The membership rebuild comes before any intraday pin, or the intraday run uses a universe about to
  be replaced.
- No canonical catch-up between the dividend rebuild and the 442 read: a new split row plus the derivation timers can
  rescale history. Before the bind, check that the nightly derivation timers do not move 442's snapshot hash;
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

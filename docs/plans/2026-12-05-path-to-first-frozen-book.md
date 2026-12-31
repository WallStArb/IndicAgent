# Path to the first frozen book

Status: operative for the steps of the first book; `.planning/todos/PRIORITIES.md` alone sets the order of work.
State 2026-12-31: T1 to T5 are landed; the T3 opus re-review and the T4 audit timing are still open in todo 650. T10 and T11 passed on 2026-12-26 and are void since ledger 2026-12-30a, because 442 is
rebuilt on stocks; todo 442 holds its steps. "What stands" below is as of 2026-12-25. Flags (T6) are todo 864. One owner per question:
`.planning/STATE.md` says where we are, this file holds the first book's steps, `.planning/todos/PRIORITIES.md`
sets all order, `.planning/ROADMAP.md` lists phases. Not a preregistration: no look is charged and no
book is chosen here. The lead keeps it current. The capital phase (order, portfolio and execution
arms) stays future state (owner 2026-12-05).

Goal: the first selected book is frozen and accrues its forward span as soon as it is read. A forward
span only accrues for frozen books (unified design section 16), and a power-dated test more than
3 years out refuses promotion (section 7.3.5).

## What stands

Checked against the database and code on 2026-12-25 (read-only).

- The 1d counted answer is read: 1,896 attempts, 62 selected (ledger 2026-12-16a). Selection is not a claim of edge.
- The next counted test is the combined-feature ridge book (todo 442), judged on the 1d attempts only (owner waiver).
- No look-charging step runs until the owner lifts the hold of 2026-12-22. His bar: the read script fixed and reviewed,
  the 442 path rehearsed uncharged, Part C passing, and a question to him first.
- 442 uses option A for dividends (owner 2026-12-24): price change alone where no dividend is on record, `dividend_yield`
  dropped. No other feature reads dividends, so 442 needs no 1d feature rebuild.
- Newest membership month is 2026-10-30: 6,013 members, 2,755 `tier_5m`, 1,500 active, 230 `compute`, 1,474
  `compute_1d`. Canonical 1d of the 4,513 inactive members stops at the 11-16 seam (last bar 11-13 for 4,504). Massive 1d
  raw holds 5,958 of the 6,013 on 12-23; Massive 5m raw holds 1,461 of the 2,755 on 12-03, its last day.
- Splits: 216 since 11-16 are unrecorded (1 on an active name); 95 are on names that were members inside the 442 span.
- No `BookTracker` or `BookPositionWriter` exists. The owner ruled the sealed forward test (todo 745) built now.

"Feed part C" below is todo 650's canonical switch. "StepM battery" is the 442 step the ledger calls Part C.

## Decision: feed part C goes before the 442 read

Feed part C and the first flag change land before 442's final dry S0; the November membership build follows the read.
Reasons for part C first:

1. It is the owner's top priority, and the 442 read waits on a hold lift that has no date.
2. Massive ends 2027-01-09. Splits and identities can be checked against the vendor only until then.
3. It costs 442 little. The rehearsal record is bound to code and the StepM battery is synthetic, so neither depends on
   canonical data. Only the final dry S0 and what follows it must come after the switch.
4. It moves no 442 return beyond rounding: a new split scales a name's whole pre-2025-12-24 history by one constant. S0
   records the features' bar digests and does not compare them, so no feature rebuild is forced.

It still has to stay out of the span between that dry S0 and the read: the split rows move bar digests.

Why the November build waits: S0 asks for every name of every built month and refuses one with no completed 1d feature
batch over the span (`provenance_pin`). All 12,857 names have one today; none of the 4,103 typed, open-span names that
were never members does, and each month since June added 67 to 103 new names. A November row would stop 442, and a
feature rebuild before the read is ruled out below. So the first flag change uses the newest built month, 2026-10-30,
and the flags are derived again after the November build. The alternative, an S0 change that ignores names with no
member month in the span, edits `snapshot.py`: it needs an Arm 1 proof and moves the StepM pin. Not recommended.

Stop rule (lead 2026-12-26): 442 goes first if the owner lifts the hold by 12-29 and T5 has not started its first
canonical write; otherwise T5 runs without waiting and 442's final dry S0 reads the switched data. Once T5 has written,
it finishes.

## The sequence

Hours are estimates of session work or machine time, not measurements, unless marked. One heavy job at a time, none
01:00 to 05:00Z. Lanes: D1 is senior dev 7ad43e, D2 is senior dev 166a8e, SA is a subagent briefed by the lead.

Code, all in parallel on branches, no heavy slot:

| Task | Lane | Est. | Gate |
|---|---|---|---|
| T1. (done, ledger 2026-12-25b) 820: fix the unhashed sibling import and the `global` hole, reword the ledger draft | D1 | 5 h | opus review, `tools/gate.py`, owner yes, merged before the StepM battery |
| T2. 442 option A: keep a split at a dividend declared after its ex-date above `suspect_yield`; drop `dividend_yield`; ledger entry with the dead-name bound (846) | D2 | 6 h | opus review, `tools/gate.py`, E17 key unchanged, bound shown to the owner |
| T3. Feed safety (650): allow list (SYY first), daily `tickers_active` and splits captures with a stale refusal, unresolved names recorded per night, month-end guard refuses on them; land the Massive split auditor | D1 after T1, SA for the auditor | 12 h | opus review; the auditor lands only once the splits capture is scheduled |
| T4. Feed switch code (650): derivation and the 1d audit read the capture set; faster reconciliation audit; flag owner (on main as 06725fc03); preregistration amendment for the Massive policy | SA builds, D2 reviews and lands | 16 h | independent review; amendment dated before the policy row; the audit fits its 4 h timer gap at the new size |

Window, in this order, heavy slot:

| Task | Lane | Est. | Gate |
|---|---|---|---|
| T5. 1d switch: record the splits, stop the derivation timers, policy rows, dry run, apply | D1 | 3 h work, 6 h machine | any proof on the old corpus is done; dry run changes nothing before 11-16 except names with a new split; the 1d verdict path over the capture set passes (todo 650; `--compare` does not cover 1d) |
| T6. First flags from the 2026-10-30 month: activation set `tier_5m` (owner 2026-12-24), about 3,000 active and 2,971 `compute_1d`; the other members get bars through the capture set | D1 | 2 h work | T5 applied; the flag writer's recorded `--accept-month 2026-10-30` (lead 2026-12-24), which waives only the staleness check; the 27 names with `compute_eligible_1d` false held out until the owner rules (action sheet 6.6); 442 never waits for this step; the Yahoo dividend timer is stopped or pinned to its present names first |
| T7. Only if approved: migration 696, then the dividend events mapped by company (v2, no zero claims), wrong-owner and halved rows deleted (846) | D2 | 3 h work | owner yes to the delete; lead ruling that events may load without the plan's step 4 score; the option A bound re-measured. Without both answers it waits for the read and the defects are disclosed |
| T8. 5m switch: load the 5m days after 12-03 and the missing tier names, policy, grid, then the 5m flag | D1 | 2 h work, 8 h machine | 442 does not wait for it: not started when T10 is ready, it moves after the read |
| T9. Install the nightly; run derivation and its audits after the 12:00Z load | D1 | 2 h | one watched night |

The 442 book, D2, heavy slot:

| Task | Est. | Gate |
|---|---|---|
| T10. Rehearsal at the final head (T1 and T2 merged) | 3 h machine | `passed: true` record (ledger 2026-12-24e) |
| T11. StepM battery, two blocks. T5 to T7 may run between the blocks | 35 h machine (one block took 17.7 h at 4 workers; 8 is unmeasured) | both blocks pass |
| T12. Final full dry S0, book smoke and memory check. This closes the window | 2 h machine | no refusal; at least 28 GiB available |
| T13. Bind, registration entry, migration 692, live guard audit, the owner lifts the hold, one run, one read | 6 h work, machine time unmeasured | todo 442's boxes |

After the read: migration 691 and the security window (deferred 833); 457 and 824 on top of 820; the November and
December membership builds, the dividend repair, then one 1d rebuild that covers the new names (846); post-read
migrations (780); spans and membership for the 13 spanless names (848); feature-layer batch (844) and small key-moving edits (614); the next daily book (847) with
`book_eligible` (837); then intraday (584). Any membership rebuild comes before an intraday pin, or the intraday run
uses a universe about to be replaced.

Beside all of it, light work only: the Massive captures due 2027-01-09 (830, 843), sealed forward test code (745),
and the 442 outcome branches (not selected; selected but too slow; strong) written before the read. The 830 hash pass is
itself a heavy job and takes a gap in the slot.

A daily book comes before intraday: asked "Should we aim for a tradeable daily book before any intraday work?", the owner
typed "yes" (2026-12-24).

## Constraints on every task

- Landing window rule: `.planning/todos/PRIORITIES.md`.
- No 1d feature rebuild before the read. S0 refuses a span whose units mix code keys, so a partial rebuild would stop 442.
- A 650 edit to `bars/selection.py`, `sources.py`, `split_rescale.py`, `sessions.py`, `corporate_actions.py`,
  `vendor_kind.py` or `src/intelligence/universe_membership.py` moves the StepM pin and the rehearsal's closure, so it
  lands before T10. Re-measure the pin at the read head.
- Until the run, no migration that writes or retires a guarded APR key beyond the bind tree. Numbers 697 (846) and 698
  (split auditor) and 699 (flag owner) are taken on branches.
- Before the bind, check whether the nightly derivation, audit and Yahoo dividend timers move the snapshot hash (a new
  split rescales history, the latest audit verdict is read with no date bound, and the Yahoo writer covers every active
  name). If they do, hold them through the run.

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

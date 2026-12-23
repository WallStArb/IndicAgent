---
objective: O4
status: pending
priority: P2
filed: 2026-12-05
source: indicagent-3b near- and medium-term review at the owner's request, 2026-12-05; design `docs/plans/2026-12-05-path-to-first-frozen-book.md` (future state, owner 2026-12-05)
claimable: false
---

# Phase 188 minimum slice: plan and build the sealed shadow ahead of the selection set

## Ruling

Owner 2026-12-23, relayed by the chief of staff (typed before 02:51Z): "yes 1-7, no 8" (decision 1): build the sealed forward test now, separate from the capital phase; this reverses the 2026-12-05
deferral. Freeze record and input capture first, runner ready by the first selection. No order, no money.

## What

A forward span only accrues for frozen books (unified design section 16) and every book in the
selection set runs forward in sealed shadow (section 7.3.6). No `BookTracker` or
`BookPositionWriter` exists and phase 188 has zero plans, so the forward span cannot start on the
day the counted answer is read. Calendar time is the one resource no compute can compress.

## Scope

- [ ] Plan phase 188 with `/gsd-plan-phase`, the minimum slice first: the frozen-book record,
      `BookTracker`, `BookPositionWriter`, the sealed shadow, positions parity with research and the
      loss-limit alarm. Impact, borrow, the capacity curve, sizing and the challenger protocol stay
      later plans behind a confirmed book.
- [ ] The frozen-book record: spec hash, code key, member list, the closed-list disclosure
      (todo 644) and the power-dated test date, written once at the freeze.
- [ ] `BookTracker` runs a frozen book forward on the code that tested it; `BookPositionWriter` is
      its only writer and compute never persists its own rows.
- [ ] Positions parity: replay the frozen book's last in-sample sessions through the forward path
      and match the research positions.
- [ ] `book_position` readable only for loss-limit monitoring until each book's test date.
- [ ] A `production/dag_manifest.yaml` row and the `alert.lag.*` seed for the new service.

## Gates

- Not claimable: the lead assigns the lane, in a detached worktree off `origin/main`. The modules
  are new and outside every pinned closure except `snapshot.py`'s forward mode (188-05), and nothing
  lands or is applied before the 442 read (lead ruling 2026-12-23, `188-CONTEXT.md`).
- Every landing passes the Done-Coding SOP with an independent review. Positions are computed once per
  21-session refit block in the heavy slot (lead ruling 2026-12-23; inputs are captured nightly), and
  the slice reads no counted table before a book is frozen.
- A real span also needs the forward feed (todo 650 phase 2) and, before it is read, the read guard
  (todo 536).

## Done when

The first book of the selection set can be frozen on the day it is selected, its inputs are captured
nightly from then, its shadow positions are written when each refit block completes, and parity holds on an in-sample replay.

## Status 2026-12-05: deferred by the owner

The present goal is to find real edge. Freezing books and the forward runner belong to the capital phase, which the owner opens later, after the order, portfolio and execution arms exist. The design in `docs/plans/2026-12-05-path-to-first-frozen-book.md` stands for that phase.

Superseded in part 2026-12-23: the minimum slice is built now; the capital phase stays deferred (see Ruling).

Plan state 2026-12-23: plans 188-01 to 188-07 and `188-CONTEXT.md` are on main (2e732184f), reviewed, with the lead's
rulings on the loss limit, held position, parity and cadence in `188-CONTEXT.md`. Nothing from 188 lands or applies
before the 442 read.

## Merged from todo 644 (2026-12-23): Disclose the closed list's member count and excluded newcomers at every freeze and confirmation

Freeze record and every confirmation disclose the member count and the excluded newcomers per month-end after L (owner-adopted). The newcomer counts need the asset-list witness; dropping it amends the adopted preregistration and needs a lead ruling.

Full text: `git show 204020db2:.planning/todos/pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md`.

## Merged from todo 825 (2026-12-23): Book card: fields a frozen book carries into execution and portfolio

scope boxes not in 188-01 (book_position fields, readers, allocation) stay in blueprint; check at 188-01 landing

- [ ] For each field below, say where it lives (spec, recipe version, attempt rows or a new column), who writes it and when it is fixed: entry timing and holding period; assumed cost and capacity; risk limits and retirement conditions; evidence (attempt ids, pass records, forward test date); refit history, so the fitted weights in force on any day can be reproduced.
- [ ] No second store. A readable card is generated from the database, as `research-ledger.md` is.
- [ ] Sharing: say who reads a card and by which route (generated file, dashboard page, export); a recipe is the edge, so nothing leaves private stores without the owner's word.
- [ ] State what `book_position` carries per row (at least as-of time, symbol, target weight, book, recipe version).
- [ ] Name the allocation question across books (sizing and netting) and what stays open until a book passes selection. A `pod_book` sums member books' P&L as a test; it is not an allocator.
- [ ] Check the terms against the glossary before naming anything ("book card" is a working name).

Full text: `git show 204020db2:.planning/todos/pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md`.

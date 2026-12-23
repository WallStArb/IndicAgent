---
objective: O4
status: pending
priority: P2
filed: 2026-12-23
source: owner question to the lead, 2026-12-23 (how found strategies are codified and handed to execution and portfolio)
claimable: false
---

# Book card: fields a frozen book carries into execution and portfolio

End state: a design, agreed before the first book freezes, for what a frozen book hands to the portfolio and execution arms.

Already decided (unified design sections 3, 10 and 13): a book is a spec with a recipe version in UCR (`concept_recipe`), written by the S6 ledger and never edited; `BookTracker` runs it on the research code and `BookPositionWriter` writes `book_position`; consumers read positions and never re-implement a recipe. None of the forward side is built (phase 188).

Gap: the recipe says how to compute positions, not how a book may be traded.

The wider question of how services share these (events, read API, record ownership) is `docs/ideas/platform-blueprint.md`.

Scope, checkable:

- [ ] For each field below, say where it lives (spec, recipe version, attempt rows or a new column), who writes it and when it is fixed: entry timing and holding period; assumed cost and capacity; risk limits and retirement conditions; evidence (attempt ids, pass records, forward test date); refit history, so the fitted weights in force on any day can be reproduced.
- [ ] No second store. A readable card is generated from the database, as `research-ledger.md` is.
- [ ] Sharing: say who reads a card and by which route (generated file, dashboard page, export); a recipe is the edge, so nothing leaves private stores without the owner's word.
- [ ] State what `book_position` carries per row (at least as-of time, symbol, target weight, book, recipe version).
- [ ] Name the allocation question across books (sizing and netting) and what stays open until a book passes selection. A `pod_book` sums member books' P&L as a test; it is not an allocator.
- [ ] Check the terms against the glossary before naming anything ("book card" is a working name).

Gates: a design doc under `docs/plans/`; one independent review. No code, no migration, nothing that touches the 442 run or the `research/` closure.

Folded into phase 188 plan 01 (`.planning/phases/188-forward-runner-and-capital-tier/188-01-PLAN.md`), lead ruling 2026-12-23; closes with that plan.

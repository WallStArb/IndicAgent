---
objective: O1
status: pending
priority: P1
filed: 2026-12-24
source: owner 2026-12-24, typed in the lead window, "yes" to a tradeable daily book before any intraday work; plan logs/lead/next-signals-plan-opus-1224.md
claimable: false
---

# The next tradeable daily book

## Why

A daily book comes before intraday (owner 2026-12-24). The opus plan recommends a second fitted daily book of unlike
members, one look together, starting from 10-K text change, dividend month and residual momentum. Its estimate is about
10% power for three members at half their published effects and about seven members for 50%, so the power check comes
before any build.

## Steps

- [ ] Synthetic power check at the real bar (near z 4) for three, five and seven members at halved published effects. No
      data build. If no believable list reaches 0.5, stop: look for more members (deferred
      [603](../deferred/603-base-feature-scouting-and-data-adjacency-register.md)) and do not lower the bar.
- [ ] No-look counts. Done 2026-12-24 for the 10-K join, dividend-month prediction and momentum coverage
      (`logs/lead/next-signals-counts-1224.md`; dividend figures are provisional until
      [846](846-dividend-data-fix.md), and the 10-K join uses today's company numbers). Open: rank overlap with the
      199 members.
- [ ] The tradeable universe. [837](837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md) is the current route to a
      $25M book floor. It may not be the cheapest: ledger 2026-12-19a says `book_eligible` reproduces today's `tier_5m`
      rule, and `spec.py` refuses a tier universe on a daily panel, so a spec change may do it without the rebuild. A
      daily $25M book needs that change either way.
- [ ] Costed construction and net expectation on simple returns ([437](437-first-cut-cost-model-commission-and-spread.md)).
      A slower version of 442 (no-trade band or partial trading) is written before the 442 read or not at all as a blind
      choice.
- [ ] Fix the member list and signs before the 442 read if the power check allows; if later, disclose that the read was
      seen.
- [ ] Input qualification before the member set is resolved: inputs only, never a return; S0's coverage count on the
      names `total_return` keeps, constant and duplicate columns, every drop logged and the list frozen
      (`docs/plans/2026-12-24-rehearse-before-certify-design.md`, part 5).
- [ ] Then build, size-check each member on a null, certify, rehearse, register, run once.

The plan was written by a language model, so the book counts as model-shaped: its forward span starts after that model's
training cutoff (ledger 2026-12-23b).

## Owner decisions that change the plan

Whether shorting is allowed; capital size; whether new 10-K text may be collected from the SEC beyond what
[845](845-10q-text-from-the-sec.md) covers.

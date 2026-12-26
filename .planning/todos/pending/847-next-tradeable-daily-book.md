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

## Power screen (2026-12-25)

10-K text change is out: the 2026-12-24 counts put it under the 70% coverage bar and the lead ruled the declared
2004-2025 span stands. That leaves dividend month and residual momentum. At 1,898 looks (z 4.04) and 15.5 years:

| Member Sharpe (assumed) | Power, 2 members, uncorrelated | Members for 0.5 at correlation 0 / 0.05 / 0.1 / 0.2 |
|---|---|---|
| 0.3 | 0.01 | 12 / 27 / never / never |
| 0.4 | 0.03 | 7 / 10 / 18 / never |
| 0.6 | 0.24 | 3 / 4 / 4 / 6 |

Ideal weights, so these are upper bounds. Correlation and per-member strength decide the result more than member count.
Unshrunk weights fitted on 252 sessions lose nearly all the power at Sharpe 0.3 and 0.4, so a book of few members needs
weights shrunk toward its declared signs. New candidate found: insider open-market purchases (Form 4, captured
2026-12-25), not yet screened or in any list.

## Steps

- [x] Power screen at the real bar (near z 4). Analytic, 2026-12-25 (`scripts/research/book_power_screen.py`): the list
      as written fails. No believable list yet reaches 0.5, so the step's rule applies: look for more unlike members
      (deferred [603](../deferred/603-base-feature-scouting-and-data-adjacency-register.md)); the bar stays. A list that
      passes the screen is then checked with the real statistic (`src/intelligence/research/power.py`).
- [x] Price-only screen (owner: price and time first), 2026-12-25: five published members give power at most 0.04
      and negative net at the open ([draft](../../../docs/plans/archive/2026-12-25-price-only-book-prereg-draft.md), not to be filed).
- [ ] No-look counts. Done 2026-12-24 for the 10-K join, dividend-month prediction and momentum coverage
      (`logs/lead/next-signals-counts-1224.md`; dividend figures are provisional until
      [846](846-dividend-data-fix.md), and the 10-K join uses today's company numbers). Open: rank overlap with the
      199 members.
- [ ] The tradeable universe. [837](837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md) is the current route to a
      $25M book floor. It may not be the cheapest: ledger 2026-12-19a says `book_eligible` reproduces today's `tier_5m`
      rule, and `spec.py` refuses a tier universe on a daily panel, so a spec change may do it without the rebuild. A
      daily $25M book needs that change either way.
      Proposed 2026-12-26: a [per-strategy predicate](../../../docs/plans/2026-12-26-per-strategy-universe-design.md) gives it
      with no rebuild.
- [ ] Costed construction and net expectation on simple returns ([437](437-first-cut-cost-model-commission-and-spread.md)).
      The open half-spread is the wrong model for auction fills; what a replacement needs is in the
      [price and time ideas](../../../docs/ideas/2026-12-25-price-time-ideas.md).
      A slower version of 442 (no-trade band or partial trading) is written before the 442 read or not at all as a blind
      choice.
- [x] Tradeable 442 variant fixed before the 442 read, 2026-12-25, and parked
      ([draft](../../../docs/plans/archive/2026-12-25-442-slower-book-prereg-draft.md)): five overlapping cohorts, `book_eligible` names,
      close execution.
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

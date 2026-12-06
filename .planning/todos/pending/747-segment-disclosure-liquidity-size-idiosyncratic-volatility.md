---
objective: O1
status: pending
priority: P1
filed: 2026-12-05
source: owner decision 2026-12-05 (item 3 of the edge-finding walkthrough, indicagent-3b session); rule in docs/plans/2026-11-24-family-order-after-1d-corpus.md
claimable: false
---

# Segment disclosure: every family and book test reports by liquidity, size and idiosyncratic volatility

## What

The owner decided on 2026-12-05 that every family and book test reports its result by liquidity, size and idiosyncratic-volatility segment, and that the search steers toward the segments where effects are strongest. Published anomalies concentrate in smaller, less liquid, higher-idiosyncratic-volatility names, and personal capital does not need capacity. No new data is needed: the stage 2 universe holds these names.

## Scope

- [ ] Read `docs/research/stratification-dimension-unification.md` and the runner's disclosure tables, and reuse the parked StratificationDimension design (phase 145) where it fits rather than building a second mechanism.
- [ ] Three bucket definitions fixed before any return is read: dollar-volume liquidity, market size and trailing idiosyncratic volatility, each a point-in-time tercile or quartile column on the panel.
- [ ] The disclosure table: per segment, the member count, the mean IC or book return and its t, beside the pooled figure. The pooled statistic stays the test statistic, so no segment becomes a new look unless one is registered as a member.
- [ ] First use: the books from the selection set and the combined-feature book (todo 442).

## Gates

- Not claimable: the code sits in the research closures; build ahead on a `wip/` branch and land in the re-pin window after the scope-all stage's compute.
- Edits under `src/intelligence/research/` take the determinism proof that replaces the frozen verdicts (todo 746).
- A segment chosen for promotion is declared before the read that chose it, or it is a counted member.

## Done when

Every family and book test's record carries the segment table, and a reader can see which segment carries each effect.

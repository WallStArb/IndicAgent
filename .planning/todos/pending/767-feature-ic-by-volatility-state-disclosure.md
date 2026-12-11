---
objective: O1
status: pending
priority: P2
filed: 2026-12-11
source: 747 Task 7 draft A (lead 2026-12-11)
claimable: false
---

# Feature IC by volatility state, as disclosure beside the pooled IC

## What

For a counted sweep attempt, split each cell's IC cross-sections by the stored volatility state (`regime_volatility`, labels through `segments.state_labels`) and report the per-state IC beside the pooled IC. Source: docs/plans/2026-12-06-segment-disclosure-plan.md, Task 7. Blocked on a lead ruling of the declaration: it reads new cross-sections inside a state, so it is a look unless declared. Build it only for attempts already counted; declare the cell count (attempts x states) in a ledger entry before the first read; a state chosen from the results is a new look.

## Done when

- The ledger declaration lands first.
- A read-only view over recorded attempts exists; the label path is `state_labels` (row d reads row d only; a third state refuses); regime columns enter only through S0's read (`refuse_regime_columns`).
- An additivity test passes (state cross-sections cover the pooled cross-section, unclassified included); no runner statistic function changes (battery keys unchanged).

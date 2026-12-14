---
objective: O1
status: pending
priority: P2
filed: 2026-12-14
source: lead ruling 2026-12-14 on todo 747 (wip/747-wiring-1214)
claimable: false
claimable_after: todo 747's wiring is reviewed and landed
---

# S0 read for disclosure-only conditioners

## What

Todo 747's state axis is the volatility HMM's `hmm_vol_prob_turbulent` cut at 0.5. That column is path dependent, so
S0 refuses it on B1g and no runner path passes states. Lead ruling: add a separate S0 read for a conditioner that only
labels a disclosure table. It keeps `refuse_regime_columns`, and the column can never reach a member, the combiner or a
test statistic.

## Done when

- The segment block of a scored attempt carries the state axis, read through that read only.
- A test shows a member declaring the column is still refused, and that the tested series is unchanged with the axis on.
- Independent review.

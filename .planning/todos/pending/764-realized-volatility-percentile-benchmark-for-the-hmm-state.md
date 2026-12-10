---
objective: O1
status: pending
priority: P3
filed: 2026-12-09
source: todo 747 Task 7; opus design review of the HMM columns 2026-12-06
claimable: false
claimable_after: todo 763 is ruled (the benchmark is tested beside the state)
---

# Realized-volatility percentile: the null the HMM state must beat

## What

A per-name, causal percentile of log 60-day realized volatility, built as a registered kernel, so the HMM volatility state (todo 763) is judged against a plain volatility proxy rather than against nothing.

## Scope

- [ ] A kernel with a declared memory (60 sessions plus the percentile history), point in time, no stored column.
- [ ] A test that row d reads bars through d only.
- [ ] Registered with the family of todo 763, one preregistration, one look count.

## Done when

The kernel is certified and enters the todo 763 family; its result is reported beside the state's.

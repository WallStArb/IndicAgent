---
objective: O1
status: pending
priority: P3
filed: 2026-12-09
source: todo 747 Task 7 (plan docs/plans/2026-12-06-segment-disclosure-plan.md); opus design review of the HMM columns 2026-12-06
claimable: false
claimable_after: the volatility-state definition is wired (todo 747 Task 6 gate) and the lead rules the preregistration
---

# Regime-state family: the stored HMM columns, tested once through S0

## What

The 13 stored HMM columns hold about five distinct ideas (return-free, 1d, about 400 names, from 2012): entropy duplicates the state probability at rank correlation -1.00 and -0.99; calm duplicates turbulent at -0.99; the three trend probabilities sum to 1; duration and churn are one measurement from two sides (-0.78 and -0.47). About 66 to 82 percent of probability values lie within 0.02 of 0 or 1. Pooled R2 against seven realized-volatility columns is at most 0.07, against a shuffled null of at most 0.025.

Test the state once, as one family with its own preregistration and look count (ledger 2026-11-25c), through S0 so `refuse_regime_columns` applies to the covering batches.

## Scope

- [ ] Keep the volatility state only: `hmm_vol_prob_turbulent` (or the label) and `hmm_vol_duration`.
- [ ] Drop the other volatility columns (exact functions of the turbulent probability at K=2, or near zero) and the seven trend columns (they separate on volatility and vol-of-vol, not direction).
- [ ] Test against the realized-volatility percentile benchmark (todo 764) in the same family, so the state earns something beyond a volatility proxy.
- [ ] One preregistration with the look count declared before any read.

## Done when

A preregistered attempt is recorded with its look count, and the ledger entry states the outcome against the benchmark.

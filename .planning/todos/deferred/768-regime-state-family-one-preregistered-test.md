---
objective: O1
gate: "preregistration and ledger declaration, after the volatility-state arm in todo 583"
priority: P2
filed: 2026-12-11
source: 747 Task 7 draft B (lead 2026-12-11)
---

# The regime-state family: one preregistered test through S0

## What

Test the HMM volatility state once, through S0, with its own preregistration and look count (ledger 2026-11-25c). The state definition is the volatility state only (lead 1f 2026-12-06). The 13 HMM columns hold about five distinct ideas; the opus design review (2026-12-06) keeps `hmm_vol_prob_turbulent` (or the label) and `hmm_vol_duration`, drops the other volatility columns (exact functions of the turbulent probability at K=2, or near zero) and the seven trend columns. Source: docs/plans/2026-12-06-segment-disclosure-plan.md, Task 7.

## Done when

- The preregistration and ledger declaration land before the first real-data read.
- Controls are never members; selection is StepM through the counted path.

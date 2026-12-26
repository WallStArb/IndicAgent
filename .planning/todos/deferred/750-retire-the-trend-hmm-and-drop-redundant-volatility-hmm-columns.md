---
objective: O1
gate: "owner ruling (action sheet section 19); rides a later re-pin"
priority: P2
filed: 2026-12-06
source: opus design review of the HMM state definition (indicagent-53, lead 1f ruling 2026-12-06); owner action sheet section 19
---

# Retire the trend HMM and drop the redundant volatility HMM columns

## What

The trend HMM separates on realized volatility and vol-of-vol, not on direction (within-name state gap 0.91 sd against 0.37 sd for a shifted null on realized vol; the up and down label matches the day's return sign on 51 percent of days; momentum ranks the states down, ranging, up in 29 percent of name-years; median run 9 days, about 14.5 switches a year against 2.5 for the volatility HMM; Phase 171 found the same, margin -0.02). Of the 13 HMM columns, twelve are retirement or drop candidates: the seven trend columns and `hmm_vol_prob_calm`, `hmm_vol_regime_prob`, `hmm_vol_entropy` (exact functions of `hmm_vol_prob_turbulent` at K=2) and `hmm_vol_churn` (mean 0.009). Keep `hmm_vol_prob_turbulent` (or the `regime_volatility` label) and `hmm_vol_duration`.

## Scope

- [ ] The owner rules the retirement (action sheet section 19, item 1); the lead does not retire a feature family on its own judgment.
- [ ] The drops go through `ConceptRegistryService` as lifecycle candidates, never an ad hoc delete.
- [ ] Per-timeframe component-count keys (K=2 volatility HMM on every timeframe; K=3 refuses 34 to 57 percent of intraday segments, K=2 refuses 0 to 1.5 percent; evidence in todo 583).

## Gates

- Not claimable: `_hmm.py`, the persistence column lists and the rebuild closure move the rebuild key and the `ic_measure` job keys, so this rides a later re-pin; do not touch the pin or `_hmm.py` now.
- No HMM column enters the sweep (ledger 2026-11-25c).

## Done when

The owner has ruled, the columns are retired or dropped through the lifecycle path in one re-pin batch, and 747's state axis reads `regime_volatility` unchanged.

Owner 2026-12-24, relayed by the chief: "can we refine it? theres definitely a concept of market trend". No retirement
ruling; refine instead. Chief's suggestion, not approved: a market-level trend measure (index and breadth), defined in
advance and counted, tried after 442.

## 2026-12-26: the regime layer design

The group trend reading in the [design](../../../docs/plans/2026-12-26-macro-sector-regime-layer-design.md) are the refinement the owner asked for on 2026-12-24. The seven trend columns and the `regime` label leave at the next rebuild only on the owner's yes. `hmm_vol_prob_calm` cannot drop while `segments.py` reads it.

---
objective: O1
status: pending
priority: P2
filed: 2026-12-26
source: owner 2026-12-26, relayed by the chief, "we will need to refactor/refine/iterate/improve macro and sectorvregime lable vector/layer with opus and head quant before we rebuild"
claimable: false
---

# Regime layer for any group, before the next feature rebuild

[Design](../../../docs/plans/2026-12-26-macro-sector-regime-layer-design.md), revised 2026-12-26 after the owner opened
rebuilding: one set of finite-window functions gives volatility, trend, direction and recent change for any group with a
reference series (US market, rates, sectors, semiconductors, developed Europe and more). Computed on read, no table. The
stored market labels and their code go; the per-name volatility HMM stays.

It gates the next `feature_vectors` rebuild and, through the column list only, todo 584. It does not hold 650 or 442.
It settles deferred [481](../deferred/481-rates-regime-curve-label-measures-rate-direction-not-slope.md) (rates from
yields) and [135](../deferred/135-cross-sectional-regime-grid-shape-never-validated.md) (the label grid goes); close both
when the old code is deleted.

## Gate for the rebuild

- [ ] Independent opus review of the revised design.
- [ ] Ledger entry: adopts the eight checks and the rule for choosing a number of regimes, and amends unified design 5.2, before 442 registers.
- [ ] Economic series timer on and backfilled.
- [ ] Functions, the group map (ITR `factor_series` rows) and the windows (APR keys) with fixture tests, outside the 442 closure (check `code_identity.import_closure`), with
      XLF's 2016-09-19 distribution as a declared override.
- [ ] The eight checks run, each result recorded here.
- [ ] Column list handed to [844](844-post-442-feature-layer-batch.md): nine market-wide columns leave; the trend HMM
      columns follow the owner's answer ([750](../deferred/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md)).

## Owner

- [ ] Delete the old regime rows and `macro_features` after export (yes or no).
- [ ] Drop the seven trend HMM columns and the `regime` label in the next rebuild (yes or no).

## Waits, not part of the gate

- [ ] After the 442 read: delete the old writer, signal modules, APR keys and readers; update the glossary's `regime` and
      `regime_group`; make 442's disclosure table from its recorded daily returns.
- [ ] Other groups, breadth (needs 650), name loadings, a dashboard route.
- [ ] Tests, each a counted look after a base book and a simulated power figure of 0.5: sector correlation as a book state
      ([548](../deferred/548-style-spread-regime-slot-and-time-series-construction.md)), the per-name change score, the
      sector exposure member (after the S1 survival check).
- [ ] Sectors by rate regime: long-history check first, then a certified shape for a small sector panel
      ([859](859-test-cadence-certified-shapes.md)).

Done when the eight checks pass, the column list is with 844 and the old code is gone.

---
objective: O1
status: pending
priority: P2
filed: 2026-12-26
source: owner 2026-12-26, relayed by the chief, "we will need to refactor/refine/iterate/improve macro and sectorvregime lable vector/layer with opus and head quant before we rebuild"
claimable: false
---

# Macro and sector regime layer, before the next feature rebuild

[Design](../../../docs/plans/2026-12-26-macro-sector-regime-layer-design.md): replace the four stored regime groups with one
daily, point-in-time set of continuous macro and sector states in `market_regimes`. It holds the next `feature_vectors`
rebuild; it does not hold todo 650's feed switch or todo 442.

Defects it fixes: the stored rows stop in mid-August 2026, about 29% of the daily equity and rates rows are weekend rows
no current bar supports, equity breadth uses today's tag list, and there is no sector state.

- [ ] Independent opus review of the design, then the owner's three decisions.
- [ ] Ledger entry: adopts the gate table, amends unified design 5.2 (its per-regime disclosure is required and not wired; rule before 442 registers).
- [ ] Economic series timer on and backfilled.
- [ ] Pure state functions with fixture tests, outside the 442 closure (check `code_identity.import_closure`).
- [ ] XLF's 2016-09-19 distribution in the return input (todo 516 owns the research side).
- [ ] Old `market_regimes` rows and `macro_features`: kept (renamed) unless the owner approves deletion after export. Then the migration, the write and the nightly timer.
- [ ] Run the design's gate and record each check's result here.
- [ ] Before any sector member is carded: the synthetic check that a planted sector trend survives S1.
- [ ] After the 442 read: panel read, name loadings on sector ETFs, disclosure table (determinism proof).

Done when every gate check passes on the kept states and the old modules and keys are gone.

---
status: pending
priority: P2
filed: 2026-12-26
objective: O2
source: owner 2026-12-26 (load all names; flags gate compute only), relayed by the lead; todo 650
owner: lead
claimable: true
---

# 1d verdicts stop at the capture set

## What

The daily stage derives canonical 1d for the capture set and every name with Massive raw from the archive end
(`DERIVED_1D_SYMBOLS_SQL`). The D7 1d verdicts still judge only the capture set (`CANONICAL_1D_SYMBOLS_SQL`), so about
1,770 derived names carry no verdict. Disclosed, not confirmed: no reader gates on them.

## Done

Every derived name is judged, or a ledger line rules which are not and why; the nightly's added runtime is measured
(the daily derivation ran about 0.8 s a name on 12-25, about 3 h for 13,209 names, under its 6 h timeout).

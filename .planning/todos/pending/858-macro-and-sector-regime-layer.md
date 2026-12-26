---
objective: O1
status: pending
priority: P2
filed: 2026-12-26
source: owner 2026-12-26, relayed by the chief, "we will need to refactor/refine/iterate/improve macro and sectorvregime lable vector/layer with opus and head quant before we rebuild"
claimable: false
---

# A trend regime for every sector, industry and group, before the next feature rebuild

[Design](../../../docs/plans/2026-12-26-macro-sector-regime-layer-design.md), revised 2026-12-26. First deliverable: for each
sector, industry and other major group, the share of its members trending up (0 to 1, with up, down, mixed and turning),
from the monthly universe with dead names and vendor industry codes (joined by ticker and listing dates;
a name with no start date needs unbroken bars or one identity span, else it is uncoded). Funds stand in only where we hold no members.
Volatility, correlation, dispersion and macro states come second. Computed on read, no table. The stored market labels
and their code go; the per-name volatility HMM stays.

It gates the next `feature_vectors` rebuild and, through the column list only, todo 584. It does not hold 650 or 442.
It settles deferred [481](../deferred/481-rates-regime-curve-label-measures-rate-direction-not-slope.md) (rates from
yields) and [135](../deferred/135-cross-sectional-regime-grid-shape-never-validated.md) (the label grid goes); close both
when the old code is deleted.

## Gate for the rebuild

- [x] Independent opus review of the first revision (37c13b00a): fix first, fixed 2026-12-26.
- [x] Second review, of the member-based design (5dd05ee6f): two text fixes, made 2026-12-26; no further round.
- [ ] Ledger entry as listed in the design, amending unified design 5.2, before 442 registers.
- [ ] SIC to sector and industry map, and the trend reading with fixture tests, outside the 442 closure (check
      `code_identity.import_closure`). Windows and cuts are APR keys.
- [ ] The seven checks run, each result recorded here.
- [ ] Column list handed to [844](844-post-442-feature-layer-batch.md): nine market-wide columns leave; the trend HMM
      columns follow the owner's answer ([750](../deferred/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md)).

## Owner

- [ ] Delete the old regime rows and `macro_features` after export (yes or no).
- [ ] Drop the seven trend HMM columns and the `regime` label in the next rebuild (yes or no).

## Waits, not part of the gate

- [ ] After the 442 read: delete the old writer, signal modules, APR keys and readers; update the glossary's `regime` and
      `regime_group`; make 442's disclosure table from its recorded daily returns.
- [ ] Second-stage measures (volatility, correlation, dispersion, change scan, macro states), regions and themes; the economic
      series timer; XLF's 2016-09-19 distribution as a declared override wherever that fund is read.
- [ ] Live daily reading (needs 650) and a dashboard route.
- [ ] Tests, each a counted look after a base book and a simulated power figure of 0.5: sector correlation as a book state
      ([548](../deferred/548-style-spread-regime-slot-and-time-series-construction.md)), the 10-year change, each
      stock's group trend (after the S1 survival check).
- [ ] Sectors by rate regime: long-history check first, then a certified shape for a small sector panel
      ([859](859-test-cadence-certified-shapes.md)).

Done when the seven checks pass, the column list is with 844 and the old code is gone.

## Follow-up round (owner 2026-12-26, relayed by the chief)

Words as typed: "i saw signals working conditionally or differently based on macro trends or regimes example risk off regime our buy
for a morning ooen up gap mught eork in a risk on regime better than bearishbregime signals". The main use is conditioning a
signal on a state (option B), not a view-only map or a book tilt. So risk on/off matters beside group trend, and a state used
at the open must be known before it: the prior session's close, never that day's data. The gap example is intraday, so it
waits for the intraday gate; a daily-bar form can be declared first.

Owner ruled yes to deleting the old rows; done 2026-12-26 (STATE, "Owner rulings 2026-12-26"). The export is on both hosts.
The table drop goes with the code deletion after the 442 read.

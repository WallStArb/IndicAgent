---
objective: O1
status: pending
priority: P2
filed: 2026-12-24
source: opus review of the feature layer, logs/lead/feature-layer-review-opus-1224.md (unverified except the duplicate columns), filed on the lead's order
claimable: false
---

# Feature-layer batch after the 442 read

End state: adding a feature no longer voids certificates it does not touch, and intraday features have a storage plan that
fits the disk. Nothing here touches 442's code, corpus or member set, and nothing lands before the 442 read.

In order:

- [ ] Widen [820](../completed/820-narrow-the-persistent-stepm-closure-to-named-functions.md) to the draw-overlap StepM and E17 hashes
      first. Their closures include `features/contract/registry.py` and `feature_factory_config.py`, which a new column
      or window edits, so one column can cost about 100 h of battery reruns.
- [ ] In the same key-moving batch, before its one rebuild: take date-only and market-wide columns out of storage
      (compute on read), and delete `KERNEL_ONLY_COLUMNS` and the legacy `FeatureVector` contract.
- [ ] A candidate lane: compute a new feature, count it through the same ledger, and store it only if a book or family
      reads it. It lives outside the stored registry and the certificate closures.
- [ ] Decide what is stored intraday before the intraday pin. The review puts the scope-all plan's peak (712 GB at an
      assumed compression of 6.0) above the run limit; measure compression on one unit first.
- [ ] A frozen book's nightly feature rows get their own store, computed from its frozen worktree, so a table-wide key
      move does not stop its forward span.

Also carried: a corrected `realized_var_ratio` is a new column name with its own looks (the current fast and slow are
identical, and both are 442 members). The owner did not rule to retire the trend HMM (below), so deferred [750](../deferred/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md) stays parked.

## Added 2026-12-24

- `feature_factory_config.py` is no longer in the E17 key and leaves Part C with 820. New columns still move all three
  batteries until `features/contract/registry.py` is split: add that split to the first box's batch.
- Market regime rows are stale and not point in time: moved to [858](858-macro-and-sector-regime-layer.md), which gates
  this batch's rebuild. It hands this batch a column list: nine market-wide columns leave; the trend HMM columns wait
  for the owner's answer.
- After the 442 read, design only until then: extract `run_spec`'s context assembly and split data loading out of the
  statistics code identity, so a loading fix does not void a 35 h battery
  (`docs/plans/2026-12-24-rehearse-before-certify-design.md`, part 7).

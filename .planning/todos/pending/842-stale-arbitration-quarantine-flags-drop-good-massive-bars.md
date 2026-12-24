---
objective: O1
status: pending
priority: P2
filed: 2026-12-24
source: 442 missing-exit count (senior dev 166a8e) and lead check
claimable: false
---

# Stale quarantine flags drop good daily bars from the tradeable view

Waits for the 442 read: a flag change moves the panel. Disclosed meanwhile, not a gate.

- [ ] 1d `vendor_disagreement` flags from the 2026-10-28 arbitration (`d191q-arbitration`): 259 of 284 sit on Massive bars whose stored close matches IBKR or Tradier, so they judge a value no longer stored (close checked, open not). Re-judge them against the stored bar.
- [ ] Rule-wide: a flag naming only `low` or `high` (scrub-v2 wicks) drops the whole bar, open included. Decide whether quarantine is per field.
- [ ] Guard the class: a flag carries the values it judged, and it lapses or re-runs when the stored bar changes.

Measured 2026-12-24 in the 442 panel from 2009-11-27: 341 distinct quarantined (symbol, date) cells, clustered on stress days (2020-03-12 80, 2010-05-06 72).

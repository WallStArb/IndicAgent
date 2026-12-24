---
objective: O1
status: pending
priority: P1
filed: 2026-12-24
source: 442 missing-exit count (senior dev 166a8e) and lead check
claimable: false
---

# Stale quarantine flags drop good daily bars from the tradeable view

Re-judging the stale flags (first box) is a candidate for the window before the dividend rebuild
([846](846-dividend-data-fix.md)), so one rebuild covers both. It is not a gate: do not hold the rebuild for it. It
changes canonical input, so it needs its own review, and it follows the landing window rule in `PRIORITIES.md`. The
per-field rule and the guard come later. Disclosed meanwhile. Recount 2026-12-24: 285 flags, 272 on Massive bars, 259
matching IBKR or Tradier.

- [ ] 1d `vendor_disagreement` flags from the 2026-10-28 arbitration (`d191q-arbitration`): 259 of 284 sit on Massive bars whose stored close matches IBKR or Tradier, so they judge a value no longer stored (close checked, open not). Re-judge them against the stored bar.
- [ ] Rule-wide: a flag naming only `low` or `high` (scrub-v2 wicks) drops the whole bar, open included. Decide whether quarantine is per field.
- [ ] Guard the class: a flag carries the values it judged, and it lapses or re-runs when the stored bar changes.

Measured 2026-12-24 in the 442 panel from 2009-11-27: 341 distinct quarantined (symbol, date) cells, clustered on stress days (2020-03-12 80, 2010-05-06 72).

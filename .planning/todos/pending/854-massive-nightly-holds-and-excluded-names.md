---
status: pending
priority: P2
filed: 2026-12-25
objective: O2
source: Opus review of migrations 702-704 and the first Massive nightly install; lead 2026-12-25
owner: lead
claimable: false
---

# Massive nightly: identity holds to release and names that fail the unit

## What

`indicagent-massive-nightly` is enabled (12:00Z; first run 2026-12-26), after migrations 702, 703 and 704. Its first load
holds every name the identity check flags (63 on 2026-12-25, none active) as `identity_doubt` on 1d and 5m in
`bar_hold`: about 126 append-only rows. Derivation and selection skip a held name until a manual release, and the
month-end universe build refuses while a candidate is held. `BEP~1533232`, `BIP` and `NG~00D25424` are flagged and have
`tier_5m` rows, so the unit exits 1 (`excluded_names`) every night while they are unruled.

## Steps

- [ ] Rule on `BEP~1533232`, `BIP` and `NG~00D25424`, so a failed unit means a failure again.
- [ ] Rule on and release the other holds before the next month-end build.
- [ ] A name no longer flagged but still held is skipped by selection while the 5m gate still expects it
  (`ops_massive_load.py`, expected count): release it or fix the count.
- [ ] November 2026 has no recorded whole load (the archive end's month is loaded by hand).
- [ ] First run: report any canonical row that changes value (SITM 2026-12-01 expected, a 3:1 rescale; say which side is
  right).

## Done when

The nightly exits 0 on a clean night and no hold is left without a ruling.

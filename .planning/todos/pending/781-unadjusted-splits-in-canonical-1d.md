---
objective: O1
status: pending
priority: P0
filed: 2026-12-14
source: read-only scan while filing the D-suffix holes (todo 782), senior dev 0f15f1
claimable: false
---

# Canonical 1d carries vendor-listed splits that were never recorded

## What

346 splits in the Massive splits reference (288 universe names, 69 ever tier_5m) have no
`corporate_action` record within 45 days, and the last close before and first close on or after the
execution date differ by the split ratio (within 25 percent). 193 of them (177 names, 63 tier) have
a universe member year in or after the split year. Examples: ETFC 1:10 reverse split 2010-06-02
(close 1.42 then 11.82), CALM 2-for-1 2004-04-26 (14.31 then 6.96). `src/intelligence/research/`
reads canonical with no split step of its own, and `split_continuity` passes for ETFC.

This is the split-shaped class the data gate blocks on: the price step is the tape witness and the
Massive reference is the vendor.

## Not done

Not adjudicated per name, no Yahoo witness, no trace of which names a counted record reads, and no
finding of why the A3 sweep and todo 646 missed them.

## Next

1. Lead ruling before the 1d read or any promotion: which recorded looks read an affected name.
2. Find why the sweeps missed them.
3. Record the splits through the split-row path, re-derive canonical 1d, rescan to zero.

The scan is `ops` scratch work, not yet in the repo: list and script are
`logs/lead/unadjusted-splits-1214.tsv` and `logs/lead/unadjusted-splits-scan-1214.py` (untracked).

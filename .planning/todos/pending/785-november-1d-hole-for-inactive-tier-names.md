---
objective: O2
status: pending
priority: P2
filed: 2026-12-14
source: lead ruling 2026-12-14 on the todo 770 amendment (logs/lead/770-lane2-review2-1214.md)
claimable: false
claimable_after: stage_1d of the intraday run (no 1d input changes by hand before it)
---

# Inactive tier names have no 1d bars after 2026-11-13

## What

About 1,467 inactive 5m-tier names end their 1d series on 2026-11-13, the day the nightly stopped asking inactive
names, while their November tier months go on. The 770 Class A fill writes 5m only. The hole sits after `oos_start`
(2025-12-24), so no counted read sees it. Until it is filled, `ctf_*` reads of 1d for these names in November are stale.

## Done when

- The 1d bars from 2026-11-16 are filled for the names that traded, or the name has a proven end.
- Features that read 1d for those sessions are rebuilt or confirmed unaffected.

---
objective: O1
status: pending
priority: P2
filed: 2026-12-17
source: 442 step 5 refused 4 workers twice (15:24:36Z and 15:27:09Z); private-bytes log of the 3-worker run, lead ruling 2026-12-17
claimable: false
---

# Power study memory guard: re-measure before changing it

Not claimable until the 442 chain and Part C have finished (the guard calls `runner._book_memory_budget`; `runner.py` is in the persistent-hash closure). The floor does not change in this todo.

Step 5 refused 4 workers twice (2026-12-17 15:24:36Z and 15:27:09Z): "4 workers need 43.0 GiB, 40.7 available", about 10.75 GiB per worker (`combined_features_power_study._check_resources`, the larger of the calibration and power terms of `runner._book_memory_budget(..., after_s0=True)`).

First reading, 17:33Z, taken at a low point of the cycle: each of the 3 workers held Rss 14.8 GB, of which Shared_Clean 11.2 GB (the read-only memmap of `power_member_mask.npy`, 13.97 GB) and Anonymous 3.6 GB; MemAvailable 32 to 34 GiB. That suggested the guard overcounts shared pages. Later readings (memwatch log 17:39Z to 17:46Z) contradict it: private Anonymous per worker cycles between about 3.6 GB and about 9.9 GB (9.87, 9.34, 8.90 at 17:39Z), and MemAvailable fell from 32 GiB to 15.4 to 17 GiB with 3 workers. At the peak, 4 workers would hold about 4 x 9.9 = 39.6 GB private, close to the guard's 43 GiB and leaving about 5 GiB MemAvailable. So the guard's per-worker term (about 10.75 GiB) is near the measured private peak, and the earlier "overcount" reading was wrong. Do not size the guard down on the 3.6 GB figure.

Done when: a full run is observed with a 1-minute private-bytes log (the `smaps_rollup` Anonymous sum per worker plus MemAvailable) over at least one calibration and one replicate cycle, the peak private per worker and the MemAvailable low are recorded here, and the guard's estimate is compared with them. Change the estimate only if it differs from the measured peak by more than a few GiB, with a unit test pinning the new per-worker term and an independent opus review before it can lower a refusal. Check whether the shared mask cache (reclaimable page cache, not counted against MemAvailable) is in the estimate. Estimate 1 h (not measured).

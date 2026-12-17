---
objective: O1
status: pending
priority: P2
filed: 2026-12-17
source: 442 step 5 refused 4 workers twice (15:24:36Z and 15:27:09Z) with "4 workers need 43.0 GiB, 40.7 available"; measured /proc smaps of the 3-worker run, lead ruling 2026-12-17
claimable: false
---

# Power study memory guard: size on private bytes plus one shared copy

Not claimable until the 442 chain and Part C have finished: `combined_features_power_study._check_resources` calls `runner._book_memory_budget`, and `runner.py` is in the persistent-hash closure. Land it only when a pin move is allowed. The floor does not change in this todo.

The guard (`scripts/research/combined_features_power_study.py`, `_check_resources`) refuses when the larger of the calibration and power terms of `runner._book_memory_budget(..., after_s0=True)` exceeds MemAvailable. For 4 workers it said 43.0 GiB, about 10.75 GiB per worker. The three workers of the run that did start (workers 3, 2026-12-17) held, measured in `/proc/<pid>/smaps_rollup` at 17:33Z: Rss 14.8 GB each, of which Shared_Clean 11.2 GB (the read-only memmap of `power_member_mask.npy`, 13.97 GB, mapped by every worker) and Anonymous 3.6 GB private; Pss 7.3 GB. MemAvailable did not fall while the workers' RSS climbed from 8.8 to 14.8 GB (17 GiB at 17:09Z, 34 GiB at 17:33Z). So the real need is about the private bytes per worker (3.6 GB) times the workers plus one shared copy of the mask cache (about 14 GB), which is about 25 GB for 3 workers and 29 GB for 4, against the 43 GiB the guard computed for 4.

Done when: the estimate counts each worker's private working set once per worker and the memmapped mask files once, with the measured 3.6 GB private figure and the 14 GB cache as the reference case in the test; a unit test pins that adding a worker adds only its private term; the memory floor (`infra.run_guarded.mem_floor_gib.*`) is untouched; the change is reviewed by an independent opus pass before it can lower a refusal. Check first that the other memory-guarded launchers do not share the same per-worker RSS assumption (member-masks measured 1.9 GB peak RSS, s0-grid 8.4 GB). Estimate 1 to 2 h (not measured).

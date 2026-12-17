---
objective: O1
status: pending
priority: P2
filed: 2026-12-17
source: 442 step 5 (power study, 3 workers) ran 86 min with no pace evidence; lead ruling 2026-12-17
claimable: false
---

# Power study: print one progress line per replicate

Not claimable until the 442 chain and Part C have finished: `scripts/research/combined_features_power_study.py` and `src/intelligence/research/power.py` are run by the live chain and `power.py` is in a counted closure. Edit it only after both, in a detached worktree, and never in place.

During the 442 power study the .out held two lines (`IC 0.005: calibrating`, `IC 0.005: plant ..., replicates`) for the whole 31 minutes the three workers were computing, and the study JSON is written only when an IC ends. A reader could not tell a slow run from a stall, and no ETA existed from evidence (2026-12-17 16:54Z).

Done when: `estimate_power` (or the study's loop over its outcomes) prints one flushed line per consumed replicate: replicate count so far, passes, failures, the pass target (`need`) and elapsed seconds, so a run shows its pace and the point at which `curtail` will decide. It prints only counts and time, never a statistic that could be read as a look. Also a one-line calibration end message with its seconds. The line must not touch the outcomes list, the verdict or any recorded field; a unit test pins the verdict and `outcomes` unchanged with and without the print. Estimate under 1 h (not measured). Check `power.py`'s closure effect first: it is in the persistent-hash closure (the closure freeze lists it), so land it only when a pin move is allowed, or print from the study script after checking it is in no pinned closure.

---
objective: O1
gate: "Part C and the 442 read are done (`power.py` is in a counted closure); then before the next power study"
priority: P2
filed: 2026-12-17
source: 442 step 5 (power study, 3 workers) ran 86 min with no pace evidence; lead ruling 2026-12-17
claimable: false
---

# Power study: print one progress line per replicate

Not claimable until the 442 chain and Part C have finished: `scripts/research/combined_features_power_study.py` and `src/intelligence/research/power.py` are run by the live chain and `power.py` is in a counted closure. Edit it only after both, in a detached worktree, and never in place.

During the 442 power study the .out held two lines (`IC 0.005: calibrating`, `IC 0.005: plant ..., replicates`) for the whole 31 minutes the three workers were computing, and the study JSON is written only when an IC ends. A reader could not tell a slow run from a stall, and no ETA existed from evidence (2026-12-17 16:54Z).

Done when: `estimate_power` (or the study's loop over its outcomes) prints one flushed line per consumed replicate: replicate count so far, passes, failures, the pass target (`need`) and elapsed seconds, so a run shows its pace and the point at which `curtail` will decide. It prints only counts and time, never a statistic that could be read as a look. Also a one-line calibration end message with its seconds. The line must not touch the outcomes list, the verdict or any recorded field; a unit test pins the verdict and `outcomes` unchanged with and without the print. Estimate under 1 h (not measured). Check `power.py`'s closure effect first: it is in the persistent-hash closure (the closure freeze lists it), so land it only when a pin move is allowed, or print from the study script after checking it is in no pinned closure.

Case for doing it after the 442 read (2026-12-17 20:00Z, from worker memory logs; one replicate's cost was never measured directly). With three workers the study had run 3.5 h with no decision and no output. The workers' private memory moves in lockstep with a repeating low phase of about 20 min that started at 18:13Z and 19:08Z (and about 17:33Z), 40 to 55 min apart. Reading one cycle as one wave of three replicates gives about 40 to 55 min per replicate; that is an inference, not a timing, and the next low-phase start pins it. By code, a replicate is one member-plant panel generated from the 14 GB availability memmap plus `persistent_book_timing` (ridge_multi refits and HAC over all sessions); the split between those two is not measured, so which part dominates is open. At that cost an IC needs 21 replicates to fail (about 5 to 6.5 h), 80 to pass (about 18 to 25 h), up to 100 (about 23 to 31 h), and each further IC repeats the 14 GB mask write and calibration (about 1 h) because `_member_power_problem` runs per IC. Without a counter nobody could tell a stall from a slow wave. First measure the per-replicate split with the progress line, then decide whether the refits, the panel generation or the mask reads are worth speeding up.

Measured, 2026-12-18 01:15Z (this replaces the inferred 40 to 55 min above). IC 0.005 ended `powered=False 1/22 in 31931 s` (1 pass, 21 failures, 22 replicates; the pool finishes the replicates already running when the 21st failure arrives). That is 8 waves of 3 in 8.87 h, so about 66 min per wave at 3 workers (a wave in the memory log: a low phase of about 20 min, rising from 2.4 to 3.6 GB private, then a high phase of 8 to 10 GB). Each IC repeats the front end, about 55 to 60 min (14 GB mask write plus 4-panel calibration), because `_member_power_problem` runs per IC. At 66 min a wave, 21 failures cost 7 to 8 waves (7.7 to 8.9 h), 80 passes 27 waves (29.7 h) and 100 replicates 34 waves (37.4 h). The study printed nothing for the whole 8.9 h, so the run could not be told from a stall until its verdict line.


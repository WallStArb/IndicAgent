---
objective: O1
gate: "the 442 read and both Part C blocks are done and the closure freeze has lifted; then before the next power study"
priority: P2
filed: 2026-12-18
source: opus re-evaluation of the 442 power study (logs/lead/power-study-opus-reeval-1217.md), lead ruling 2026-12-18
claimable: false
---

# Power study: bit-identical speedups for a future run

Not claimable until the 442 book read and both Part C blocks have finished and the closure freeze has lifted: `power.py` is in the persistent-hash closure and the runner is in the e17 closure, so every edit here moves pins. Build it in a detached worktree off `origin/main`, never in place while a study runs, and land it in a key-move batch (`logs/lead/key-move-batch-plan-1217.md`).

Why: IC 0.005 took 31,931 s (about 66 min a wave at 3 workers, memory bound) and each IC repeats a front end of about 55 to 60 min. The study's verdict rule is already the earliest verdict-preserving stop, so the saving is in the code, not the preregistration. Nothing here changes an output bit.

Done when, in this order (the first two need no profile):
1. The 14 GB member mask and the 4-panel calibration reps are built once per study, not once per IC. `write_member_masks` is called inside `runner._member_power_problem`, and the calibration reps depend only on the seed (`synthetic_members.calibrate`), not on the IC. Cache `_row_ranks(combined)` across bisection steps. Saves about 1 h an IC.
2. Running replicates are cancelled once an IC is decided: `power.estimate_power` ends with `pool.shutdown(wait=True, cancel_futures=True)`, so replicates already running finish uncounted (IC 0.005 ended at 22 for a need of 21). Saves up to one wave an IC.
3. Profile one replicate first (cProfile in one worker on a reduced shape, heavy slot free), then take the profile-first list in the order it shows: share the seed-independent moment counts (`cnt`, `n_a`; whether the pair counts are seed independent is unconfirmed) across replicates, which also frees about 0.9 GB a worker; vectorize `MemberRows.rows` per row; draw the null shocks once (`null_shocks` runs twice per replicate); joint ICs per seed only with equivalence shown.
Excluded because they change bits: float32 accumulation, BLAS X'X, cached normals.

Proof: rerun three seeds of the 0.005 report's recorded `outcomes` (p, t) at full shape on the new code and require `float.hex` equality, plus array equality on the prefix arrays at a reduced shape; `tools/gate.py` replays only the committed captures, which may not execute the power path, so this full-shape replay is the proof and the gate result is recorded. Any edit changes `power_code_key`.

Estimates (opus, not profiled): the moment kernel dominates a replicate, member generation is second, HAC is negligible.

## Merged from todo 796 (2026-12-23): Power study memory guard: re-measure before changing it

measure before lowering; 4x9.9 GB reading

Full text: `git show 204020db2:.planning/todos/pending/796-power-study-memory-guard-counts-shared-mask-pages-per-worker.md`.

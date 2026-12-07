# Renaissance layer refinements, additive ideation across L0-L7 and governance (stub)

Date: 2026-07-07. Status: ideation backlog; most items were rebuilt on the v3.5 kernel or retired with the ensemble chain (phase 186). Items cited by path: section L4-1 (migration 219), L4-3 (superseded by the 2026-07-09 decision), section 8 (combiner candidates in `measurement-adaptive-combiner-weights.md`), G-3 (`docs/foundation/principles.md`). Full text: git history before this commit.

Highest-conviction ideas, with the layer id used by citations:
- L1-1 cross-sectional relative-value feature family: all live features were per-symbol time series, none encoded "how does this symbol look relative to the universe now"; the rank columns existed as ghost schema (0 of 36.7M populated). The lowest-IC-bar thesis on the edge-source list needs exactly these.
- G-1 canary predictors: pure-noise and deliberately acausal (time-shifted) columns run through the identical gate stack every rerun; a canary passing `ic_ci_lower > 0` and FDR means the multiple-testing discipline is broken. Became the `is_control` registry flag.
- L3-1 vol-normalized target and L3-2 residual (beta-hedged) target, as measurement-time joins with `forward_returns` immutable (the Component F A/B).
- L1-2 OHLCV microstructure proxies (Corwin-Schultz, Roll, Amihud), also an empirical spread source for the cost kernel.
- L5-1 regime-posterior soft blending instead of hard argmax labels; L5-3 Bayesian averaging over variants instead of champion selection; L5-2 hierarchical family-then-feature allocation; L5-4 trailing-IC adaptive weights.
- L1a-1 family-balanced embedding geometry: z-score then L2-normalize silently weights distance by family population (31 volatility columns vs 3 macro is about 10x more volatility), fix before locking an embedding version.
- L4-1 anytime-valid inference: persist a per-cell e-process (likelihood-ratio e-value on the IC sign) multiplied across corpus reruns; promote at cumulative e > 1/alpha, demote symmetrically; canaries must decay toward zero. Ends the free re-roll on any rebuild. Pilot one tf first (migration 219 piloted 5m pooled cross-sectional cells).
- L4-2 empirical null calibration by circular-shift permutation; L4-3 winner's-curse shrink at champion selection (resolved by the 2026-07-09 decision: no variant-grain shrink, BH across strata plus OOS reporting).
- L6-1 continuous conviction column; L6-2 emission hysteresis; L6-3 meta-labeling gate; L7-1 permutation nulls in every shadow review; L7-3 crowding proxy against public factors; L7-4 cost-sensitivity sweep instead of point costs.
- G-2 pre-committed ablation protocol for ensemble degradation.
- G-3 adversarial review as a cadence: per corpus epoch, for each top predictor produce the strongest artifact argument and a cheap kill test; file the tests as todos. Evidence: three corpus-wide bugs (an eligibility-gate miscount, a long-short imbalance, a stride/window-density bias) were found this way.

Sequencing rule worth keeping: batch every change that moves IC corpus-wide into one rerun window; piecemeal reruns burn cycles and clutter the methodology ledger.

Outcome: surviving ideas live in `docs/research/construction-verdict-ledger.md` and the unified design; the conditioning decision it leaned on is in `docs/research/archive/v3-era-intel-governance-backlog-stub.md`.

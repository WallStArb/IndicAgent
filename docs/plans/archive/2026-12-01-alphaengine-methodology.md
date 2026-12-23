# Retired: the AlphaEngine IC methodology doc (2026-12-01)

The full text is in git history (`git log --follow -- docs/intelligence/intelligence-alphaengine-methodology.md`). The live IC rules moved to `docs/foundation/ic-measurement-methodology.md`, checked against the code.

## What was retired and why

The doc described the deleted ensemble chain (`ensemble_trainer`, `EnsembleICEngine`, `alpha_publisher`) and an IC engine that has since been rewritten as `src/intelligence/measure/`. Parts that no longer match the code: the 54-feature V1 universe (the registry holds hundreds), per-symbol percentile-rank normalization (the measure ranks pooled), walk-forward fold gates, IC-Sharpe ensemble weights, bootstrap-CI gating of ensemble eligibility, and the 20,000-observation IC Sharpe floor.

## Ideas worth keeping

- Empirical-Bayes shrinkage of each feature's IC toward a leave-one-out peer-group prior, accepted only through an out-of-fold gate that compares predictions of a future window, not in-sample fit.
- Two weighting recipes (IC-proportional, and mean-variance with a condition-number gate and fallback), compared by a governed gate and recorded in the concept registry; shrink before combining, not simultaneously.
- An alpha decay protocol: a rolling member-IC monitor triggers a re-solve with no human gate, with a recovery gate. The member monitor (`measure/monitoring.py`) is the surviving piece; the trigger and response were never built.
- Gap-stratified IC (a structurally different return distribution after an overnight or holiday break); never implemented.
- Pre-specify the feature universe before measuring any IC; the count sets the multiple-testing threshold (now E21 and StepM).

## Outcome

Superseded by the measure package and the research-to-production design (E15-E18). Combination and decay belong to the research runner's S7 combiner and the forward runner, not to this layer.

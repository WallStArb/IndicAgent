# Ensemble combiner adaptivity and allocation (stub)

Status: stub 2026-12-18. Four ensemble-combination candidates, checked against live state 2026-08-07; one has a data-driven trigger, two are gated, one has an idle blocker. The full prior text is in git history: `git log --follow -- docs/research/measurement-adaptive-combiner-weights.md`; last full commit `1280dc0a4`. They were E4+ candidates from `docs/research/fable-2026-07-07-renaissance-layer-refinements.md` section 8, each expressible as a `weight_version` variant judged by the old A/B comparison. The ledger row (`docs/research/construction-verdict-ledger.md`) says: gated open since 2026-08-07, overlaps S7's walk-forward ridge, decide there.

## The four candidates

- L5-4, `adaptive_combiner_weights` (trailing-IC adaptive weighting): let the shrunk-IC weights drift (EWMA or Kalman) instead of changing only at batch recomputes. This is the one live candidate. Falsification: a walk-forward update over the per-feature IC series with a pre-specified three-halflife grid spanning an order of magnitude, every cell reported, BH-FDR across the grid, compared out of sample against the periodic-batch weights; no uplift means dead. Blocker on 2026-08-07: `feature_ic_scores_history` held a single `training_window_end` snapshot, degenerate for fitting a halflife. Snapshots accumulate through the archive-before-overwrite step at each recompute, so it was not worth accelerating. Trigger: at least 3 distinct snapshots, tracked in `.planning/seeds/adaptive-combiner-weights-trailing-ic-trigger.md`.
- L5-1, regime-posterior soft blending: score as a posterior-weighted sum over regimes instead of a hard label, to remove the discontinuity at label boundaries. Valid only on the per-symbol HMM side; the cross-sectional regime vector held raw signals, not label probabilities. Blocked behind todo 005 (regime-transition purge), whose finding is that the cross-sectional labels are bucketed per bar with no transition guard. The recommendation was to raise todo 005 to P1 as a live measurement-integrity gap.
- L5-2, hierarchical family-then-feature allocation: allocate across feature families first, then within family, so a large family (134 of 292 features, 46%, in `structure` and `session`) cannot dominate by population. Blocked because the group column was mid-migration into the concept registry (Phase 170 not merged on 2026-08-07). Correctly gated.
- L5-3, Bayesian averaging over variants instead of champion selection: blend variants by accumulated evidence (e-values) to avoid the winner's curse. Needs 3 or more variants and only one existed. Correctly gated.

## Pointers

- `docs/research/data-edge-source-thesis.md`: the `adaptive_combiner_weights` thesis entry.
- `.planning/seeds/adaptive-combiner-weights-trailing-ic-trigger.md`: the trigger tracker.
- `.planning/todos/completed/005-ic-regime-transition-purge.md` and `.planning/todos/completed/118-migrate-feature-domain-into-concept-registry.md`: the L5-1 and L5-2 blockers.

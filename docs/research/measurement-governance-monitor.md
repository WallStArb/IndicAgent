# IntegrityMonitor: drift, decay and ensemble health, reconciled (stub)

Date: 2026-07-02, re-verified 2026-07-06. Status: historical design; the ensemble chain it monitored was deleted in phase 186; the lifecycle and drift ideas were absorbed into the feature lifecycle and `integrity_monitor`. Kept at this path because archived plan docs in `docs/plans/archive/` cite it as their consolidation target. Full text: git history before this commit.

What it did: reconciled a 10-doc cluster (drift detection, IC decay, ensemble lifecycle, health guardian) whose consolidation had dropped real content and whose schema proposal was overruled by decision D3 (lifecycle state lives in the registry, never in measurement tables).

Ideas worth keeping:
- Lifecycle state is not a measurement fact: `feature_ic_scores` carries facts and per-run gate evaluations; promotion, demotion and shadow state live in the registry.
- Shadow recovery is evidence-based (consecutive passing runs plus a minimum count of independent observations, counters reset on re-demotion), not a calendar cooldown. A restored `pre_shadow_weight` is dead state when the trainer recomputes every weight from scratch, so promotion restores weight purely by status flip.
- Ensemble health has three independent conviction sub-tests, not one: stability, calibration (reliability, Brier), distribution health; plus a feature-coverage check.
- CUSUM on ensemble IC as a staged early warning that detects developing degradation before a static threshold trips.
- Distribution drift: regime-conditioned KS windows and a signed Wasserstein distance.
- Cascade reasoning and a retrain spec link decay to retraining.

Outcome: `src/intelligence/` feature lifecycle, `integrity_monitor` table, `docs/foundation/` registry docs.

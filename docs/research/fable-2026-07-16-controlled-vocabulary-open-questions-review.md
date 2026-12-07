# Controlled vocabulary open questions review (stub)

Date: 2026-07-16. Status: answered; V1 drove migration 233's namespace seeds. Full text: git history before this commit.

Questions: (1) the `regime_cross_sectional` namespace scope given the live 15-label, two-`regime_group` finding; (2) which host runs the vocabulary drift audit.

Findings:
- V1 (HIGH): `market_regimes` carries 15 `(regime_group, regime_label)` pairs: `equity` 9 labels (`{low,mid,high}_{bull,neutral,bear}`) and `rates` 6 labels (`{flat,steep,inverted}_{tight,wide}`). One 15-code namespace recreates inside the registry the defect the Label Identity Invariant (a label is only meaningful as a (dimension, label) pair) was written against; equity-only leaves a live taxonomy unregistered. Resolution: two sibling namespaces seeded in one build, `regime_cross_sectional_equity` (9 codes; vol-tier and direction groups) and `regime_cross_sectional_rates` (6 codes; curve-shape groups flat/steep/inverted with 2 members each, width groups tight/wide with 3 members each). Namespace equals dimension. Drift queries scope by `regime_group`.
- V2: scoped audits have a blind spot (a future third `regime_group` drifts past both queries); add one bounded `SELECT DISTINCT regime_group` query compared against the registry's known qualifiers.
- V3 (HIGH): every candidate host daemon (bar auditor, data-quality auditor, service auditor) was disabled and dead, and each fails on separation of concerns (the service auditor checks liveness, not table contents). Ship the audit as an importable module (beside `vocabulary_service.py`) writing `monitor_type='vocabulary_drift'` to `integrity_monitor`, wrapped in a thin oneshot CLI and chained into the corpus pipeline run, which is when new regime labels actually appear. No new unit or timer.
- V4: two factual errors in the phase research (the bar auditor was not running; the dev sandbox is the production host) must not propagate into plans.
- V5: the watchdog fleet was entirely dark; the drift window must tolerate batch-stale sources (`market_regimes` max ts was 9 days old).

Outcome: migration `production/migrations/233_controlled_vocabulary_seed_namespaces.sql`; `docs/foundation/controlled-vocabulary-registry.md`; `src/config/vocabulary_service.py`.

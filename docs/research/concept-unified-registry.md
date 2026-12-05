# Unified Concept Registry

**Status:** Closed design history. Phase 170 closed the `feature`-domain migration on 2026-08-10 (migrations 310/311 dropped `feature_registry`/`feature_transition_log`); the UCR's stable mechanics moved to foundation level.
**Canonical doc:** [UCR](../foundation/unified-concept-registry.md) holds the schema, the nine invariants, `ConceptRegistryService`'s two call surfaces, domains and migration history. `ConceptRegistryService` (`src/intelligence/concept_registry_service.py`) is the sole feature-lifecycle writer; the retired `ic_engine.py` post-run hook that once routed to it is gone with the v2.x chain (deleted phase 186).
**Decision:** one cross-tier lifecycle governance system under one schema and one service: `concept_registry`/`concept_gate`/`concept_transition_log`/`concept_annotation`, lifecycle `candidate → shadow_only → active → deprecated`, gates proven against statistical evidence with minimum observation floors stated against effective N.

Ideas worth keeping:

- The gate proves, the annotation explains; never invert.
- Recipes are governed, outputs are facts: a feature definition is a concept; the
  values in `feature_vectors` are fact rows. Measured tag assignments are facts too
  (ITR territory), never a Concept Registry domain.
- `concept_gate_stack` answers "one schema, really?": shared discipline (status enum,
  transition log, invariants), not forced identical gate columns; the confluence
  six-gate stack and regime_model cascade use it, the other domains never touch it.
- Per-stratum promotion without multiplicity correction is selection bias; scope is
  pre-registered per regime_scope.
- `alpha_pattern` was retired outright (not reserved): its scope is fully absorbed by
  `feature_interaction`/`confluence`/feature-grain analog predictors.
- Invariant 7: p-value alone is insufficient; promotion floors are stated against
  effective N under autocorrelation. Invariant 9: status transitions are
  compare-and-swap. Invariant 8: evidence binds to an implementation version
  (`metadata.apr_namespace`; watch `config_history` for version changes).
- Rejected alternatives (2026-07-06 stress-test): full event-sourcing (departs from
  APR's proven hybrid), a graph database engine (recursive CTEs over edge tables
  suffice), full per-tier storage separation (the v2.x sprawl is the cautionary tale),
  merging UCR into APR (different questions). The ten-table reference architecture
  stays unbuilt by design; the four-table MVP is what shipped.
- The 2026-08-10 DROP authorization rested on a static parity check because the
  planned dynamic dual-write evidence was structurally unreachable (every in-sample
  window clamps to `alpha.validation.oos_start`); the in-migration RAISE EXCEPTION
  guards still ran inside the DROP transaction. Explicit user direction authorized it.

Full text as of commit 007deb2d6 (git history holds the 1313-line design, revision
history 2026-06-28 to 2026-08-10).

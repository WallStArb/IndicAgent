# Concept Governance Registries

**Status:** Closed umbrella index. The framework is live and each registry type's stable architecture is documented at foundation level; this page holds the decision and pointers only.
**Type:** Umbrella index for the four governance registries
**Decision (2026-08-08):** every runtime-governed knowledge domain lives in a structured registry, not in scattered tables or hardcoded constants. Three complementary types, siblings not dependencies:

| Type | What it governs | Canonical doc |
|------|-----------------|---------------|
| Type 1, Parameter (APR) | Tunable numeric values (thresholds, weights, periods, preferences) | [APR](../foundation/adaptive-parameter-registry.md) |
| Type 2, Lifecycle (UCR) | Evidence-gated research artifacts (feature concepts, ensemble strategies, HMM variants) | [UCR](../foundation/unified-concept-registry.md) |
| Type 3, Vocabulary | Static taxonomies: instrument tags (3a, ITR) and domain enums (3b, CVR) | [ITR](../foundation/instrument-tag-registry.md), [CVR](../foundation/controlled-vocabulary-registry.md) |

All four shipped: APR (`config_schema`/`config_state`/`config_history` plus `ConfigService`), UCR (four-table MVP plus `ConceptRegistryService`, `candidate → shadow_only → active → deprecated`), ITR (Phase 146, `TagCalibrator`), CVR (Phase 161, `VocabularyService` plus `VocabularyDriftAuditor`).

Ideas worth keeping:

- The three types are independently valuable; they share no writes and no schema.
- Recipes are governed, outputs are facts: a feature definition is a UCR concept, the
  values in `feature_vectors` are a fact table; a strategy definition is governed, its
  emitted events are facts.
- UCR governs whether a candidate deserves to exist; APR governs which value is best
  for a setting whose existence is settled. They never merge.
- UCR's shared discipline is status enum, transition log and invariants, not forced
  identical gate columns (`concept_gate_stack` is an optional per-domain extension).
- Pre-2026-08 history and the per-domain vetting argument live in
  [the UCR design history](concept-unified-registry.md); the retired sibling systems
  (`feature_registry`, the v2.x `shadow_registry`) are gone, not migrating.

Design histories: ITR `git show 483a90e2a:docs/research/stratification-instrument-tag-calibrator.md`, CVR
`docs/research/concept-controlled-vocabulary.md`. Sibling umbrella (what state or kind
an instrument is in, versus what is tuned or promoted):
`docs/research/archive/v3-era-intel-governance-backlog-stub.md`. Renaissance framing:
`docs/foundation/principles.md`.

Storage decision for APR, CVR, UCR, ITR and SCH (all stay database tables, 2026-12-19) is recorded in each registry doc under "Storage decision"; the semantic layer verdict is in `docs/ideas/platform-semantic-and-entity-layer.md`.

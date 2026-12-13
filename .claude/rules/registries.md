---
paths:
  - "src/**"
  - "services/**"
  - "production/migrations/**"
---

# Registries

Moved from the root `CLAUDE.md`; same authority. Loads when a matching file is read.

- **ITR** (`tag_vocabulary`/`instrument_tags`): claims about what an instrument is or how it behaves live here, never in hardcoded symbol lists. Human rows are never expired or overwritten by `TagCalibrator`. Materiality gates through `is_materiality_eligible()`, never `passes_materiality` alone. `docs/foundation/instrument-tag-registry.md`.
- **CVR** (`controlled_vocabulary` via `VocabularyService`): valid codes per namespace, cached at init, never merged with ITR. `docs/foundation/controlled-vocabulary-registry.md`.
- **SCH** (`classification_node`/`instrument_classification`, scheme `indicagent_v1`): asset class > sector > industry group > industry, point in time and append-only; reclassify = close `valid_to` + insert, same-UTC-day writes only. Read via `ClassificationService` or `current_level_name_sql()`. `docs/foundation/security-classification-hierarchy.md`.
- **UCR** (`concept_registry`): `candidate -> shadow_only -> active -> deprecated`. Only `ConceptRegistryService` flips a status; no LLM or proposer override, ever. `feature_lifecycle` is the sole feature-domain writer. `docs/foundation/unified-concept-registry.md`.

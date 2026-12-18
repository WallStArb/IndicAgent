# Controlled vocabulary (stub)

Status: stub 2026-12-18. Design history; Phase 161 shipped 2026-07-18. The canonical doc for the live schema, `VocabularyService`, drift auditor and namespaces is `docs/foundation/controlled-vocabulary-registry.md`. The full prior text is in git history: `git log --follow -- docs/research/concept-controlled-vocabulary.md`; last full commit `75726b317`. Type 3 (static taxonomy) in `concept-governance-registries.md`.

## Rationale kept

- The problem: 10+ domain vocabularies had no discoverable metadata. Two taxonomies are easy to confuse: the per-symbol HMM regime (5 labels, `feature_vectors.regime`) and the cross-sectional regime (9 labels, `market_regimes.regime_label`). A `namespace` key makes the distinction machine-readable; this was the build's main correctness win. The `tf` / `timeframe` column-name split is handled because the registry is keyed by vocabulary, not column.
- Three tables (`controlled_vocabulary`, `vocabulary_group`, `vocabulary_group_member`) were kept over a `groups TEXT[]` column. Groups carry their own label and sort order for dashboard panels, and a derived flag such as `is_winning_outcome` is one equi-join, not an `ANY()` predicate. The drift-check binding (which enum or column a namespace mirrors) lives in code registration, not in the table, because the table must not govern its own verification.
- Staging order inverted on 2026-07-06. The signal ledger tables were archived 2026-07-02, so seeding their three namespaces first would have built dead vocabularies. The core build seeds the live namespaces (`regime_hmm`, `regime_cross_sectional`, `timeframe`, `asset_class`, `tier`); the archived ones (`signal_outcome`, `entry_type`, `signal_status`) wait for a revival. The drift audit itself counts as a consumer, so a dashboard widget is not required before seeding.
- Divergence check design. Enforcement authority stays per namespace (PG ENUM, Python enum, or the writing service); the registry is a read-only projection and never a runtime write gate, which would put a registry lookup on hot write paths and invert the DAG.
  - ENUM-backed namespaces: three-way startup check of registry rows, Python enum members and the live `pg_enum` catalog; any pairwise divergence is a hard crash.
  - Column-backed namespaces: a declared source column and a periodic audit of `SELECT DISTINCT` over recent chunks only, in an existing auditor daemon. Data-superset drift (a live value the registry lacks, so consumers silently drop rows) alerts loudly; registry-superset is informational and is what `is_deprecated` is for. An alert, not a crash, because the defect is in the writer or a stale migration.
  - Residual accepted risk: a new label can exist for one audit interval before it alerts; no data is lost, only unlabeled.
- `session_type` was demoted: it appears only in archived v2.x tables.

## Out of Scope: Hierarchical Instrument Classification

An earlier revision proposed a self-referencing `parent_code` for GICS-style classification. It was retracted: classification is instrument-scoped reference data whose load-bearing half is effective-dated, exclusive-per-scheme membership, the wrong shape for this metadata registry. The design lives in `docs/research/stratification-security-classification-hierarchy.md`; the two systems stay decoupled. The Concept Registry's `domain` column likewise stays a plain `CHECK` constraint, not a vocabulary namespace.

## Pointers

- `docs/foundation/controlled-vocabulary-registry.md`: canonical current state.
- `docs/research/concept-governance-registries.md`: the registry framework.

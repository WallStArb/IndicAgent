# PrecedentEngine: non-parametric retrieval as a predictor family (stub)

Date: 2026-07-02 (v2.0, renamed 2026-07-13). Status: design, never built; the canonical definition cited by the glossary and naming system (the D4 rescope). Per the unified design (2026-09-26) its outputs enter books as family members; the ensemble machinery it assumed is deleted. Full text: git history before this commit.

Core idea: ask whether a bar like this has been seen before and what happened next. Embed each bar's feature state, store it beside what price did afterward, retrieve the K nearest by cosine distance. No functional form, no fitted parameters.

D4 rescope: the original (May-June 2026) design built a parallel measurement stack (its own forward-returns table, IC factory, scoring engine, combiner). The durable contribution is only the retrieval substrate plus a family of precedent predictors measured by the one canonical engine; every parallel layer is deleted. It is never "System 2" or independent.

Embedding rules worth keeping:
- Per-feature rolling point-in-time standardization (z-score or percentile) before concatenation; never global normalization.
- Categoricals (regime, structure, session) are retrieval filters, not vector dimensions; filter labels resolve as (dimension, label) pairs.
- Stable versioned feature ordering; L2-normalize; `embedding_version` bumps on any change to (feature set, normalization, ordering) and vectors across versions are never compared.
- Family-balanced scaling (a family with 31 columns otherwise dominates distance over one with 3).

Retrieval demands: distance-weighted neighbor sets, never equal-weighted; the null result (nothing within `max_distance`) is a first-class return value, never a silent nearest-available fallback; regime-conditioned retrieval as a hard filter; staleness and version gates. Interface: `retrieve(query_vector, scope, k, candidate_k, regime, max_distance)` returning distance, regime and canonical executable open-to-open forward returns joined from `forward_returns` (the substrate never writes outcome labels). pgvector HNSW does plain cosine only, so IC-weighted similarity is re-ranking of a generous candidate set, built only if plain cosine shows IC.

OOD monitor: the running rate of null or near-null retrievals is a nearly free standing risk signal that can precede a parametric regime break; it measures and surfaces and does not act. The per-bar nearest-neighbor distance is one fact with three consumers (the predictor column, an `ood_distance` stratification dimension, the null-rate aggregate).

Predictors from the K precedents: a full empirical forward-return distribution (percentiles, moments, shape label such as `tight_unimodal`, `bimodal`, `fat_left_tail`, `flat`, `null`), and four candidate sub-scores: `directional_hr`, `expected_r` (distance-weighted mean, canonical log-return units), `sharpe_horizon` (expected_r over the std of precedent returns), `alignment_z` with `coherence` (multi-TF, deferred). A nightly batch writes them as predictor columns; one `embeddings` table keyed (entity_type, entity_id, scope, computed_at) with an HNSW cosine index; `similarity_pairs` cut until a consumer exists.

Open questions kept: storage grain of predictor columns; one embeddings table vs one per entity type; standardization window (placeholder 90 days); null-distance threshold (placeholder 0.25); whether IC-weighted re-ranking is ever built; embedding-version migration policy (re-embed all history vs grow the comparable window); the distance-weighting kernel.

Outcome: `docs/foundation/glossary.md` (PrecedentEngine), `docs/foundation/naming-system.md`, `docs/research/construction-verdict-ledger.md`.

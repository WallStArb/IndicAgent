# V3 top-down architecture from the core value (stub)

Date: 2026-07-02. Status: historical clean-sheet proposal; the pipeline was re-founded by the unified design of 2026-09-26 (E18) and the ensemble chain deleted in phase 186. Full text: git history before this commit.

Core value anchored on: alpha is demonstrated empirically before any weight is assigned, and IC is measured on the full unbiased feature corpus. Method: Musk 5-step, requirements first.

Ideas worth keeping:
- One predictor-agnostic measurement engine (a pure stats kernel plus one batch service) instead of four implementations of IC(predictor, forward return). Two ways to measure IC is one way to fool yourself.
- A retrieval engine is a substrate plus a family of predictors inside the one pipeline, not a peer pipeline with its own forward-returns table, IC factory and combiner.
- Regime stratification is a hypothesis, not truth: a causal per-bar label whose only job is to sharpen IC estimates, and it must earn its cells (orthogonality gate plus substitution test).
- Registries collapse to three types: APR (value-mutable parameters), concept registry (evidence-gated lifecycle), vocabulary (static taxonomy including tags).
- Measurement and decision live in separate tables: a threshold is a decision and never belongs in a measurement table; lifecycle state belongs in the registry.
- Instrument identity splits exposure tags (what a security is; drive peer sets and routing) from sensitivity tags (what it correlates with; drive features and risk only).
- Conditioning and identity foundations come before retrieval work, because retrieval hard-filters on regime labels and a wrong label silently pollutes every neighbor set.
- Retire plugin-era signal producers by default; route the rare exception through the predictor abstraction with no adapter layer.
- The epistemology is not broken: unconditional corpus, executable returns, OOS holdout, BH-FDR, walk-forward, pre-committed criteria, APR, content-keyed idempotency, Ring 0/1/2, one canonical writer per fact. Every proposal consolidates within it.

Outcome: synthesized into `docs/foundation/business-requirements.md` and the unified design; the registry taxonomy is `docs/research/concept-governance-registries.md`.

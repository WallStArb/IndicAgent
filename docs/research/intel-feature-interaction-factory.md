# Interaction Factory (stub)

Date: 2026-07-01 (pilot 2026-07-10, v2 section 2026-07-24). Status: the combinatorial generator is superseded by the curated, theory-motivated interaction layer (phase 151 / construction ledger row "Curated interaction layer"); the generated-family grammar is todo 440. Full text: git history before this commit.

What it proposed: a candidate-generation strategy, not a service. Enumerate every valid pairwise combination of atomic features (product, ratio, trailing rolling correlation; about 20,000-30,000 candidates) and hand the list to the existing IC engine and promotion pipeline, to avoid human-curated interaction bias.

Evidence kept: the todo 037 pilot (2026-07-10) measured 8 hand-picked interaction primitives for incremental IC after controlling for parent atomics (partial correlation, BH-FDR): 192 of 864 cells (22.2%) passed, broad across all 8 features (6.5%-30.6% each). The atomic set is not IC-saturated. The curated 20-30 term family remains the highest-value ensemble candidate and was never run at full scale.

Why the full generator was rejected: flat BH-FDR at about 30,000 simultaneous candidates loses power and yields survivors nobody can reason about, regardless of whether the premise is true.

Statistical rules worth keeping:
- Multiple-testing correction explicit and batch-scoped (about 1,000-1,500 false discoveries uncorrected at 30,000 candidates).
- Rolling correlation strictly trailing, window [t-N, t].
- Two-stage funnel with a cheap prefilter for compute; workers compute-only, one serial writer; canonical unordered pair ordering.
- Operation validity: products need bounded or z-scored inputs; ratios need a positive denominator bounded away from zero (per-feature sign and scale metadata); correlations need in-window variance.

v2 power-preserving design (2026-07-24, a candidate, never built or reviewed): constrain generation to crosses against a short principled set of structural axes (regime, vol regime, trend direction, cross-asset divergence, liquidity); two-stage independent filtering on a split the final test never touches; knockoff filters (Barber and Candes 2015) for real FDR control; an effect-size floor on |partial IC|; a structural-redundancy prefilter before the test pool; require replication on an independent window, not one FDR pass. Sequencing: do not build before the curated layer's actual hit rate is known.

Not in scope: 3+ way interactions, theory-embedded inputs (HMM state, zones), runtime computation in production.
Demotion is needed for any promoted feature, independent of this idea (todo 015).

Outcome pointers: `docs/research/construction-verdict-ledger.md`, `docs/ideas/base-feature-scouting-and-the-research-ladder.md`.

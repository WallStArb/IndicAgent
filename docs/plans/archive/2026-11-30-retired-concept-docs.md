# Retired concept and intelligence docs (archive stub)

**Date:** 2026-11-30 (todo 711)
**Replaced by:** `docs/foundation/layer-map.md` (the layers as built) and
`docs/plans/2026-09-26-unified-research-to-production-design.md` (the adopted design).
**Full text:** git history; `git log --diff-filter=D -- <path>` finds the deleting commit, and
`git show <commit>^:<path>` prints the last version.

These docs described the v2.x signal pipeline and the v3.0 AlphaEngine ensemble chain, both
deleted (v2.x in phase 185-45, the ensemble chain in phase 186). The ideas below still inform the
design; the mechanisms do not exist.

| Deleted path | Idea worth keeping |
|---|---|
| `docs/architecture/architecture-v3-alphaengine-pipeline.md` | Who decides what matters? If the answer is "the researcher", reconceive it: hypotheses are measured by the data, not encoded into the pipeline. |
| `docs/intelligence/intelligence-alphaengine.md` | Same epistemology: no hand-built confluence rules; features compete on measured, out-of-sample IC. |
| `docs/intelligence/intelligence-layer-architecture.md` | Name a layer by its job, not by its one mechanism (HMM, IC, Ledoit-Wolf), so a second mechanism can join the layer later. Its Stage 0-4 numbering is retired; the research layer's S0-S9 codes are the live ones. It also named mutual information as a candidate second edge-measurement mechanism beside rank IC (never built). |
| `docs/intelligence/intelligence-alpha-frames-and-feature-lifecycle.md` | Feature status follows data quality: candidate, active, shadow_only. Now `concept_registry` with evidence in `concept_evaluation` (`docs/foundation/unified-concept-registry.md`). |
| `docs/concepts/adaptive-intelligence.md` | Every component earns its influence by statistical proof and loses it when the evidence degrades (now the counted-evidence rules, E15-E18). |
| `docs/concepts/evidence-graded-signals.md` | Agreement between correlated sources adds no information; only independent evidence compounds. |
| `docs/concepts/extrinsic-confidence-layer.md` | Market context is a feature to learn from, not a gate to filter on: annotate, never suppress. |
| `docs/concepts/progressive-intelligence-extraction.md` | Each layer's output is the next layer's prerequisite; nothing above computes on data below that is not clean. |
| `docs/concepts/signal-ledger-architecture.md` | Record every candidate the system considered, not only the winners, or the training set is biased. Live successor: every attempt is counted in `research_run`. |
| `docs/concepts/plugin-composability.md` | Declare each node's inputs and outputs and let the graph order them. The plugin protocol itself was rejected. |
| `docs/concepts/swarm-intelligence.md` | A composite of specialists needs independent members and a mandatory skeptic, or agreement is groupthink. Never built. |

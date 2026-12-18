# Security Classification Hierarchy (stub)

Status: stub 2026-12-18. Design record. Layer 1 was built in Phase 182 (2026-09-25) as the `indicagent_v1` scheme (migrations 364 and 365); the canonical doc is `docs/foundation/security-classification-hierarchy.md`. Layer 2 (custom soft taxonomies via `tag_vocabulary.parent_tag`) is unscheduled design, gated on a concrete custom-classification research question. The full prior text is in git history: `git log --follow -- docs/research/stratification-security-classification-hierarchy.md`; last full commit `cddd0dfcd`. Cited by `docs/foundation/glossary.md` (classification scheme versus taxonomy), `docs/foundation/instrument-tag-registry.md`, `src/config/classification_seed.py` and the Phase 182 plans. Mentions of the old ensemble chain, ic_engine and AnalogEngine in the original are historical.

## Two separations drive the design

1. Taxonomy (the tree) and membership (which node a security belongs to) are different concerns; every consumer queries through membership, so a `parent_code` column on a vocabulary table solves only the half nobody queries.
2. Authoritative and hypothesized membership are different epistemic objects. A GICS assignment is external reference data: single-valued, not falsifiable by us. A mechanism-of-action assignment is our own multi-valued, testable claim, which is what `instrument_tags` and the TagAuditor are built around.

Custom layers cross GICS boundaries (Pfizer, a pharmaceutical, and Amgen, a biotechnology name, both carry prostate-cancer franchises), so the design is one strict tree per external scheme plus independent soft trees attached to the security, not one deep tree.

## Layer 1 - strict external classification

Three tables: `classification_scheme`, `classification_node` (`parent_code`, `level`, derived `path`, `valid_from` / `valid_to`) and `instrument_classification` (symbol, scheme, deepest known code, `valid_from` / `valid_to`, `source_ref`), with a partial unique index giving exactly one current assignment per (symbol, scheme). Deliberate points kept:

- No `weight`, `confidence`, `evidence` or `source` columns: absence is the design.
- Store the deepest node only; derive ancestors. Assignment above the leaf is allowed, and a consumer asking for an unreached level gets NULL, mapped to a scheme-qualified `unclassified` label (for example `gics:unclassified`) so the stratum stays visible.
- Reclassification never overwrites: close the old row, insert the new one.
- Node immutability invariant (2026-07-06): `parent_code` and `level` are immutable per `(scheme, code)`; the seeding migration hard-fails on a disagreement. `name` updates in place (stratification keys on codes). GICS is safe because reparenting mints a new code.
- `instrument_classification.symbol` is `ON DELETE RESTRICT`: instruments are deactivated, not deleted.

## Point-in-time correctness is the reason Layer 1 must be purpose-built

GICS is not static (September 2018 created Communication Services and moved Facebook and Alphabet out of Information Technology; March 2023 moved payment processors to Financials). Every historical join is an as-of join, `valid_from <= bar_date AND (valid_to IS NULL OR valid_to > bar_date)`. Never backfill history from a current snapshot: if point-in-time history is unavailable, membership starts at onboarding and accumulates forward.

## Layer 2 - custom soft taxonomies

One column, `ALTER TABLE tag_vocabulary ADD COLUMN parent_tag TEXT REFERENCES tag_vocabulary(tag)`. Membership stays `instrument_tags` (weight, source, evidence). Rollup is `MAX` over descendant weights (noisy-OR rejected as rewarding enumerated weak sub-tags). The two layers share no foreign key. Retrospective studies grouping historical bars by current tag weights are look-ahead unless restricted to post-assignment data or labeled hypothesis-generation.

## Alternatives rejected, registry family, staging

- Rejected: A, `parent_code` on `controlled_vocabulary`; B, everything in tags; C, one membership table for both models; D, a grand unifying registry. No umbrella implementation: it is a Type 3 (static taxonomy) sibling in `docs/research/concept-governance-registries.md`, and the Concept Registry is not involved.
- Consumers (stratification dimensions `gics_sector` and `gics_industry` as `StratificationDimension` providers with scheme-qualified labels, peer neutralization, peer baskets, exposure aggregation, thematic contagion routed through a peer-feature family before any confluence gate, and human-facing lookup that renders epistemic provenance) are detailed in the original.
- Staging: Layer 1 trigger is the first phase that onboards individual equities; Layer 2 trigger is the first custom-classification research question with a defined measurement.
- Open questions: GICS licensing and point-in-time sourcing, issuer versus symbol identity, the rollup operator, a second scheme (ICB or SIC), and `parent_tag` cycle enforcement.

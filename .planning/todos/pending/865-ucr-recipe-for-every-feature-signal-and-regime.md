---
objective: O2
status: pending
priority: P1
filed: 2026-12-31
source: owner 2026-12-31, chief window ("msybe ucr is what i thought"; "i thought that was our sop and plan")
owner: lead
claimable: false
---

# The concept registry holds a recipe for every feature, signal and regime

Absorbs no todo; takes the three concept-row boxes of [603](../deferred/603-base-feature-scouting-and-data-adjacency-register.md).

## What it gets us

Any feature, signal or regime can be recomputed from a written definition, so new data or a new vendor means a rerun and not a
reconstruction. Unified design 10.2 (UD-13) makes UCR the recipe book. It is not one yet: recipes are written when a spec is
registered, so a feature no spec ever named has none. The chief's read-only count of 2026-12-31: 11 of 326 features, 5 of 80
families, 14 of 18 members.

## Order and gates

Runs as one piece of work with [858](858-macro-and-sector-regime-layer.md), after the 442 read and before the one feature rebuild,
the second stage of [846](846-dividend-data-fix.md) (lead 2026-12-31). Design and scheduling only until the read. The S6 ledger is
the only writer of recipes; `scripts/research/seed_hmm_recipes.py` shows a one-off command that hands it a set.

## Open

- [ ] Generate recipes for every registered feature from the kernel registry and APR (`code_pointer`, `params`,
      `inputs`, `apr_values`), not by hand, and check the count against the registry so a new feature without one fails.
- [ ] Do the same for signals, families and members without a recipe, or record why one has none.
- [ ] Decide whether regimes are a recipe domain. The typed domains today are `feature`, `family`, `member`, `combiner`,
      `construction_rule`, `book` and `method`. Default (lead, owner veto): one shared pure function per regime with a runnable
      command around it, computed on read; store output only when a consumer needs it (design in 858).
- [ ] Recompute regimes on the current data once that code exists; the old values are not reproduced number for number
      (vendor change). Owner 2026-12-31: "new data is better tobrecompute as long as we rebuild the codecas a
      microservice that can be run and compute from our ideas in cvr or wherewver we save and maintain our logic".

From 603 (merged there from 606):

- [ ] (606) A stored-column landing registers its `concept_registry` candidate row in the same change (`ConceptRegistryService` or the migration 585 template).
- [ ] (606) CI reconciliation: every stored numeric `feature_vectors` column has a concept row; every active row has a column or a kernel-only annotation.
- [ ] (606) Fix the stale "reasons are unpersisted" help text in `scripts/ops/alpha/ops_concept_registry_override.py`.

The help text in the third box is on `--reason`: it says the text is not persisted, while the script writes it to
`concept_transition_log.notes`.

## Done when

Every registered feature, signal and regime has a recipe a test can recompute, and a new one without a recipe fails a check.

Old text: `git show fe1ec86f3:.planning/todos/pending/865-ucr-recipe-for-every-feature-signal-and-regime.md`, and for the three
boxes `git show fe1ec86f3:.planning/todos/deferred/603-base-feature-scouting-and-data-adjacency-register.md`.

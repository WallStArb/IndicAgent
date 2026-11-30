---
status: pending
objective: O3
priority: P2
filed: 2026-11-30
source: IC measure of run 903dd334 (lead indicagent-ea, 2026-11-30); traced by indicagent-de
claimable: true
---

# Finish removing days_to_month_end, and name the missing features in ic_measure's warning

## What

The IC measure of corpus run 903dd334 logs `ic_measure.feature_names_missing table=feature_vectors missing=1`. This shows in the 07:09:27Z RSS check and in the real run at 07:28:07Z. The warning gives a count, not the name (`services/ic_measure.py`, `feature_names`).

The missing name is `days_to_month_end`, and the gap is deliberate but only half done:

- Todo 115 (completed 2026-10-01) proved that `days_to_month_end` is exactly `1 - month_position`. Plan 186-24 checked this to 1e-6 on SPY at 5m, 15m, 1h and 1d.
- Migration 425 dropped the column from feature_vectors.
- Todo 115's fix also asked for the compute and the `FeatureVector` field to be removed. Neither was done. Today:
  - `kernels/calendar.py` still computes it (`_days_to_month_end_fraction`, plus its output slot).
  - The kernel registry's `feature_columns()` still lists it.
  - `FeatureVector` still has the field.
  - `feature_vector_persistence.FEATURE_VECTORS_DROPPED_FEATURE_COLUMNS` excludes it from the writer by name.
- The concept registry (UCR) row is `deprecated`, and `month_position` is `active`.

The cost is a computed-then-discarded value on every bar, plus a warning that fires on every IC measure for a known, intended gap. That warning would hide a real missing feature behind the same count.

## Scope

1. Delete `days_to_month_end` from:
   - the calendar kernel (the function, the output name and the assignment)
   - the registry
   - `FeatureVector`
   - `FEATURE_VECTORS_DROPPED_FEATURE_COLUMNS`
   - the kernel parity fixture manifest
   - the tests that name it (`test_feature_vectors_rows.py`, `test_feature_vectors_schema.py`, `test_backfill_feature_factory.py`)

   Keep the UCR row `deprecated`; only `ConceptRegistryService` flips a status. `test_ops_concept_registry_override.py` uses the name only as a CLI argument, so it can stay or take another deprecated name.

   The schema test pins the dropped set to the 186-24 evidence file. Keep the evidence file as the historical record, and pin a reasoned list of names dropped and then deleted from the registry instead.
2. Make `feature_names` log the missing names (a sorted list), not a count, and the same for the names beyond `FeatureVector`. After item 1 the expected missing set is empty, so the warning only fires on a real gap.
3. Confirm a unit check holds every `FeatureVector` field to a feature_vectors column or to an explicit exclusion with its reason.
   - `test_feature_vectors_schema.py` already pins the table to the registry's `feature_columns()` with reasoned dropped and retired lists.
   - Check that `FeatureVector`'s fields are pinned to the registry. `test_kernel_registry.py` may already do it. If no test does, add the one assert.
4. Grep for any reader outside these files, such as docs, a `feature.*` APR key or a research spec, before deleting. This is todo 115's consumer audit.

## Timing

Items 1 and 2 edit the kernels, `FeatureVector` and `services/ic_measure.py`. So they move `rebuild_code_key` and the ic_measure job keys. They wait until the 903dd334 IC measure is finished and not resumable (landing runbook, flag 1).

Land them in the same window as the re-pin batch, so the keys move once. Then recompute `rebuild_code_key` and the job keys on the combined head and record them.

## Done when

- `days_to_month_end` has no reader or writer left in `src/`, `services/` or `tests/`.
- `feature_names` names what is missing.
- An IC measure at the new head logs no `feature_names_missing`.
- The unit suite and lint_env_check exit 0, and an independent review converges.
- `repro_frozen` is not owed: there is no edit under research or statistics. If an edit turns out to be needed there, run it.

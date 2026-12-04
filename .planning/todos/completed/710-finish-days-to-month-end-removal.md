---
status: completed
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

## Findings (worker on wip/710-on-repin, 2026-11-30)

Built on the re-pin batch head 2b267e023 (origin/wip/repin-batch-r2); code commit 5f41a6d99.

- `rebuild_code_key`: 150d22633f3c on 2b267e023, df3c7e0102ca with 710 (full `df3c7e0102cacf16da568994370fc28ae242ae9fe2b76bc973eed15e9335dae4`). The todo 692 ledger draft names the new key. The ic_measure job keys move too (`services/ic_measure.py` changed).
- Item 1: the kernel helper, output slot and assignment, the `FeatureVector` field (283 fields now) and the vulture entry are gone. `FEATURE_VECTORS_DROPPED_FEATURE_COLUMNS` is deleted outright: after this change none of its names is a registry column, so it filtered nothing. The writer's 305 numeric columns are unchanged in name and order, and the production golden digests are unchanged. The parity manifest drops the name from `columns` and `numeric_columns`; its digests are keyed by name, so no other column's parity bytes move. The schema test keeps the reasoned 186-24 dropped list, pins it (and the metadata list) to the evidence file, and asserts none is a registry column.
- Item 2: `feature_names` logs `missing=[sorted names]` and `extra=[sorted names]` (with `table`); a test checks both lists and that a table holding every field logs neither.
- Item 3: no test pinned `FeatureVector` fields to the table directly (`test_kernel_registry.py` pins them to the registry only). `test_feature_vectors_rows.py` now asserts every field is a feature_vectors column, with no exclusions.
- Item 4: one real reader outside the listed files, `scripts/ops/alpha/ops_broadcast_feature_audit.py`'s D-02 floor, which would have reported a hard stop on every `--persist` run; the name is removed and a test pins the floor to the table's columns. No `feature.*` APR key, research spec, config or `docs/foundation` doc names it. Left as history: migrations, the 186-24 evidence file, `docs/analysis`, `docs/research` and planning docs, and the usage example in `ops_concept_registry_override.py` (how the UCR row was deprecated). The override test now uses a neutral name. The UCR row stays `deprecated`.
- Gates: full unit suite at -n 4 exit 0 (9685 passed, 10 skipped); ruff, black and `check_glossary` clean. `lint_env_check` exits 1 on two steps that fail identically on 2b267e023 without this change: mypy-baseline reports 1 new `note` (reproduced on the base tree), and duplicate-tests flags `test_allow_list_has_no_stale_entries` in `test_apr_read_boundary.py` (todo 700, in the batch) and `test_market_data_ohlcv_boundary.py`. Both belong to the batch, not to 710.
- Review: one independent pass found nothing material; three nits fixed (todo 680's item 3 marked done here, a comment re-wrapped, the no-warning test filters on its own events).
- Follow-up (lead e6): de7108dc7 makes `lint_env_check` exit 0 on this head. The mypy step's one new entry was `src/config/apr_read.py:78: error: Returning Any from function declared to return "int" [no-any-return]` (`apr_int` returned `decode_value(value, "int")`, typed Any); the text is now decoded first and the existing isinstance check returns it, behaviour unchanged and pinned by new tests. The two scrub_rules float-cast entries todo 700 fixed leave the baseline (369 -> 367). The duplicate test is renamed `test_config_value_reader_allow_list_has_no_stale_entries`. `apr_read.py` is in the writer closure, so `rebuild_code_key` moves again: df3c7e0102ca -> 24513ef6740e (full `24513ef6740e4efd1fc57dfabb91f367d29ff51facc61957313084b2887b2192`); the 692 draft names it.

## Status 2026-12-01 (landed in the re-pin batch)

Landed on main in the re-pin batch (5f41a6d99 rebased into the batch; tip e0055dd4b; `rebuild_code_key` 24513ef6740e). The unit suite and lint_env_check were green on the head. Remaining condition (the third done-when item): an IC measure at or after e0055dd4b logs no `feature_names_missing`. IC measure 903dd334 ran before the landing, so it does not count; the new run's measure is the first.

## Closed 2026-12-04 (indicagent-61)

The third done-when item is met. Run 0380ad27's 1d IC measure, at pin 9e5a1ddc4 (a descendant of e0055dd4b, `rebuild_code_key` 24513ef6740e), completed at 2026-12-04 12:50Z. Neither launch logged `ic_measure.feature_names_missing`: the first ran 05:01Z to 10:10Z and lost its step record (todo 704), the resume ran 10:52Z to 12:50Z, and `logs/ic_measure.log` holds 0 such events. The info event `ic_measure.feature_names_beyond_feature_vector` appears once per launch, as designed. The remaining mentions of `days_to_month_end` under `tests/` pin its absence; none reads or writes it.

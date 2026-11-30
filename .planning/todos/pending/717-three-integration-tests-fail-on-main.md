---
objective: O1
status: pending
priority: P2
filed: 2026-11-30
source: lead indicagent-e6, at the 656 landing (5960920bd)
claimable: true
---

# Three integration tests fail on main, on both harnesses

## What

The first full integration run on the disposable test cluster (656, 2026-11-30 22:18Z, 219 passed) failed three tests. The same three fail on main's previous harness (production cluster, `indicagent_test`, checked the same evening), so they predate 656 and nothing had been running them:

- `tests/integration/test_ic_measure.py::TestIcMeasureIntegration::test_case_6_every_chunk_is_compressed`: 0 chunks for `feature_ic_scores` after the load. The template does hold `feature_ic_scores` as a compressed hypertable, same as production.
- `tests/integration/test_ic_measure.py::TestIcMeasureIntegration::test_case_7_a_different_symbol_set_replaces_the_units`: the second load's outcome is `loaded`, not `replaced`.
- `tests/integration/test_bulk_load.py::TestBulkLoadIntegration::test_case_7_guard_triggers_refuse_edit_and_delete`: no `CheckViolation` raised.

## Scope

1. For each test, decide whether the test or the code is wrong: a stale test after a code change (find the commit), or a live defect in the IC measure's unit replacement, its chunk compression, or the bulk-load guard triggers. A live defect in ic_measure or bulk_load is P1 and stops here for a lead ruling: both write counted inputs.
2. Fix the cause, in a detached worktree off origin/main. Never edit a module a live fingerprinted run imports.

## Done when

- `pytest tests/integration -n 4` on the test cluster has 0 failures.
- Each cause is written here with its commit.

---
objective: O1
status: completed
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

## Cause (indicagent-21, 2026-11-30)

No live defect in `ic_measure` or `bulk_load`; the three failures are test isolation under xdist. Two classes are one ordered sequence on a class-scoped fixture: `TestIcMeasureIntegration` (8 of its 10 cases fail when run alone: cases 2, 3, 6, 7, 8, 9, 10 and 11 read rows cases before them wrote) and `TestBulkLoadIntegration` (cases 2, 3 and 7). xdist's default `load` scheduling hands one class's cases to different workers, each with its own fixture, so whichever cases land without their predecessors fail, and the failing set changes from run to run (one `-n 4` run on main: ic_measure cases 3, 6, 7, 9, 11 and bulk_load case 2). No code commit changed the behaviour; the sequences were order-dependent since they were written, and the old harness's run was also under xdist. Evidence, all on the test cluster: on origin/main 269f58a80 at `-n 0`, the two files pass 22 of 22; on a scratch merge of origin/main and origin/wip/repin-r3 3b3f539ac (the code the next run uses), 22 of 22, exit 0. Every other test in the two files passes alone, and no other integration file has a class-scoped fixture.

## Fix (lead e6 ruling: automatic, not a flag to remember)

`tests/integration/conftest.py`: on the xdist controller, `pytest_configure` turns every mode that splits a class (`load`, `loadgroup` without marks, `worksteal`) into `loadscope` (one class per worker) and keeps a class-safe one (`loadscope`, `loadfile`, `each`); `pytest_configure_node` sends the final mode to each worker through `workerinput` (xdist resets a worker.s own `--dist`). A worker whose controller did not load this conftest (a `pytest tests -n` run sends no mode) or sent a class-splitting mode fails every test with one message naming the fix. Nothing is written to the environment; the unit suite never loads this conftest. Both stateful classes say in their docstring that their cases are one ordered sequence. Unit tests: `tests/unit/test_integration_xdist_scope.py`. Mutation-checked: without the switch, the two files at `-n 4` fail 6 tests (before the refusal existed) and, with it, every test errors with the refusal message. Gate: `pytest tests/integration -n 4` on the test cluster twice, 222 passed, 2 skipped, 0 failed, exit 0 both times.

## Landed

2026-11-30, a2f47151f (on origin/main with 714 and 705; head 820f49937). Done-when, on main at 820f49937: `pytest tests/integration -n 4` on the test cluster, 250 passed, 2 skipped, 0 failed, exit 0 (23:04Z). The cause and its commit are written above: no code commit changed the behaviour, the two stateful classes were order-dependent from the start, and a2f47151f fixes the scheduling. Independent review: a pr-review-toolkit code-reviewer subagent of indicagent-21 (three findings, all fixed before the push). Closed by indicagent-21 for lead indicagent-e6.

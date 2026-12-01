---
objective: O1
status: completed
priority: P2
filed: 2026-11-30
source: indicagent-7a, 2026-11-30 23:13Z: the supersede launcher passed host_gate beside the 702 D7 equivalence replay; lead indicagent-e6 ruling 2026-11-30
---

# host_gate's heavy-job list misses the D7 equivalence replay

## What

`HEAVY_JOB_RE` in `scripts/ops/guarded_run_common.sh` names the interpreters that count as the one heavy job. `scripts.ops.bars.ops_d7_refactor_equivalence` (todo 702's replay, heavy slot by the landing runbook) is not on it. On 2026-11-30 at 23:13Z a guarded `ops_corpus_supersede_run_rows.py --apply` launch passed `host_gate` while the replay (pid 720622, running about 13 minutes) held the heavy slot; it was stopped by hand 20 s later with the database unchanged. Same shape as the 2026-11-29 contention that todo 706 addressed from the database side: the process-name list is the first line of the one-heavy-job rule, and it is hand-maintained.

`scripts/ops/ops_corpus_supersede_run_rows.py` matches `ops_corpus` only by accident of its name.

## Scope

1. Add the D7 equivalence replay to `HEAVY_JOB_RE`. Check the other `scripts/ops/` and `scripts/research/` jobs that run for more than a few minutes against the list and add the ones that read or write the bar, feature or ledger tables at scale (the `bar_reconciliation_audit` service, the sweep recorder and the supersede tool among them), each with the reason.
2. A unit test that fails when a script under `scripts/ops/` declares itself heavy (a docstring or a `guarded_run` call) and its module name does not match the regex, so the list cannot drift again.
3. Runbook: the list in `docs/operations/guarded-run-runbook.md` names the jobs.

## Done when

- A planted interpreter running the replay makes `host_gate` refuse "another heavy job is live" (test).
- The drift test passes on main and fails on a planted undeclared heavy script.
- `guarded_run_common.sh` is a launcher outside `rebuild_code_key()`; verify the key is unchanged.

## Closure 2026-12-01 (indicagent-7a)

The list is one registry, `scripts/ops/heavy_jobs.txt`: `HEAVY_JOB_RE` is built from it at source time and `tests/unit/test_heavy_job_registry.py` reads the same file. Added: `ops_d7_refactor_equivalence`, `services.bar_reconciliation_audit`, `ops_canonical_rebuild`, `ops_raw_bulk_equivalence`; the supersede tool was already covered through `ops_corpus` and is now named in the reason. The test scans every `scripts/ops/*.sh` for jobs started under `run_guarded` or in the `JOB` array and fails when one is off the registry, fails on an entry that matches no script, and pins the three jobs of the 11-30 gap. Each rule is mutation-checked. Reviewed and left out: `ops_massive_load` and `ops_bar_load` (the Massive final pass runs them inside a hold, beside the sweep). An unreadable registry fails closed (every Python process counts heavy). The launchers' own narrower regexes stay. `guarded_run_common.sh` is outside `rebuild_code_key()`; keys unchanged.

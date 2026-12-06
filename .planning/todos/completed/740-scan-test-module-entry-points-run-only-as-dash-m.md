---
objective: O1
status: closed
priority: P3
filed: 2026-12-05
source: harness retro 2026-12-05 (indicagent-48), accepted by lead indicagent-e2; the 5m tier load chain ran ops_massive_load.py by path on 2026-12-04 and stopped at once with nothing loaded
---

# Scan test: an entry point that imports `services` or `src` runs only as `-m`

Status: closed 2026-12-05. `tests/unit/test_entry_points_run_as_module.py` reads every tracked shell script and fails a path-form `python x.py` whose target imports `services`, `src`, `scripts` or `tools` at module level without editing `sys.path`; it found no hit in the tracked launchers (14 invocations checked) and flags the 2026-12-04 form (`scripts/ops/bars/ops_massive_load.py` by path), checked by hand. Not covered: chain scripts under `logs/` (ignored, untracked), which is where the incident happened; arm them with the `-m` form (the lead's chain template). Scope 3 (an entry-point guard) was not needed.

## What

On 2026-12-04 a chain launched `scripts/ops/bars/ops_massive_load.py` by file path; `services` did not import and the load stopped at once (found by reading the log, re-armed 15:45:58Z in the module form). A script run by path puts its own directory on `sys.path`, not the repo root, so any entry point that imports `services` or `src` works only as `python -m`.

## Scope

1. A repo scan test over `scripts/ops/**/*.sh` and the tracked chain and launcher templates: for each `python` invocation of a script path, resolve the target and fail when it imports `services` or `src` at module level and is invoked as `path/to/file.py` instead of `-m dotted.module`. The failure names file:line and the `-m` form.
2. Fix every hit the scan finds in tracked launchers in the same commit (the module form), or add a recorded allow-list entry with the reason (a script that inserts the repo root into `sys.path` itself).
3. Optional, only if scope 1 finds hits that cannot move to `-m`: a one-line `sys.path` guard in the entry point that refuses with a message naming the `-m` form.

## Gates and sequencing

Test and launcher edits only; `scripts/ops/guarded_run_common.sh` and anything a live run sources stay untouched until the run is quiet (a launcher edit waits for the loads). Check the scan on the final head with the full suite (a new repo-wide scan test trips on existing files). Signal: chain exits within 120 s with a non-zero code and no rows written (`logs/harness/run_exits.jsonl`); target 0. Check date 2026-12-19.

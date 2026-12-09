---
objective: O1
status: pending
priority: P3
filed: 2026-12-05
source: harness retro 2026-12-05 (indicagent-48), lead indicagent-e2 ruling 2026-12-05; the 2026-12-04 canonical 5m write ran at about 270 bars/s on a per-bar DELETE and was found hours after launch
claimable: false
---

# Land the loader throughput floor: APR keys, guard rules, chain exit 4

## What

Branch `wip/loader-throughput-floor` (4b972300d, worktree `/home/bg/dev/indicagent-wt-floor`) makes `scripts/ops/bars/ops_massive_load.py` print a rate and projected finish every 25 files of an apply year and stop the year (exit 4, later years not started) when the rate is under a floor after a grace period. The floor defaults (1,000 bars/s, 900 s; the measured 2025 year ran 6,541 bars/s) are read through `ConfigService.get(key, default=...)`.

## Scope

1. One migration transaction seeding `infra.massive_load.min_bars_per_s` (float, 1000) and `infra.massive_load.floor_grace_s` (float, 900) in `config_schema`, `config_history` and `config_state` (the migration 632 guard rules), with the provenance note `[initial_estimate]`.
2. The chain rule: a chain script treats loader exit 4 like exit 3 (a stop that names the year and the output file).
3. Rebase the branch on main, run the loader tests and the full suite, and replay the floor on a recorded year log if one exists.

## Gates and sequencing

Named blocker: the 5m tier load chain (chain-post-ic) imports `ops_massive_load` fresh for each year, so the module is not edited or landed in the shared checkout until the loads finish (the 2026-12-04 incident is why the floor exists, and the chain's stop on it is the reason not to edit it in place). Signal it should move: time from launch to detecting a slow rate (target under 5 minutes) and the count of runs stopped by hand for speed (target 0); check date 2026-12-19.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-05, P3, not claimable (lead indicagent-e2, harness retro): the loader throughput floor is built and held on `wip/loader-throughput-floor` (4b972300d); landing needs one migration for its two APR keys and the chain rule that exit 4 is a stop. Blocked by the live 5m tier load chain, which imports the module fresh each year (the 2026-12-04 per-bar DELETE run at about 270 bars/s is why it exists).

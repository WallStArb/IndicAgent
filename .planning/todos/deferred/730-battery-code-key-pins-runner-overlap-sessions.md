---
objective: O1
gate: "todo 614 carries the `--symbols` line; then close this"
priority: P2
filed: 2026-12-03
source: daily residual prereg audit (section 11.4, review round 1, LOW item), lead indicagent-e2 ruling 2026-12-03
claimable: false
---

# The battery code key does not see the runner's overlap_sessions call site

**2026-12-23:** only the `--symbols` `extend` path in `ic_measure.py` remains; todo 614 carries it.

## What

`src/intelligence/research/runner.py:1701` passes `overlap_sessions=spec.horizon - 1 if bps == 1 else None` to the E17 timing test: the flat-top HAC kernel of todo 547's decision, the statistic every daily family at h > 1 is judged by. The batteries pass the same value themselves (`null_battery_daily_residual.py:171`, `null_battery_seasonality.py:79`, `null_battery_persistent.py:687`). `battery_pass.battery_code_key` hashes the battery module, the family module and the named runner functions (`RUNNER_STATISTIC_FUNCTIONS` and the like). It does not hash the block that builds this argument, and no runner-level test pins it. An edit there (a dropped `- 1`, or the condition turned to `bps > 1`) would change the counted statistic while every battery pass stays bound. That is a silent wrong answer.

## Scope

1. A runner test that pins the call: at bps 1 the timing test receives `overlap_sessions = horizon - 1`, and at bps > 1 it receives `None`. Mutation-check it both ways.
2. Hash the call site into the battery code key, for example by naming the enclosing runner function in the hashed set. This moves `battery_code_key`, so every recorded pass is rebound in the same commit (`bind_battery_pass.py`), with `repro_frozen` bit-identical, an independent review and a ledger note.

## Gates and sequencing

Item 1 is a test only and can land at any time. Item 2 edits `src/intelligence/research` and rebinds every pass, so it lands with todo 669's statistic fix (one rebind), never while a counted run that imports the runner is live.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-03, P2 (lead indicagent-e2 ruling, from the daily residual prereg review): the battery code key does not hash `runner.py`'s `overlap_sessions = horizon - 1` call site, and no runner test pins it, so an edit there changes the daily E17 statistic with every pass still bound. A runner test now; the key change rides todo 669's rebind.

## Merged from todo 725 (triage 2026-12-13)

- [ ] (725) A repeated `--symbols` flag in `services/ic_sweep_recorder.py` silently keeps only the last occurrence: land `action="extend"` with its test (built, `wip/730fix-1211`, bfa85fe6d) after the sweep record ends.
- [ ] (725) Same flag in `services/ic_measure.py` (dropped from the branch to keep job keys, e36e428ee) and any other `nargs="+"` without `action` in `services/` and `scripts/ops/`.

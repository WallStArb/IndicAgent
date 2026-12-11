---
objective: O1
status: pending
priority: P1
filed: 2026-11-30
source: lead indicagent-e6 ruling 2026-11-30 (config_history versions 3 and 4 of infra.run_guarded.mem_floor_gib.ic_sweep)
claimable: false
owner: indicagent-21
---

# The IC sweep recorder gets its own memory floor

## What

`scripts/ops/ic_sweep_launch.sh` read one MemAvailable floor, `infra.run_guarded.mem_floor_gib.ic_sweep` (24, migration 626 seeded 40), for every mode. The recorder's dry-run and record modes build the same 1d panels as the IC measure, whose run 903dd334 peaked at 32.4 GiB RSS by the 2 s sampler and 34,270 MiB (33.5 GiB) by the launcher's process-group `peak_rss_mb` (2026-11-30); 24 has no measured basis for them (both attempts of dry run A died in the panel build, at 604 and 1,815 MB). The StepM check and battery modes need about 2 GB, so a 34 floor would refuse them during the nightly derivations. The lead set the key to 34 and reverted it (versions 3 and 4) for that reason.

## Fix

- Migration 639 seeds `infra.run_guarded.mem_floor_gib.ic_sweep_recorder` = 34 (the IC measure floor by the todo 471 ruling: the sampler's 32.4 GiB plus about 5 percent, about 1.6 percent over the launcher's 33.5 GiB peak) in one transaction (schema, state, history), checked on a scratch copy of the test-cluster template: applies under the 632 guard, a second apply writes nothing.
- The launcher maps each mode to its key (`floor_key_for_mode`): dry-run and record read `ic_sweep_recorder`, stepm-check and battery keep `ic_sweep`. Tests: each mode names its key, and each recorder mode is refused by its own key and not by the other one, and vice versa (mutation-checked: mapping the recorder modes back to `ic_sweep` fails them).
- `ic_sweep` stays 24 for the StepM modes. Not wrong: it is a start-only gate (the watchdog never reads it), the jobs need about 2 GB (derived for the 670 check: 4 workers under 0.5 GB each, `logs/lead/prep-670-2026-11-30.md`), and idle MemAvailable is about 37 to 40 GiB, so it neither endangers the host nor refuses a normal start. Set it from the 670 check's measured `peak_rss_mb` (the launcher logs it) with a `config_history` reason, never below the peak; there is no measured basis to move it before that.
- Docs: the guarded-run runbook and the draft ledger name each mode's key; `apr_floor_kb`'s bounds comment cites 639.
- Launcher, SQL, docs and tests only: `rebuild_code_key` (24513ef6740e) and the `ic_measure` job keys hash Python import closures, which this change does not touch.

## Done when

- Migration 639 applied live (`psql -f`, committed in the same breath), and the key reads back 34.
- The 670 check's `peak_rss_mb` is recorded here, and `ic_sweep` is set from it (or kept, with the number).
- The recorder's own peak from the next full dry run is recorded here, and `ic_sweep_recorder` is set from it, never below.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-30, P1 (lead e6; owner indicagent-21; not claimable). The IC sweep launcher read one memory floor for every mode: the recorder builds the IC measure's 1d panels (32.4 GiB peak) while the StepM modes need about 2 GB. Migration 639 adds `infra.run_guarded.mem_floor_gib.ic_sweep_recorder` = 34 for dry-run and record; the StepM modes keep `ic_sweep`. On main before dry run A.

## State verified 2026-12-11 (fa616a)

Migration 639 is applied: `infra.run_guarded.mem_floor_gib.ic_sweep_recorder` = 34 and `ic_sweep` = 24 live, and `ic_sweep_launch.sh` maps recorder modes to the recorder key (lines 31 and 82). Open, so the todo stays: the 670 check's `peak_rss_mb` and the recorder's own full-run peak are not recorded here; the 1d record (run 0380ad27) is the source for the recorder number.

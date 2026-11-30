---
status: completed
objective: O3
priority: P2
filed: 2026-11-30
source: lead indicagent-ea, from indicagent-e0's harness candidate after the 2026-11-30 00:12Z contention miss
owner: lead
claimable: true
---

# The heavy-slot guard counts long-running database backends, not only process names

## What

`heavy_job_live` in `scripts/ops/guarded_run_common.sh` (line 22, `HEAVY_JOB_RE`) matches command lines only. On 2026-11-29 a niced, read-only 702 equivalence replay (`ops_d7_refactor_equivalence`) passed it, and the lead ruled that it could share the slot on a memory check alone. Its `canonical_bar_lineage` reads then competed inside Postgres with IC sweep dry run A, which was already an hour overdue on the path to the 2026-11-30 21:00Z IC measure deadline. e0 caught it at 00:12Z, and the lead stopped the replay and cancelled its backends.

## Scope

1. A read-only probe, for example `scripts/ops/db_contention.py`, lists active `pg_stat_activity` client backends older than an APR threshold (`infra.run_guarded.db_contention.min_query_age_s`), excluding the job's own backends. It prints them and exits nonzero above an APR count (`infra.run_guarded.db_contention.max_foreign_backends`). Both keys are seeded by migration under the APR spec.
2. The launch preflights (`ic_measure_launch.sh`, `ic_sweep_launch.sh`, `corpus_stage_launch.sh`, `run_guarded`) call it: refuse a start above the threshold. While a guarded job runs, the watchdog logs a warning line when the probe trips.
3. The lead loop's orient step runs the probe (one line in CLAUDE.md's lead loop, or a `tools/` default the loop already calls).

## Done when

- The probe has unit tests (fake `pg_stat_activity` rows): own backends excluded, the threshold edges, and a refusal message that names the pid, the client and the query head.
- A launch refuses with a foreign backend over the age threshold, shown by a test over the launcher shell functions.
- Lands outside every live fingerprinted run's closure (the launchers are not in `rebuild_code_key`; check before editing), and not while an IC measure or corpus stage is running.

## Prediction (checked at the 2026-12-27 retro)

No heavy-job overrun attributed to database contention from another session's job after it lands.

Calibration (same retro): `infra.run_guarded.db_contention.busy_share` (0.8) is an initial estimate. The watcher's status lines log every candidate backend's active share on each probe; the retro reads them, with the shares of known foreign loads (the 702 replay's rerun is the first), and sets the value on that evidence.

## Landed

2026-11-30 about 07:26Z (pushed 0b348c3d0..eeca6d07c: db33cf936, 12ef82e83, eeca6d07c), after the 903dd334 IC measure launched; migration 638 applied and its 4 keys read back; unit suite 9630 passed at -n 4. Every done-when item holds. The prediction and the `busy_share` calibration stay open for the 2026-12-27 retro, which reads this file. Closed by lead indicagent-e6.

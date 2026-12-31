# Corpus run lifecycle

**Status:** current
**Tags:** corpus run, gates, hold, resume, pin

How a corpus run goes from plan to the IC measure: the steps, each gate and what it refuses, the timer hold and
who releases it, how a run resumes, and why a run can stop being resumable. The code is the authority:
`services/corpus_rerun.py` (runner and pin checks), `services/corpus_rerun_data_gate.py`,
`services/rebuild_preconditions.py`, `services/corpus_rerun_quiesce.py` and the launchers in `scripts/ops/`.
This page cites function and key names, never values; read a value from APR or from `.planning/STATE.md`.
The command-level detail that remains in the older runbooks is linked at the end.

## What a run is

One run is one row in `corpus_run` (identity, scope, spans, caveats, measured figures) and one row per step in
`corpus_run_step`. `services/corpus_rerun.py` is the only writer of both. The steps call the modules that own
the data: `run_rebuild_stage` writes `feature_vectors` through the bulk loader (`services/batch_support/bulk_load.py`,
which writes `provenance_batch`), `services/ic_measure.py` writes `feature_ic_scores`. `research_run` is not part of
the run; the S6 ledger writes it later, from the recorder `services/ic_sweep_recorder.py`.

The chain is built by `build_steps(spans, scope)`:

```mermaid
flowchart LR
    DG[data_gate] --> PG[pin_gate] --> PI[pilot] --> S1[stage_1d]
    S1 -->|scope all| SP[span steps<br/>per span: 1h, 15m, 5m]
    SP --> FC[feature_complete]
    S1 -->|scope 1d| FC
    FC --> IC[ic_measure] --> D19[d19_bound] --> CA[canary]
```

A run records its scope (`--data-gate-scope`, `1d` or `all`) at `--new-run`; a run without a valid scope refuses
at construction. At scope `1d` there are no spans and no span steps, and every step is restricted to the 1d
timeframe. Intraday is a later run at scope `all` that adopts the completed 1d units by identity. Each step refuses,
before writing anything, unless its upstream step of the same run is completed (`CorpusRerun.execute`); no flag
skips a step. A completed step re-invoked is a no-op that returns its stored summary.

## Gates in order

1. Plan. `--new-run --plan-only --data-gate-scope <scope>` prints the span plan, the disk budget by term and the
   data gate verdict, and writes nothing. `--new-run --check --data-gate-scope <scope>` additionally runs the
   `d2_landed` precondition and lists stored units that would block the stage (`new_run_check`).
2. Data gate (`data_gate` step, `run_data_gate`). Judges only the name-years the compute reads: 1d for each year
   with a `universe_membership` row, 5m for each `tier_5m` year. Scope `1d` gates on the 1d term and reports the
   5m term; only a verdict judged over scope `all` unlocks the pilot's intraday unit and the span steps
   (`_require_intraday_verdict`). Thresholds are APR keys `infra.corpus_rerun.data_gate.*`; named exceptions are
   the APR lists `infra.corpus_rerun.data_gate.held_name_years` and `infra.corpus_rerun.data_gate.held_names`,
   each entry with its evidence. The 1d residual tolerance is the pre-registered constant
   `RESIDUAL_1D_MISSING_FRACTION` in `services/corpus_rerun_data_gate.py` (ledger entry 2026-11-21b), not an APR key.
   A pass writes `corpus_run.data_gate` and the survivorship caveat in one transaction; a refusal writes counts to
   the failed step's summary only.
3. Pin gate (`pin_gate` step; the same `pin_checks` repeat before every compute step). Every change to a stored value lands before a pin moves. Checks are recorded whether
   they pass or not: `worktree` (the process runs in the run's worktree), `head` (equals `corpus_run.code_commit`),
   `code_key`, `apr_hash`, `imports` (modules come from the worktree), `fetcher_lock`, one `timer:<unit>` check per
   blocking timer (not enabled, its service not running; the service is read from systemd by `service_of`, not
   guessed from the timer name), then the disk checks and the rebuild preconditions (`rebuild_precondition_results`),
   or `no_live_run` for steps after the stage.
4. `d2_landed` (inside the preconditions, `check_d2_landed`). Every member's latest 1d verdict must be present, fresh
   and passing. Freshness is the APR key `threshold.bar_integrity.report_max_age_hours`. A failing verdict can be
   held by the APR list `infra.corpus_rerun.d2_landed.held_verdicts` (entries of symbol, check and evidence, applied
   by `excuse_held_verdicts`): a held verdict is reported with its evidence and does not gate. Only a verdict that
   is judged and failing can be held; a missing or stale one still fails. Unseeded, the list is empty, the strict
   side. After the pin gate has completed, verdicts are judged as of the pin gate's start (`as_of`), so a long
   stage does not age them out. The runner judges this way, but `corpus_stage_launch.sh` still applies
   `stage_verdict_deadline_gate` by wall clock (the oldest member verdict against the freshness window) until
   `stage_1d` completes; a miss means a new run (`docs/operations/guarded-run-runbook.md`, first IC measure section).
5. Hold since the pin gate. Once the run's `pin_gate` step is completed, `_disk_and_preconditions` adds the check
   `hold_since_pin_gate` before `pilot`, `stage_1d` and every span step. It calls `hold_breaks`, the Python twin
   of `hold_continuity_gate` in `scripts/ops/guarded_run_common.sh`: no `bar_derivation_batch` row, no canonical
   `ohlcv_load` row (a raw-only load does not count) and no system journal entry for a blocking timer or its
   service since the pin gate started, with a journal that reaches back before it (an empty journal proves
   nothing). A break refuses with "start a new run".
6. Span plan and disk. The plan picks the smallest span count whose largest peak fits the limit and refuses with the
   candidate table when none fits. Spans are immutable once the run exists. The pilot re-projects the spans with
   the measured bytes per row and compression ratio and fails if a span overflows; the recovery is a new run.
   Keys: `infra.corpus_rerun.max_disk_fraction`, `infra.corpus_rerun.disk_reserve_bytes`,
   `infra.corpus_rerun.bytes_per_row_uncompressed`, `infra.corpus_rerun.compression_ratio`,
   `infra.corpus_rerun.stored_bytes_per_spool_byte`.
7. Pilot. The pilot sample's chunks of `stage_1d` (and, at scope `all`, one 1h unit), kept as ordinary units. Sample
   rule: `services/corpus_pilot_sample.py`. Gates G1 to G3 and G6 are the column screen
   (`scripts/ops/ops_feature_column_screen.py`), G4 to G5 the pilot compute gate
   (`scripts/ops/ops_pilot_compute_gate.py`). It measures bytes per row, stored per spool byte, compression
   ratio, timing and DB load into `corpus_run.measured`.
8. `stage_1d`, then span steps. `run_rebuild_stage` over the full universe under the run id with the unit disk guard
   (`UnitDiskGuard`). A failed, refused or abandoned unit fails the step.
9. `feature_complete`. The full scope re-planned: every unit completed and the run's (or adopted), nothing started or
   failed, no digest-blind symbol, and the G6 null-share screen at `infra.corpus_rerun.max_null_fraction`.
10. `ic_measure`, `d19_bound` (no `feature_ic_scores` row at or after `alpha.validation.oos_start`) and `canary`
    (`scripts/ops/alpha/ops_canary_integrity_assert.py`). The ic_measure step adopts exactly the units its report
    lists as skipped; every expected (tf, horizon) needs pooled rows.
11. Close. `--close <run_id> --status completed|failed --reason ...` records a started run as closed through the
    runner (`close_caveat`); `completed` needs `ic_measure` completed. A closed run takes no step.

Adoption: a unit already completed under another run with the same batch key is skipped and recorded in the step
summary as adopted (`{unit_key, batch_key, adopted_from_run_id}`); one-run checks count a unit when its completed
row carries this run id or was adopted from exactly the run that row records (`belongs_to_run`).

## Hold and quiesce

The blocking timers are the APR list `infra.corpus_rerun.blocking_timers`: the units that can move bars (capture,
derivation, audits that write verdicts, the dividend writer). Moving a bar between the pin gate and the IC measure
would split the IC inputs from the features, so a run holds them.

- `python -m services.corpus_rerun --quiesce` records each unit's enabled and active state in
  `logs/corpus_rerun_quiesce.json`, then disables and stops it and waits for its service to settle
  (`services/corpus_rerun_quiesce.py`). It refuses while a corpus run, an IC measure or a rebuild process is running.
  A repeat keeps the first record. `--release` restores exactly the recorded set and removes the file; it also refuses while a corpus run, an IC measure or a rebuild process is running. The timers
  are persistent, so a release fires every missed run at once.
- Quiesce is taken by the launcher: `scripts/ops/corpus_pilot.sh` before the pilot. The pin gate itself only checks
  and refuses; it never changes a unit.
- The hold opens when the `pin_gate` step completes. From then on `corpus_pilot.sh` keeps the timers held on every
  exit, success or failure (`held_by_run`). Before that point, a failure releases only a hold this launch took
  (`release_own`); a quiesce record that existed before the launch belongs to an earlier window and is never
  released by it.
- `scripts/ops/corpus_stage_launch.sh` never quiesces and never releases; on a clean exit it logs that the timers stay
  held for the IC measure.
- `scripts/ops/ic_measure_launch.sh` re-quiesces (the first record is kept) and releases on its own clean exit. On
  any failure it never releases. Since the release ends the window for the sweep record, it refuses until the run's
  record is logged done (`NO_RECORD=1` for a run that takes none, todo 774).
- An abandoned run is released by hand with `--release`, after recording it with `--close`.
- Hold continuity before the stage and the IC measure is judged by `hold_continuity_gate` (launchers) and
  `hold_breaks` (runner), on the run's own record, never on capture freshness: the verdicts were judged at the data
  and pin gates, and an unbroken hold since then proves the bars have not moved. A lapse cannot be repaired by
  re-quiescing; start a new run. No raw load of any kind may run between the pin gate and the IC measure, because
  the verdict scan counts every newer changing load of a series.

## Resume

Re-run the same command: `--run-id <id> --through <step>` from the run's worktree, or the launcher with `--resume`
(`corpus_pilot.sh --resume <run_id>`; `corpus_stage_launch.sh` and `ic_measure_launch.sh` take the same run id).
Completed steps are no-ops; the step that was running resumes with its completed units skipped and a killed unit's
started row retaken. Follow the worker-kill procedure in `docs/reference/gotchas.md` first so no orphaned worker
holds a connection. One runner at a time: a second runner on any run id exits at once (`RunStore.try_lock`, a global
advisory lock), and `--run-id` refuses a run that is not `started`.

A run resumes only while three things stay the same as at `--new-run`:

- the worktree at its pinned commit (`head`; the worktree is a detached checkout, so code changes on main never
  reach it);
- `code_key`;
- `apr_hash`.

`corpus_pilot.sh --check [--resume <run_id>]` and `services.corpus_rerun --run-id <id> --check` print every refusal at
once, read only, including the pinned APR keys that moved since the run was created (`corpus_rerun_check.apr_diff`,
from the values recorded in `corpus_run.measured`) and stored units that would block the stage. `tools/pin_drift.py
<run_id>` names files the run executes that changed on origin/main since the pin; exit 1 means re-pin a new run
rather than retry.

## Why apr_hash and code key differ

Both are computed by `current_identity`, in the process that asks, and both are stored at `--new-run` and compared
at every pin gate. They answer different questions.

- `code_key` is `rebuild_code_key()`: a hash over the kernels that contribute the `feature_vectors` output columns
  and the rebuild writer's import closure (`unit_code_key`). The run executes from a detached worktree at the pinned
  commit, so this value moves only when the commit changes; it is the code closure, and the `head` check already
  forbids a different commit. Documentation and files outside the closure do not move it.
- `apr_hash` is `apr_hash(values, factory_config)`: a hash over the current value of every key in
  `pinned_apr_keys` plus the rebuild's feature factory config. The values are read from the shared database at
  each check, not from the worktree, so any write to a pinned key moves it while the worktree stands still.
  The pinned keys come from each gate's own list: the corpus run keys, the column screen's, the pilot compute
  gate's, the rebuild preconditions' (the verdict freshness window and `held_verdicts`), the rebuild planning keys,
  the IC measure's per timeframe with `alpha.validation.oos_start` and `alpha.ic_measure.horizons`, and the
  canary's. Throughput keys such as `infra.feature_factory.workers` are not pinned.

Consequences:

- A migration or `ConfigService.set` that changes a pinned APR key moves `apr_hash`; the next pin gate refuses
  and the run is not resumable. Land every pinned-key change before `--new-run`; after it, the change means a new
  run. This includes edits to `held_verdicts`, `held_name_years` and `blocking_timers`.
- A new run is cheap when only the hash moved: a unit's batch key is built from the code key, the feature factory
  config snapshot, the input digest and the symbol chunk, not from the whole pinned list (among other unit inputs such as the macro basket), so completed units whose
  inputs are unchanged are adopted by the new run. A change to a kernel, or to a key inside the feature factory
  config, changes unit identity and recomputes.
- Stored units of an earlier run whose batch key no longer matches block the new run's units; supersede them first
  with `scripts/ops/ops_corpus_supersede_run_rows.py` (dry run by default) after `--check` names them.

## Who writes what

| Object | Writer | Notes |
|---|---|---|
| `corpus_run`, `corpus_run_step` | `services/corpus_rerun.py` | the runner only; `--close` goes through it |
| `feature_vectors`, `provenance_batch` | `run_rebuild_stage` through `services/batch_support/bulk_load.py` | `ops_corpus_supersede_run_rows.py` only flips a batch to superseded |
| `feature_ic_scores` | `services/ic_measure.py` | through the bulk loader |
| `research_run` | S6 ledger, `src/intelligence/research/ledger.py` | after the run, from `services/ic_sweep_recorder.py` |
| `logs/corpus_rerun_quiesce.json` | `services/corpus_rerun_quiesce.py` | the hold record |
| `logs/family10_run_status.txt` | the launchers (`log` in `guarded_run_common.sh`) | status lines; the file name is historical |
| `logs/harness/run_exits.jsonl` | `run_guarded` | one line per guarded job |
| `logs/corpus_rerun.log` | the runner | derived from git's common directory, never the worktree's own logs |

Table to writer for the whole system is `docs/foundation/layer-map.md`.

## Launchers and guards

All run under `scripts/ops/guarded_run_common.sh`: the host gate (`host_gate`: a recorded clean memtester pass, no heavy job from
`scripts/ops/heavy_jobs.txt`, no database contention, no kernel taint or fault, DIMM sensors readable and cool, memory
above the APR floor `infra.run_guarded.mem_floor_gib.<workload>`, no start inside the nightly window, no blocking
service running),
the DIMM watchdog (stop, resume and abort thresholds in the script) and `run_guarded`, which also writes the
run-exit line and the memory peak of the user scope. One heavy job at a time.

| Step | Launcher |
|---|---|
| New run through the pilot, or resume it | `scripts/ops/corpus_pilot.sh` |
| `stage_1d` and `feature_complete` | `scripts/ops/corpus_stage_launch.sh <run_id> <key_prefix>` |
| IC sweep records and the StepM check and battery | `scripts/ops/ic_sweep_launch.sh` |
| record, then `ic_measure` | `scripts/ops/record_then_measure_launch.sh <run_id> <key_prefix> <sweep_worktree> --ledger-entry <id> <record args>` |
| `ic_measure` alone | `scripts/ops/ic_measure_launch.sh <run_id> <key_prefix>` |
| `d19_bound` and `canary` | none; they are runner steps (`services.corpus_rerun`), not run by the counted chain or by any launcher |

`corpus_pilot.sh` and the two APR gates it reads (`apr_value_gate`) refuse a worker count or IC block width other
than the ruled ones, because the run pins the IC block width and a wrong value found later costs a repeat of
`stage_1d`. Until `stage_1d` completes, `corpus_stage_launch.sh` also refuses by wall clock
(`stage_verdict_deadline_gate`) once the oldest member verdict passes its window, and a miss means a new run.
Member 1d verdicts must be fresh before the pin gate (`verdict_preflight`, refreshed by
`scripts/ops/bars/ops_member_verdicts_1d.py --apply`, which has no timer); after the pin gate `run_preflight`
judges hold continuity instead.

## Recovery

- A pin refusal: fix the named cause (timer, lock, process, wrong directory) and retry. A `head`, `code_key` or
  `apr_hash` mismatch means the run cannot continue on this code; start a new run.
- A unit completed under another run and not adopted, or a stale started row: the step fails and lists batch keys.
  Supersede through the sanctioned `completed -> superseded` transition and delete by the unit's `replace_where`
  with `scripts/ops/ops_corpus_supersede_run_rows.py <run_id>`, then retry under the same run id.
- A disk refusal (`disk_refused`, reason `disk_guard`): the unit stays pending; check free space and compression,
  then re-run the step. A plan that cannot fit needs a new run with more spans.
- A pilot or stage failure that needs a rebuild-module edit: fix, new pin, new run id.

## Where the detail is kept

The older runbooks keep command-level material and dated disclosures; this page owns the lifecycle.
`docs/operations/corpus-rerun-runbook.md` holds the APR key table, the per-step failure meanings, the 1d-first run
and survivorship caveat text. `docs/operations/guarded-run-runbook.md` holds launcher preflights, the watchdog,
run-exit line, memory peak and the IC sweep launcher. Rules for counting looks
and selecting books are not part of the run: design section 7, `docs/plans/methodology-change-ledger.md` and
`docs/operations/operations-promotion-protocol.md`.

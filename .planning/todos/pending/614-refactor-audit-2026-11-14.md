---
status: pending
objective: O3
priority: P2
filed: 2026-11-14
source: lead audit 2026-11-14 (read-only worker, claims 1 and 2 re-verified at source by the lead), executed under the owner's standing licence to rewrite
---

# Refactor audit 2026-11-14: ranked candidates

Tier: P2 (lead ruling 2026-11-29; was P1): the remaining rows are hygiene.

## What

Seventeen candidates, ranked by how much each shortens the path to a counted test or protects one. Guards: the rebuild code key (`unit_code_key`), `repro_frozen`, timers, the step 7 window. Execute in the order below; each landing gets /simplify, /review and the SOP gates.

| # | Candidate | Action | Earliest time |
|---|---|---|---|
| 1 | The rebuild code key never hashes `src/intelligence/feature_factory.py`, though `services/backfill_feature_factory.py` imports four input builders from it (a logic edit there changes features without changing the key) | LANDED 2026-11-14: builders in `features/external_inputs.py`, `FeatureFactoryConfig` in `features/feature_factory_config.py`; the writer line of the key is now the import closure of the writer itself (a new import is hashed by default), with a reviewed `WRITER_UNHASHED_IMPORTS` map of seven imports that cannot change a value registering by name; guarded by `test_every_runtime_import_of_the_writer_is_hashed_or_reviewed`. Open: `ic_measure` keys its own module the same unfollowed `own` way (its `_batch_utils`, `canonical_json`, `corpus_manifest`, `settings`, `otel` imports are unhashed); same fix | done for the rebuild key |
| 2 | `services/corpus_rerun_data_gate.py` `_survivorship_caveat` takes its era from `primary_pair(VENDOR_IBKR, ...)`; after step 7 every count is 0 and the text blames IBKR | derive the pre-era from the policy in force; restate the cause (today's universe) | landed 2026-11-14: caveat code `survivorship_pre_alpaca_era_5m`, pre-era read from the segments the 5m policy yields |
| 3 | 1d scrub failure is never retried: digests are written after a failed `scrub_symbols`, and the `--changed-only` baseline ignores batch status (`bar_derivation.py` 1594-1613, 541-549) | LANDED 2026-11-23: a failed `scrub_symbols` writes no digest; the shared baseline CTE (`--changed-only` probe and revision waiver) counts only loads with no batch or a batch closed `completed` (the status value is `completed`, not `success`), so a partial or failed batch is retried | done |
| 4 | Local `vulture` exited 3 (244 findings on d951f90e8) while CI runs bare `vulture` | LANDED 2026-11-14: `vulture` exits 0. Deleted: `EmptyRange.adjoins`, `resolve_contract` (and its tests), `Seam` and `seams.py` with the empty `test_seams.py`, three unused `alpaca_paper_lifecycle` constants; two tuple slots and one exit-signature argument renamed. Whitelisted by reason in `tools/vulture_whitelist.py`: dispatch by name, record fields, other sessions' modules and research/statistics (reviewed by owners), dead or test-only symbols in timer and corpus-rerun import closures (delete in a quiet window, then drop the entry: `UnmappedObservation`, `basis_closes`, `load_scrub_params`, the dead metric instruments and Settings fields), and tested library code with no caller yet | done |
| 5 | Futures-only chain is dead and `macro_analyzer` persists its own output (DAG invariant 3); `flight_to_quality` turns missing into 0.0 | delete the chain (macro, cross-asset, roll units, `_DAG_ORDER` entries); keep the `roll_events` table | LANDED 2026-11-14: services, units, tests, auditor entries, topics and docs deleted; `roll_events` and `macro_features` kept (no reader, `_KEEP_TABLES`); installed units `indicagent-cross-asset`, `indicagent-macro-compute`, `indicagent-roll-batch` (service and timer) still need removal after step 7 |
| 6 | Dead v2.x classes in `schemas.py` (inside the rebuild key) | LANDED 2026-11-14 with 1: dead classes deleted (`FEATURE_SCHEMA_VERSION` kept, `IntelligenceEvent` reads it); `FeatureVector` and `FeatureVectorRecord` in `features/feature_vector.py`, so `schemas.py` left the rebuild key | done |
| 7 | `services/bar_writer.py` writes 1m to canonical bypassing raw (breaks law 528) | route through the raw ingress or delete with the streaming path | now; landed 2026-11-14: deleted with its unit, tests, auditor entries and the bar.writer.dlq topic (installed copy at /etc/systemd/system left for the lead); pending removal after step 7, then daemon-reload: the installed indicagent-bar-writer.service, its `Wants=` line in the installed bar-auditor unit, the `After=` line in the installed wave2.target and the comment in wave1.target; the APR key alert.lag.bar-writer retires by migration 594 (apply held until the lead says) |
| 8 | Streaming `FeatureFactory` maps non-finite to 0.0 (66 `_guard(` calls; breaks `no_fill`) | LANDED 2026-11-14 with 1: `_guard` deleted, every call is `_missing_if_nan`, `_guard_counted` returns None; kernel parity goldens regenerated (only fallback values became NaN, reason in the manifest). Open in the same dormant path: `_cold_start_vector` literals, `_series_last(arr, fallback)` and inline `else 0.0`/`else 1.0` reads in `compute_batch`; streaming maps inf to None where the rebuild keeps inf | LANDED: the streaming FeatureFactory and its dormant path were deleted (R2 item 5b), so the open remainder is moot |
| 9 | `ops_seam_witness.py` re-derives the 1d session zone inline | use `daily_rule.raw_session_date` | LANDED 7bb84a7ba (verified on origin/main 2026-11-29): `ops_seam_witness` dates a raw 1d series through `raw_session_date`, canonical stays 00:00 UTC, an `--incoming` series the rule does not know is refused before any query |
| 10 | `_batch_utils.py` sync and async twins (write session, job restore, headroom, table probe) | one pure plan, two thin drivers; then split the file | LANDED: the `batch_support` package split (write_session, db, pool, bulk_load, digests, tradeable, config) replaced `_batch_utils.py` |
| 11 | 53 direct DB connects; no single factory; `::date` calls rely on the server timezone | REQUIREMENT CHANGED 2026-11-27 (Musk step 1): the server already reads UTC and 129 call sites open their own connection, so one `ALTER DATABASE ... SET timezone = 'UTC'` (migration 621, idempotent, proven on a scratch database) replaces a factory in 53 modules, several inside the rebuild code key; the connect factory is deleted from the plan | LANDED c4504e30b (migration 621; test fix 56d84f629): the live database stores `TimeZone=UTC` in `pg_db_role_setting` and `SHOW timezone` reads UTC (verified 2026-11-29) |
| 12 | Real APR migrations: `service_auditor` escalation window, count, stall threshold, Prometheus URL; `backfill_feature_factory` fetch calendar slack days; dormant `bar_auditor` constants | APR keys, or delete with the dormant path; the slack key part closed 2026-11-14 by deletion, not APR: `unit_fetch_start` and `bars_to_fetch_window` had no runtime caller (the writer always computes from the series start) | now (service_auditor and bar_auditor parts open) |
| 13 | `_BP = 1e4` duplicates `vendor_basis.BP`; two basis-point formulas (`log(a/b)` vs `abs(a/b-1)`) | one `bp_deviation` in `vendor_basis` | `BP` half LANDED: `bar_reconciliation_audit` reads `vendor_basis.BP`; the two formulas (`log(a/b)` vs `abs(a/b-1)`) stay, they are different statistics (arbitration reads both on purpose) |
| 14 | `combiner.py:451,497` `except LinAlgError: continue` drops a fold silently | validate penalty > 0 in the spec and raise, or count skipped folds | landed 2026-11-14: every recorded ridge penalty is 1.0 (book_v1.yaml, e17 certificate); `RidgeSpec` requires penalty > 0 and the two `LinAlgError` fold skips are removed (a singular solve now raises); `repro_frozen` bit-identical. Open: the `isfinite(b)` skip below the solve is unreachable short of float overflow |
| 15 | Manual timer quiesce in the rerun and step 7 (A10/D5) | `corpus_rerun --quiesce` and `--release` | landed 2026-11-14 (`services/corpus_rerun_quiesce.py`); acts on the APR `blocking_timers` list only, so the step 7 A10 list (daily, grid, audit, dividend, regime, nightly timers and the compression auditor service) needs those units in that key before the step 7 window |
| 16 | Oversized modules (`feature_factory`, `backfill_feature_factory`, `kernels/price`, `_batch_utils`, `bar_derivation`, `bar_reconciliation_audit`, `runner`) | STRUCK as a standing item 2026-11-27 (lead ruling, Musk step 1: no counted-test benefit): split a file only when a change already edits it, with its own bit-identical gate (`repro_frozen` for research and statistics, a clean `unit_code_key` comparison for the rebuild). `feature_factory.py` and `_batch_utils.py` no longer exist; `services/backfill_feature_factory.py` (2000 lines) is inside the pin closures; `kernels/price.py`, `bar_derivation.py`, `bar_reconciliation_audit.py` and `research/runner.py` are outside the static closures but still imported by timers and counted runs | on touch |
| 17 | The archive last-file-day rule exists twice: `ops_massive_policy_plan.archive_end_of` and `massive_reference_capture.last_file_day` | one helper beside `MASSIVE_MANIFEST` in `vendor_ingress.py` (both are step 7 or nightly imports); keep `ArchiveManifestError(ValueError)` with the same message | LANDED: `last_file_day` and `ArchiveManifestError` live in `vendor_ingress.py`; the policy plan, the reference capture and the nightly import them |
| 18 | `ohlcv_raw_writer`, `ohlcv_coverage_writer` and `scripts/infrastructure/backfill/_d1_gaps.py` fail `black --check` on main | reformat; whitespace may or may not move `code_content_key` (confirm first) | LANDED 2026-11-14 (42d2d53a2): blank-line removals, `ast.dump` identical, `code_content_key` unchanged |
| 19 | `ContractUpdateEvent` and `topic_contract_updates` have no producer since row 5; `bar_auditor` and `feature_vector_pipeline` still consume them (dead wiring hides a silent failure) | delete the event, the topic key, both consumer handlers, their tests and the Kafka topic entry | LANDED 2026-11-14: event, topic key, both consumers, `contracts_reload_total`, `getmany`, the dead post-roll suppression in `bar_auditor` and the Kafka topic entry deleted; the appendix of `docs/ideas/signal-macro-context-layer.md` keeps the macro constructions |
| 20 | Four config keys outlive the futures chain: `cross_asset.window_bars` and `macro.window_bars` (kept as `RUNTIME_DEFAULTS` entries so the reader guard passes) and `alert.lag.cross-asset`, `alert.lag.macro-compute` | one retirement migration (history, state, schema), then drop the two `RUNTIME_DEFAULTS` entries and the integration seed rows | after step 7, with the installed-unit removal |
| 21 | Data layers are not instrumented where it matters: (a) `ops_bar_nightly` emitted no `job_completed_total`, so a failed or missed nightly capture raised no alert; (b) `ohlcv_raw_writer` and `ohlcv_coverage_writer` have no per-(vendor, kind) write, restatement or latency counters; (c) `bar_derivation` has one outcome counter and no stage spans; (d) no data freshness gauge or alert; (e) no data-layer Grafana dashboard | (a) and (d) LANDED 2026-11-14: `ops_bar_nightly` emits `job_completed_total` and `job_duration_seconds` (job `alpaca-nightly`; status `success`, `partial` for an exit-1 night the next timer re-asks, `failure` for a crash) and `data_capture_sessions_behind{vendor,timeframe}` (`src/intelligence/bars/capture_freshness.py`; the newest bar over the universe, so a partial capture is not caught); rules `NightlyCaptureMissed` and `DataCaptureBehind`. Root cause found on the way: the collector's prometheus exporter dropped every `job_completed_total` and `job_duration_seconds` (4,260 and 240 drops in 10 days; error `duplicate label names`) because the data point attribute `job` clashed with the exporter's `job` label, so no oneshot completion ever reached Prometheus and `OneshotJobFailed` could never fire; `otel-collector-config.yaml` now renames the attribute to `job_name`, drops the per-process `service.instance.id` for the nightly only (one series, so the freshness gauge reads its last run), and the rules use `job_name` (`OneshotJobFailed` now uses `max_over_time`; `increase` cannot see a series that starts at 1); tested on a throwaway collector. Needs a collector restart and a Prometheus reload to take effect. Alertmanager has one receiver with no integration, so no alert is delivered anywhere. Other oneshots already emit (BaseBatch or direct); `hmm-training.timer` targeted a deleted unit (row 22 removes it). (b), (c) after step 7 (step 7 import closure); (e) panels deferred by the owner | (a), (d): now. (b), (c), (e): after step 7 |
| 22 | Follow-ups to row 21 from indicagent-52: (1) single-file bind mounts kept a stale rules file after a git pull; (2) `indicagent-hmm-training.timer` activated a deleted unit; (3) the 5m gauge read the newest bar over the whole universe; (4) nothing stops a deletion from leaving dangling unit, script, topic or doc references | LANDED 2026-11-14: (1) compose mounts the `production/` directory for Prometheus, the collector and Alertmanager (existing containers keep their old mounts through `docker restart`; recreate them once with `docker compose up -d prometheus otel-collector alertmanager`), gotchas and the alerting runbook say how to reload and verify; (2) timer deleted from the repo, installed copy `/etc/systemd/system/indicagent-hmm-training.timer` (disabled) is left for the sudo removal step; (3) `data_capture_coverage_ratio{vendor,timeframe}` per name against the active universe (live baseline 0.993) and rule `DataCaptureCoverageLow` below 0.95; (4) `tests/unit/test_no_dangling_references.py`: systemd, `_ONESHOT_UNITS` and topic specs strict, live docs against a frozen baseline that may only shrink (`tests/unit/dangling_reference_baseline.json`, the known stale entries to clear over time) | now |

Dead helpers with no callers (delete with their tests): `ic_math.scale_max_abs_return`, `daily_rule.basis_closes`, `daily_rule.current_closes`, `bar_scrub.load_scrub_params`, `ops_selection_gate.utc_date`, and the tests-only set (`ic_math` walk-forward and magnitude helpers, `term_structure_lag.lag_*`, `contribution.shapley_sampled`, `leave_one_out`, `AsyncRequestSink`, `align_causality_probe`). Swallowed errors, broad excepts and APR constants not listed above were checked and are correct or exempt.

## Open rows (2026-11-29)

Rows 1 (the `ic_measure` key follows its imports) and 20 (four retired config keys still in `config_state`, verified 2026-11-29); row 21 (e) stays deferred by the owner (panels). Landed 2026-11-29 (indicagent-2c, review converged on both): row 12 (73ecdc9a8, 9bc0a1f82; migration 637 seeds 8 keys, applied live 2026-11-29 after CI passed on e95db3924) and row 21 (b), (c) (b7a5a5714, ab67f2603). The dormant streaming path `bar_auditor` belongs to is an idea line in IDEAS.md, not a todo (lead ruling). The installed-unit removals in rows 5, 7 and 22 were done by the owner's sudo step of 2026-11-28 (STATE.md), and `alert.lag.bar-writer` is gone from `config_state` (migration 594).

## Done when

Each row is landed, or struck with a reason; the table is updated on each landing.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-14, P2 (lead ruling 2026-11-29; was P1). Refactor audit. Rows 9 and 11 landed (7bb84a7ba, c4504e30b; the live database stores `TimeZone=UTC`). Open: row 1 (`ic_measure` key follows its imports), 12 (`service_auditor` and `bar_auditor` APR), 20 (four retired config keys still in `config_state`) and 21 (b), (c), (e); rows 1 and 20 wait for the IC measure.

## Merged from todo 439 (2026-12-23): Forward-span integrity: make oos_start write-once and purge IC targets that cross it

the session-date bound in `research/snapshot.py` (causal, moves ic_measure keys); confirm the 14d checks were recorded

Full text: `git show 204020db2:.planning/todos/pending/439-forward-span-integrity-write-once-oos-start-and-ic-purge.md`.

## Merged from todo 665 (2026-12-23): ic_measure picks its feature columns from the dormant FeatureVector dataclass

refuse (not warn) on a registry column the table lacks; identical result on 1d

Full text: `git show 204020db2:.planning/todos/pending/665-ic-measure-feature-list-reads-the-dormant-featurevector-dataclass.md`.

## Merged from todo 727 (2026-12-23): Macro basket reader: require history coverage and read membership as of each date, before any member swap

the ban: no basket member swap until it lands; 4 scope items

Full text: `git show 204020db2:.planning/todos/pending/727-macro-basket-reader-history-coverage-and-membership-by-date.md`.

## Merged from todo 757 (2026-12-23): The panel store writes to one fixed temp directory, so two builds in one output directory delete each other's files

land only with a battery-key move

Full text: `git show 204020db2:.planning/todos/pending/757-panel-store-fixed-temp-directory-collides-between-concurrent-builds.md`.

## Merged from todo 815 (2026-12-23): bar_kind explicit precedence field

explicit precedence field, ordering pinned for 22 codes

Full text: `git show 204020db2:.planning/todos/pending/815-bar-kind-explicit-precedence-field.md`.

## Merged from todo 838 (2026-12-23): A held session with no observed target scores 0 instead of missing

branch name; needs new capture, ledger line, Part C batch; do not let it sit as a generic P2 row

Full text: `git show 204020db2:.planning/todos/pending/838-timing-series-scores-a-held-session-with-no-target-as-zero.md`.

- [ ] (from todo 730) refuse or handle `--symbols` `extend` in `ic_measure.py`, as the recorder does.

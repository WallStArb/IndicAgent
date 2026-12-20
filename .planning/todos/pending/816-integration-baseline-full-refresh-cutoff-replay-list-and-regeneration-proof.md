---
objective: O1
status: pending
priority: P3
filed: 2026-12-19
source: 812 regeneration proof (4b7f1e, 2026-12-19); lead ruling
claimable: false
---

# Integration baseline: a full refresh with its cutoff, replay list and a regeneration proof

Parked, not claimable until the lead rules. The integration harness (`tests/integration/baseline.py`) loads the committed dated fixtures (schema baseline, hypertables, seeds, 2026-11-05) and replays the migrations after `_BASELINE_MIGRATION_CUTOFF` (576). The fixtures lag live by 100+ migrations, so every new migration is also replayed over a 2026-11-05 schema.

Found 2026-12-19 while proving the 812 regenerator change on a scratch database with migration 689 applied: regenerating the fixtures from a current schema and letting the harness rebuild its template FAILS at `568_canonical_bar_lineage_calendar_rescale.sql` ("cannot drop columns from view"), even with the cutoff raised to 689, so the replay list is governed by more than `_BASELINE_MIGRATION_CUTOFF`. The 812 branch also fixed two regeneration defects (the config seed's appended `config_history` INSERTs ran with an empty search_path, which broke migration 633's `fn_config_history_version_rises`, so regenerating the config seed has been broken since 633; and migration 689's trigger function now names `public.config_guarded_key`).

Scope: find what governs the replay list (baseline.py, conftest, the tolerated-failure list in the CI DB job, `.github/workflows/ci.yml` lines 276 to 330); raise the cutoff and fix the list; regenerate the fixtures from a current schema (scratch database on the test cluster, never live); prove it: the harness rebuilds its template and the integration tests that pass today pass on it, and the CI DB job's replay count and tolerated failures (575, 605) are re-stated. Done when one regeneration is committed with its proof and the cutoff, and an independent review is clear. Estimate 3 to 5 h (not measured).

## Design and feasibility (4b7f1e, 2026-12-19, test cluster only)

What governs the replay list: `tests/integration/baseline.py` `migrations_to_replay()` replays numbers above `_BASELINE_MIGRATION_CUTOFF` plus `_NOT_IN_BASELINE` (568 and 571 to 574 on 2026-11-05, "empty this set at the next regeneration"), minus `_LIVE_BUILD_ONLY` (605). The failure at 568 is that set: a regenerated schema already holds 568's view, and 568's `CREATE OR REPLACE VIEW canonical_bar_lineage` cannot drop columns from it. Raising the cutoff alone cannot fix it. The CI DB job is a second, independent list: `.github/workflows/ci.yml` loads the 2026-11-05 files by name and replays every migration numbered 560 or above (`[ "$n" -ge 560 ]`), tolerating 575 and 605 by name.

Feasibility, measured on the test cluster (port 5442): a scratch copy of the newest template (built from the 2026-11-05 baseline plus replay through 689, so it is a stand-in for live, not live) was dumped with the regenerator's own functions into a scratch directory; `build_template` with the cutoff 689 and `_NOT_IN_BASELINE` emptied built a database in 5 s with 0 replays, and a schema-only dump of it matches the source line for line (24,630 lines; only the pg_dump restrict token differs), with 12 hypertables, 549 config_schema rows, 247 guarded keys, 622 config_history rows and 1,551 instruments equal. With `_NOT_IN_BASELINE` kept, the build fails at 568 with the quoted error. No committed file changed; the scratch databases are dropped.

Plan for the landing: (1) regenerate from a live schema-only dump (read-only) with a new date; (2) point `baseline.py` at the new files, set the cutoff to the highest applied number, empty `_NOT_IN_BASELINE`, keep 605 in `_LIVE_BUILD_ONLY` only if it still replays; (3) in the same commit change ci.yml to the new file names, `-gt` the cutoff, and restate the tolerated list (575 and 605 no longer replay); (4) run the integration tests that pass today on the new template and compare the pass list; (5) delete the 2026-11-05 files. Not checked: a dump of live (the stand-in may differ in chunk and compression state of the hypertables file), the integration test pass list on the new template, and the CI job.

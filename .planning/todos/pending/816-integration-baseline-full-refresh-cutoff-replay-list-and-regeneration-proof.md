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

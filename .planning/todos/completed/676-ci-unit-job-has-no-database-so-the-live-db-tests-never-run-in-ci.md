---
status: completed
priority: P2
filed: 2026-11-26
source: indicagent-8c test hygiene audit (lane O, lead ruling 2026-11-25)
---

# CI has no database: the live-DB unit tests never run there

## What

The unit job in `.github/workflows/ci.yml` runs `pytest tests/unit/ -n auto` with no Postgres, so every test marked `requires_db` skips in CI and runs only on the host. About 55 tests are affected: `test_bar_source_policy_retirement.py` (15, the append-only trigger on a TEMP copy of `bar_source_policy`), `services/test_bar_derivation_policy_change_sql.py` (11), `core/test_resource_lease.py` (10), `scripts/test_fetcher_lock.py` (about 10), `services/test_ohlcv_raw_bulk_live.py` (7 or more), `test_canonical_bar_lineage_massive_migration_contract.py` (3), `services/test_bar_derivation_stage_lock.py` (1). A push that breaks one of them passes CI. Interim (landed with this todo): the `requires_db` marker on those tests, and a skip count by reason in the CI job (annotation "unit test skips").

## Design

A `timescale/timescaledb` service container on the unit job (credentials postgres/postgres, database `indicagent`, port 5432, matching the tests' `_LIVE_DB_DSN`), then one step that bootstraps the schema by replaying `production/migrations/*.sql` in order, then the existing pytest step. Recommendation: replay the migrations (one source of truth, and it tests them as a side effect), not a schema dump that can drift. The image must match production's extension set (TimescaleDB, pgvector; todo 654 moves the host to the Debian `timescaledb-ha` image, so pick the CI image after that decision).

## Cost and risks

About 600 migrations replayed on an empty database: the time is not measured (estimate a few minutes, which is added to every unit run; cache the bootstrapped data directory keyed on the migrations hash if it is more than about 3 minutes). Some migrations assume production data or compressed chunks and will fail on an empty database; the first step is to replay them locally on a scratch database and list the failures, which decides whether a baseline snapshot plus the recent migrations is needed. The tests' conftest guard already forces live connections read-only.

## Done when

The replay succeeds in CI, the `requires_db` tests run there with zero skips for "PostgreSQL not reachable" (the annotation shows it), and the job time is recorded here.

Related: [679](../completed/679-ci-skips-eleven-tests-that-read-untracked-data.md) (the other CI skips, untracked data).

## Probe state 2026-11-26 (indicagent-26)

The `db-tests` job (`.github/workflows/ci.yml`, non-gating) builds `production/Dockerfile.timescaledb`, loads `tests/integration/fixtures/schema_baseline_2026-11-05.sql` and its hypertables file, creates the two grant roles, loads the instrument and config seeds and replays migrations 560 and up: 91 live-DB tests pass, about 70 s for the job. Replaying all 605 migrations on an empty database does not work (159 files fail, 24 s: the v2.x history assumes tables that no longer exist), so the baseline is the base.

Two replayed migrations fail, and the gate will tolerate exactly these two:
- `575_feature_ic_scores_one_name.sql`: the baseline already holds the renamed table `feature_ic_scores` (migration 575's result), so `ALTER TABLE feature_ic_scores_v2 RENAME` fails on `feature_ic_scores_v2 does not exist`. The replay starts at 560 only because the baseline lacks the `split_factor_product` function that 568 creates and 588 uses; the baseline and the migration numbers overlap, so the overlap re-runs 575 on a database that already has its result.
- `605_universe_membership_reset_for_rebuild.sql`: a production-data guard (it refuses unless `universe_membership` holds 858,454 rows over 278 month-ends), expected to fail on an empty database.

Exit condition: dump a new dated schema baseline at the current migration head (`pg_dump --schema-only`, with the hypertables file), replay only migrations numbered after it, and the 575 entry disappears; 605 stays tolerated until its guard is skipped by a documented marker. At that point the tolerated list is 605 alone, or empty.

## Status 2026-12-02 (indicagent-61; built, closes when CI confirms)

The database job already ran (91 tests, about 70 s) from a hand-kept list of nine files, while 64 `requires_db` tests lived in the unit tree: a new live-DB test not on the list would never run in CI. Now:

- The DB tests job selects `-m requires_db tests/unit`, and the unit job deselects `requires_db` and `host_data` and prints one notice with each count. No service container is added.
- `tests/unit/test_live_db_write_boundary.py::test_every_live_database_file_carries_requires_db` fails on a live-DSN test file without the marker (two files that hold the literal only in a mock are listed). Three files were unmarked and now carry it: `test_database_timezone_utc.py`, `test_forward_span_guard_live.py`, `services/test_universe_membership_writer_live.py` (the last one is new to CI and may skip there for missing recorded bars; its reason shows in the job's `-rsf` output).
- CI's concurrency group no longer cancels a run on main (it cancelled the Unit Tests check on every head while several sessions pushed): `cancel-in-progress` is true for pull requests only. Signal: the share of main heads with a completed Unit Tests result; check date 2026-12-27.

Done when: the DB job and the unit job are green on one main head, the DB job's skip lines name no "PostgreSQL not reachable", and the job time is recorded here.

## Closure 2026-12-02 (indicagent-61, CI on d08e636bc, all five checks green)

- DB tests job: `72 passed, 2 skipped, 10023 deselected in 38.52s`, 46 s for the step, 79 migrations replayed with the two tolerated failures (575, 605) and none unexpected, 38 s image build and start. The two skips are `test_universe_membership_writer_live.py` (the recorded 2026-11 bars are not in the CI database); no skip names an unreachable PostgreSQL.
- Unit tests job: 8 minutes; the notice lists 3 skips, all the frozen-artifact tests (the ruled gap of todo 679), and prints `74 requires_db test(s) deselected` and `1 host_data test(s) deselected`.
- Concurrency: the first pushes after the change were not cancelled; the check date for the share of main heads with a completed Unit Tests result stays 2026-12-27 (it was zero over the five heads before, each cancelled by a newer push).

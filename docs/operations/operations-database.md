# Database — TimescaleDB Operations

**Version:** 2.11
**Last Updated:** 2026-10-27 (bar data layer and backfill sections only)
**Status:** current

---

> Cleaned 2026-10-30: the v2.x table lists, key columns, materialized views and freshness checks were
> removed (those tables no longer exist). The pre-clean text is in git history before this commit.

## Purpose

TimescaleDB operations: tables, migrations, backfill, compression, backup, and advanced gotchas for IndicAgent's cold storage layer.

**Architecture:** the streaming path is dormant; data arrives by nightly batch (the Alpaca nightly into `ohlcv_raw`; Massive raw loaded 2026-11-11; IBKR was removed 2026-11-13), then the canonical selection `market_data_ohlcv`. Compute reads the views, never the raw table. Writers persist in batch; the real-time path never touches the database directly.

---

## Tables

High level; the schema is in `production/migrations/` and the owners are in `docs/foundation/canonical-truth-registry.md`.

| Group | Tables | Retention |
|---|---|---|
| Bars | `ohlcv_raw` (every vendor answer, last-wins), `market_data_ohlcv` (canonical selection), views `market_data_ohlcv_tradeable` and `bar_source_policy_current`, `ohlcv_revision`, `bar_quality_flag`, `bar_session_choice`, `dividend_events` | Forever; `ohlcv_raw` is never wiped |
| Features | `feature_vectors`, `market_regimes`, `feature_ic_scores`, `macro_features` | Rebuildable cache |
| Research | `research_run`, `concept_registry`, `concept_evaluation`, `concept_gate` | Conclusions are records, kept |
| Registries | `instruments`, `instrument_tags`, `instrument_classification`, `controlled_vocabulary`, `config_schema`, `config_state`, `config_history` | Forever |

**Never delete `market_data_ohlcv` or `ohlcv_raw`.** All derived tables rebuild from them.

Time columns: `market_data_ohlcv` and `ohlcv_raw` use `timestamp` (not `ts`); `feature_vectors` uses `bar_ts` and `tf`.

**Checkpoint files** (not DB) are in-process state only; delete to force a cold start.

---

## Bar data layer (phases 185 and 191, current as of 2026-10-27)

This section is current; the banner above applies to the rest of the file. Terms (observation,
canonical bar, scrub flag, quarantine, corporate action, listing venue, bar content digest,
derived grid) are defined in `docs/foundation/glossary.md`; owners are in
`docs/foundation/canonical-truth-registry.md`.

### Tables

| Table | Holds | Writer |
|-------|-------|--------|
| `ohlcv_request` | Every provider history request and its outcome (`bars`, `no_data`, `timeout`, `failed`, `legacy_import`), any timeframe, with route, `primary_exchange` and `caller` | `services/ohlcv_request_writer.py` |
| `ohlcv_raw` | The single raw store of vendor answers (todo 533): every bar a supplier served, under its `(vendor, kind)` label, one row per (symbol, timeframe, vendor, kind, timestamp), any timeframe | `services/ohlcv_raw_writer.py` (single writer) |
| `ohlcv_load`, `ohlcv_revision` | The write record of every bar writer (ingress write contract, migration 448; raw-first since phase 191): one `ohlcv_load` row per series written, with `caller`, `destination` (`raw` or `market_data_ohlcv`; `d1` and `archive` on older rows), `batch_id`, `n_new`, `n_changed`, `n_unchanged`, `n_removed`, `n_superseded`; the old values of any bar a write replaced in `ohlcv_revision`, with `origin` (`raw`, `superseded`; `load`, `archive_segment` on older rows). Both are permanent lineage | every bar writer through the contract (`bar_derivation` stages, the fetch paths, the load engine) |
| `bar_source_policy` | Dated source policy per timeframe and per symbol exception, `[valid_from, valid_to)`, `ingress_mode`, `primary_source`, `fallback_source`, reason, evidence; a row is closed or retired (migration 520), never edited. Read through `bar_source_policy_current` (live rows; a guard test forbids reading the table) | `scripts/ops/bars/ops_source_policy.py` |
| `market_data_ohlcv` | Canonical bars, real rows only (no `synthetic_fill` since 185-25), labeled `vendor` and `kind`. 1d: `(massive, sip_flat_adj)` from 2003-09-10 to the archive end (2026-11-16), `(alpaca, sip_rth)` after it, no fallback (d2-v6, rebuilt in one pass at step 7, 2026-11-16; the Tradier rows were deleted by migration 589 on 2026-11-12); 5m: Massive then Alpaca on the same seam; 15m/1h: `(derived, 5m_grid)`; 1m and 4h are not canonical | 1d, 15m, 1h: `bar_derivation`; 5m, 1m, 4h: `services/bar_selection.py`, called by the ingress contract after each raw write |
| `bar_session_choice` | One row per non-trivial 5m/1m/4h session choice (a fallback session, a session no vendor holds completely), migration 480 | `services/bar_selection.py` |
| `ohlcv_coverage` | Per (symbol, timeframe, provider) bounds, row count and last fetch status: the fetcher's ranking cache, derived and rebuildable (`--rebuild-coverage`) | the fetch paths (`services/ohlcv_coverage_writer.py`) |
| `listing_end` | A name's recorded last session after a merger, buyout or delisting (migration 518); `freshness_1d` judges the name up to it. Read `listing_end_current` | migration only |
| `integrity_monitor` (`monitor_type = 'bar_integrity'`) | D7 verdict rows, subject `SYM\|tf`, one per check; the promotion and rebuild gate reads them (`verdict_gate.py`) | `services/bar_reconciliation_audit.py` |
| `canonical_bar_lineage` | View (migration 447): which stored vendor bar each canonical 1d bar equals (`ohlcv_raw` joined to `ohlcv_request`), derived on read | none (a view) |
| `bar_quality_flag` | Scrub flags; `quarantine = true` hides the bar | `bar_scrub` (via the daily stage), `bar_derivation` |
| `corporate_action` | Splits and reverse splits, append-only, `supersedes` and `void` for corrections | split detect (`ops_split_detect.py`: the sanctioned corrections; the nightly overlap detection was deleted with the IBKR lane, 2026-11-13); `tradier_refetch` rows (the Tradier loader, deleted in 185-48) and seam audit rows are history |
| `listing_venue` | Point-in-time listing venue spans per symbol (D6) | `services/listing_venue_writer.py` (manual run) |
| `bar_content_digest` | Per (symbol, timeframe, month) checksum, append-only | `bar_derivation` |
| `bar_derivation_batch` | One row per derivation-side run: stage, rule version, code commit, APR snapshot | every derivation-side writer |
| `ohlcv_empty_history` | Spans every required route answered no_data for | the fetch helpers (`_empty_history.py`) |

The fetch bookkeeping table was dropped by migration 459 (plan 185-43); progress is
`ohlcv_coverage` and promotion reads verdicts. `ohlcv_observation` and
`ohlcv_intraday_raw_archive` were dropped by migration 499 (plan 191-16): plan 191-05 had moved
every write to `ohlcv_raw` and plans 191-13 and 191-16 proved the canonical output equal, so the
stores they replaced were dead weight. A COPY backup of both (218,252,126 rows, 50 gzip slices
with sha256 in `old_store_backup_manifest.json`) sat in `data/backups/191/` (retention ended 2026-11-12; the backup directory and
the old store backup script under `scripts/ops/bars/` are gone). `ohlcv_raw` is a compressed hypertable;
the fetch-ledger tables are plain tables.
`ohlcv_request` is mutable since migration 438; `corporate_action`, `bar_content_digest` and
`listing_venue` refuse rewrites in a trigger (superuser included).

Tradier: fully removed 2026-11-12 (migration 589 deleted its bar rows, `ohlcv_revision` and
`ohlcv_coverage` rows; its `ohlcv_request` and `ohlcv_load` rows stay as lineage). Code archived
at tag `archive/tradier-2026-11`.

### Roles

Both writer roles are `NOLOGIN`; the `postgres` login narrows itself with
`SET LOCAL ROLE <role>` inside each write transaction, so grants are the fence.

- `ohlcv_observation_writer`: SELECT, INSERT, UPDATE and DELETE on `ohlcv_request` (plus SELECT
  on `instruments`); the name outlives the 191-16 drop of its old tables (a role rename is a
  migration with no benefit) and its live user is `services/ohlcv_request_writer.py`.
- `bar_derivation_writer`: DML on `market_data_ohlcv` and the derivation side tables; read-only on
  the raw layer; INSERT and `UPDATE (valid_to)` only on `listing_venue`.

### Views

- `market_data_ohlcv_tradeable`: `volume > 0` and no quarantine flag. Every research and compute
  read goes through it (`tests/unit/test_market_data_ohlcv_boundary.py`).
- `market_data_ohlcv_scrub_input`: every traded bar, quarantined included; the scrub stage's
  input.
- `corporate_action_current`, `bar_content_digest_current`: rows nothing later supersedes.
- `ohlcv_venue_head`: per (symbol, route) first and last venue bar and the SMART head;
  `pre_move` marks venue history before the head (the moved-name inventory). It also lists
  the `TRADIER` route; filter routes to the venue list.

Readers of the raw layer exclude rows a test wrote: `ohlcv_request.caller NOT LIKE 'test-%'`
(todo 494).

### Nightly bar chain

Four timers. Sources are chosen per date by `bar_source_policy_current`:

- 1d (d2-v6, rebuilt at step 7, 2026-11-16): Massive from 2003-09-10 to the archive end,
  Alpaca SIP (`sip_rth`) after it, no fallback and no IBKR; a zero-volume bar never serves
  (docs/operations/massive-step7-runbook.md).
- 5m (same rule and seam): Massive minute files to the archive end, Alpaca SIP (`sip_rth`) after it.
  `iex_rth` and extended-hours bars are raw only and never selected.

1. `indicagent-alpaca-nightly.timer` (04:40 UTC) runs `scripts/ops/bars/ops_bar_nightly.py
   --vendor alpaca --apply`: every active name's recent 5m and 1d SIP window
   (`infra.alpaca.nightly_window_days`), ending `infra.alpaca.sip_recent_lag_minutes` (20)
   before now because the free plan refuses recent SIP, bounded by
   `infra.alpaca.nightly_max_requests` and `infra.alpaca.nightly_deadline_minutes`. 5m is
   selected into canonical in the same transaction; 1d is raw capture only. Its log is
   `logs/ops_bar_nightly.log` (structlog at info, per-window errors as `ops_bar_nightly.window_failed`);
   journald holds only the unit's start, stop and the one summary line with the error count.
3. `indicagent-bar-derivation-daily.timer` (05:20 UTC) runs `bar_derivation --stage daily
   --changed-only --apply`, deriving the night's 1d into canonical. Without it the audit at
   06:00 UTC reads every name one session short (a night's `lineage_missing`,
   `policy_conformance`, `canonical_recompute` and `coverage_cache` findings, one per name).
4. `indicagent-bar-derivation-grid.timer` (05:45 UTC) runs `bar_derivation --stage grid
   --changed-only --apply`, deriving 15m/1h from the night's 5m.
5. `indicagent-bar-reconciliation-audit.timer` (06:00 UTC) runs the D7 audit
   (`services/bar_reconciliation_audit.py`), with retries at 10, 14, 18 and 22:00 UTC that do nothing
   once the day's run has completed.

`indicagent-massive-nightly.timer` (`scripts/ops/bars/ops_massive_nightly.py`) is in the repo and
not installed; the Massive plan is live to 2027-01-09 but the nightly is not installed; canonical bars use Massive to the 2026-11-16 seam and the tapes are under `data/massive/tapes/` (see `docs/reference/data-adjacency-register.md`).

D7 checks (findings go to `integrity_monitor` and OTel, never the exit code):
`unexplained_seams`, `dividend_freshness`, `nightly_skipped`, `stray_sources`, `switches`, `isolated_wick`,
`spread_leg_pairs` (every current `spread_leg` tag names a real, reciprocal pair other than
itself; todo 678), `completeness`, `masked_slots`, `held_names`. It also writes the verdict
report: one `bar_integrity` row per (symbol, timeframe, check) for the 1d checks
(session_coverage, policy_conformance, lineage_missing, canonical_recompute, digest_fresh,
unexplained_seam, split_continuity, freshness_1d) and the intraday checks (slot_coverage,
digest_fresh, coverage_cache, grid_recompute, stray_vendor_rows; slot_coverage judges only the
calendar month after each `universe_membership` tier_5m as_of (the scope-B bucket in `services/corpus_rerun_data_gate.py` uses the unshifted as_of year, so the two differ by one month at a year edge), and a name with none passes; `python -m
services.bar_reconciliation_audit --slot-coverage-only` writes just those verdicts). Promotion and the phase 186
rebuild pass only on passed, fresh verdicts (`src/intelligence/bars/verdict_gate.py`).

`session_coverage` (1d) is the share of NYSE sessions that hold a canonical bar or an
`ohlcv_empty_history` span, judged from max(the name's first canonical bar, the session
calendar's first session, 2005-01-03) to the last completed session. The era start is
`MarketCalendar.first_session("NYSE")` (`src/core/market_calendar.py`), the date before which no
feature row can exist, so a hole earlier than it is not judged. A missing bar is never read as a
no-trade day: the vendors serve explicit zero-volume bars and have multi-week history holes, so
absence cannot be told from a hole. Analysis: `191-SESSION-COVERAGE-FIX.md`.

`coverage_cache` rebuilds the coverage ledger in a transaction it always rolls back, under the exclusive ledger lock (todo 640; every ledger writer takes it shared per delta, so none can slip a delta between the two snapshots). It needs no other lock and never waits for a fetcher window (todo 642 deleted the fetcher-lock poll and its two APR keys, migration 645), so it runs as the last step of every run, after every other verdict is written and with no pool connection held. Its wait for the exclusive lock is bounded by `infra.bar_integrity.coverage_cache_lock_timeout_s` (900 s, migration 646; the rebuild holds the lock 5 to 9 minutes, measured 2026-12-02): past it the check raises `LedgerLockTimeout` and never runs unlocked, and `ops_coverage_rebuild.py` takes the same bound.

`grid_recompute` (todo 657, replacing `grid_parity` and the retired `daily_vs_intraday`, whose IBKR
inputs are gone) compares the stored canonical 15m and 1h rows of the months `digest_scope` picks with
the derivation of the current 5m bars (`session_grid.aggregate_session_grid`), field by field and
identity included: a changed, missing or extra bucket fails, and a name whose 5m bars derive buckets
while its stored grid is empty fails (no stored rows is never a pass). `digest_fresh` cannot see this:
the grid stage writes the digest from the values it derived, not from the rows it stored. The verdict
metric is the number of differing buckets; the run log lists the failing names under
`bar_integrity.grid_recompute_findings`.

Both intraday checks recompute every month of a name at least once per
`infra.bar_integrity.intraday_full_sweep_days` (7), spread over the runs: each run takes every name whose last
full recheck is that old or unrecorded, plus the oldest names up to the share of the 7 days that passed since
the last run (`full_recheck_due`), so a skipped night delays no name past the next run. The record is one
`digest_name_full_recheck` fact per name (subject `intraday|sweep|SYM`, value the run start in epoch seconds).
A weeknight costs more than the share alone: the grid derivation's loads span each active name's whole history,
so every name derived that night is rechecked in full as well.

Grafana rules on these gauges: `bar_integrity_failing`, `bar_integrity_report_stale`,
`bar_freshness_1d` (a name more than `threshold.bar_integrity.freshness_max_lag_sessions_1d`
sessions behind, judged only up to a recorded `listing_end`; `bar_freshness_1d_unlisted` covers
names without one) and
`revision_refused` (refused derived loads plus unreviewed basis-change restatement flags; vendor
loads are never refused, D-191-N).

Not in the chain: `services/listing_venue_writer.py` (run after an onboarding batch is
promoted; append-only, idempotent).

---

## Primary key inventory (D-37, phase 186)

Rule: **every new table carries a primary key**. On hypertables the PK must include
the time (partition) column; Timescale 2.27.1 cannot convert an existing index into
a constraint on a hypertable (`ADD CONSTRAINT ... USING INDEX` errors with
"hypertables do not support adding a constraint using an existing index"), so a
declared PK has to be planned at table creation, not retrofitted cheaply. A UNIQUE
index over all-NOT-NULL columns including the time column is functionally
equivalent (dedup, `ON CONFLICT` resolution) and is the one standing exception:

- `market_data_ohlcv` — `market_data_ohlcv_pkey_idx` UNIQUE ("timestamp", symbol,
  timeframe), all columns NOT NULL, includes the partition column. Declared the
  recorded PK-equivalent exception (design 14.5, migration 193's verified-working
  form; converting the 674M-row compressed hypertable is not worth a second
  full-size blocking rebuild).

Inventory taken 2026-09-28 (migration 385): every public table then lacking a PK,
and its disposition.

| Table | Disposition |
|---|---|
| `ctx_events` | Dropped by 186-11 (owner of the writer) |
| `feature_ic_scores_history` | Dropped by 186-22 (old chain) |
| `market_data_ohlcv` | Kept: unique-index PK equivalent (exception above) |
| `dlq_events` | `PRIMARY KEY (id, routed_at)`; `dlq_events_dedup_idx` remains the `ON CONFLICT` target |
| `integrity_monitor` | `PRIMARY KEY (id, evaluated_at)`; expression unique index remains the `ON CONFLICT` target |
| `drift_monitor` | Dropped (migration 385): empty, no code writer or reader |
| `service_health_events` | `id` IDENTITY + `PRIMARY KEY (id, ts)` |
| `signal_transform_log` | `id` IDENTITY + `PRIMARY KEY (id, ts)` |

Adding a column with a default (the identity `id`) cannot break writers because
every INSERT into these tables names its columns (verified by grep before the
migration). A surrogate `(id, time)` PK is unique by construction: the sequence
makes `id` distinct even for identical logical rows.

---

## Postgres settings (D-38, phase 186)

`production/docker-compose.yml` (the timescaledb service's `command:` list and
`shm_size`) is the **only** place server settings are set. Never `ALTER SYSTEM`,
never a role- or database-level override: those hide from the compose file and
reappear as drift. Exceptions present in `postgresql.auto.conf` on 2026-12-12:
`effective_cache_size`, `checkpoint_timeout`, `max_wal_size`, `wal_compression`,
`max_slot_wal_keep_size` (the last four: `operations-disaster-recovery.md`), `primary_slot_name` and
`timescaledb.max_tuples_decompressed_per_dml_transaction`. Current values, applied 2026-10-11
(commit 29f507735):

| Setting | Value | Formula and inputs |
|---|---|---|
| `shared_buffers` | 14GB | 25% of MemTotal (59.44 GiB on the new server since 2026-11-12, `/proc/meminfo`), rounded down to a whole GB. Was 7GB on the 29.47 GiB server. |
| `work_mem` | 256MB | Largest power of two with `work_mem x hash_mem_multiplier (2) x (max_parallel_workers_per_gather (12) + 1) x peak active backends (3, 60 s sample)` under the bound MemTotal 59.44 - shared_buffers 14 - other containers ~8.2 GiB (redpanda at its 6 GiB limit) - 4 GiB host reserve = 33.2 GiB; 78 x 256MB = 19.5 GiB. (128MB on the 29.47 GiB server: 10.3 GiB bound.) Spill evidence: 1,151 GB in 68,243 temp files under the old 8 MB. |
| `shm_size` | 26g | `work_mem 256MB x 2 x 13 x 4` concurrent parallel queries = 26,624 MB, rounded up (13g at work_mem 128MB). A tmpfs cap, not a reservation. Was 512m, which the measured spill (7,392 kB disk in one hash) could overflow. |
| `effective_cache_size` | 40GB | Planner hint, allocates nothing. Set to about 85% of the typical page cache (47 GiB buff/cache, 2026-11-14) rather than the 17340MB left from the 29 GiB server. Plans on three representative queries (1d tradeable count, 30-day 5m group-by, `ohlcv_revision` window) were identical before and after. Live 2026-11-14 20:37Z through a lead-approved reload-only `ALTER SYSTEM` (before value 17340MB; undo `ALTER SYSTEM RESET effective_cache_size; SELECT pg_reload_conf();`). The compose flag carries it from the next recreate; run `ALTER SYSTEM RESET effective_cache_size` then, so no `postgresql.auto.conf` entry hides in the data volume. |
| unchanged | — | `maintenance_work_mem` 2GB, `max_connections` 200, `max_locks_per_transaction` 16384, `wal_buffers` 8192, `log_min_duration_statement` 1000ms, `max_parallel_workers` 24, `max_parallel_workers_per_gather` 12, `hash_mem_multiplier` 2, `dynamic_shared_memory_type` posix. |

R-12 cause, for the record: the container created 2026-06-22 carried
`work_mem=8MB` on its command line; the compose edit to 64MB (`48bd250fa`,
2026-08-13) never reached the server because the container was only ever
restarted, never recreated, and a restart reuses the recorded `Cmd`. An
unrelated recreation on 2026-10-07 healed `work_mem` to the compose 64MB; the
D-38 apply on 2026-10-11 recreated it again with the values above. Versions
were unchanged across the apply (PostgreSQL 18.4, timescaledb 2.27.1,
vector 0.8.2). The server reports 18.6, 2.32.0 and 0.8.7 on 2026-12-12.

Measured effect on the top read-only spiller (`SELECT DISTINCT ts FROM
market_regimes WHERE regime_group='equity' AND tf='5m' AND
regime_label='low_bull' AND ts <= '2025-12-24 05:15:00+00'`,
`EXPLAIN (ANALYZE, BUFFERS)`, warm runs):

| Metric | Before (work_mem 8MB, buffers 3GB) | After (128MB, 7GB) |
|---|---|---|
| HashAggregate batches | 5 (7,392 kB to disk; temp read 724, written 1,461) | 1, no disk |
| Aggregate memory | 16,441 kB | 32,793 kB |
| Buffers | hit 8,246, read 122,133 | hit 130,379 |
| Execution time | 315.5 ms | 229.4 ms |

Applying a settings change (recreate, do not just restart):

```bash
cd /home/bg/dev/indicagent/production
# gate first: no batch job, no research run, no timer within 30 min (SOP)
docker compose up -d --no-deps --no-build timescaledb
```

`--no-deps` because dependent services must not be bounced, `--no-build`
because a rebuild changes the Timescale or pgvector version unless the base is
pinned (the Dockerfile pins the base image by digest since 2026-11-22, so a rebuild
reproduces it; moving the pin is a deliberate change) (record `SELECT version()` and
`SELECT extname, extversion FROM pg_extension` before and after; a change is a
failure). A plain restart is not enough: it reuses the old `Cmd`, which is
exactly how R-12 happened.

Post-change check (a settings edit that did not reach the server is a silent
wrong answer):

```bash
.venv/bin/python -m scripts.ops.db.ops_pg_settings_baseline
# compare section must contain zero entries with status "drift"
docker inspect timescaledb --format '{{index .Config.Labels "com.docker.compose.config-hash"}}'
docker compose -f /home/bg/dev/indicagent/production/docker-compose.yml config --hash timescaledb
# the two hashes must be equal
```

The container's `com.docker.compose.config-hash` label records the compose
content it was created from; `docker compose config --hash` recomputes it from
the file on disk. A mismatch means the file changed without a recreate.

---

## Connection

```bash
# From host
psql -U postgres -h localhost -d indicagent

# From Docker
docker exec -it timescaledb psql -U postgres indicagent

# Common queries
psql -U postgres -h localhost -d indicagent -c "<query>"
```

---

## Migrations

Migrations live in `production/migrations/` and are numbered sequentially.

### First-time setup

There is no supported way to build the schema by replaying the migrations: about a quarter of the
early ones cannot apply to an empty database (`tests/integration/baseline.py`). A lost or new
database is restored from backup (`docs/operations/operations-disaster-recovery.md`).
Never replay the numbered migrations against a populated database: several delete or truncate data.

### Apply a single migration

Dry-run it first (next section), and apply it only with no run in flight.

```bash
# Method 1: Direct
psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 \
  -f production/migrations/NNN_name.sql

# Method 2: Via docker cp
docker cp file.sql timescaledb:/tmp/file.sql
docker exec timescaledb psql -U postgres -d indicagent -v ON_ERROR_STOP=1 -f /tmp/file.sql
```

**Gotcha:** `docker exec timescaledb psql ... -f /dev/stdin <<'EOF'` does NOT work. Always copy the file first.

### Dry-run a migration before applying it

```bash
.venv/bin/python tools/migration_dry_run.py production/migrations/650_x.sql \
    --readback "SELECT count(*) FROM the_table"
```

Never wrap a migration in an outer `BEGIN` and `ROLLBACK`: a migration with its own `COMMIT` ends
the outer transaction and everything after it autocommits (2026-12-02, migration 647). The tool
lexes the file and replaces its own COMMIT with `SET CONSTRAINTS ALL IMMEDIATE` (deferred checks
fire), the read-backs and ROLLBACK, under `SET LOCAL lock_timeout` and `statement_timeout`. It
accepts only plain SETs, one BEGIN, the body and one final COMMIT (or a file with no transaction
control, which it wraps), and refuses anything it cannot roll back whole (VACUUM, CONCURRENTLY,
CALL, dblink, several transactions, psql meta-commands); apply those in a quiet window instead. A
runtime check compares the transaction id after BEGIN with the one before ROLLBACK and exits 1
loudly if they differ. Sequence values drawn during the dry run stay drawn.
`tests/unit/tools/test_migration_dry_run.py` fails on any written wrapper dry run.

### Migration version

There is no migration version table; applied state is the highest-numbered file in
`production/migrations/` that has been run with `psql -f` on this database. To verify a deployment,
check that an object from the newest applied migration exists, e.g.:

```sql
SELECT to_regclass('public.ohlcv_revision');  -- any object a recent migration created; NULL means it never ran
```

---

## Backfill and Gap-Fill

The IBKR history stream was removed 2026-11-13. Alpaca history is
`scripts/ops/bars/ops_bar_nightly.py` with a wide `--days` window. Both write `ohlcv_raw`
last-wins through the ingress contract: a re-fetch replaces a vendor's own stored answer and logs
the old values in `ohlcv_revision`, it never skips an existing row. Commands:
`docs/reference/cheatsheet.md` and the script's own docstring.

The v2.x reset, replay and historical-pipeline scripts this section used to list
(`infrastructure_reset_pipeline_data.py`, `infrastructure_run_historical_pipeline.py`,
`debug_lifecycle_replay.py`) were deleted with the v2.x path (plan 185-45).

---

## Compression

Compression policies are per hypertable (`compress_after`, read from
`timescaledb_information.jobs` on 2026-12-12): `ohlcv_raw` 60 days; `market_data_ohlcv` and
`market_regimes` 30 days; `macro_features`, `config_history`, `dlq_events` and `remediation_ledger`
7 days; `service_health_events` 2 days.

### Check compression status

```sql
SELECT h.hypertable_name, s.total_chunks, s.number_compressed_chunks
FROM timescaledb_information.hypertables h,
     LATERAL hypertable_compression_stats(format('%I.%I', h.hypertable_schema, h.hypertable_name)::regclass) s;
```

### Manually compress

```sql
-- After a large load. Keep the policy's 30 days: the nightly derivation still writes recent chunks.
SELECT compress_chunk(c, if_not_compressed => true)
FROM show_chunks('market_data_ohlcv', older_than => INTERVAL '30 days') c;
```

### Bulk UPDATE on compressed data

Decompresses chunks by default and can hit tuple limits. Disable limit for large updates:

```sql
SET timescaledb.max_tuples_decompressed_per_dml_transaction = 0;
-- then run your UPDATE
```

### `CREATE INDEX CONCURRENTLY`

Not supported on hypertables — omit `CONCURRENTLY`.

### Recompress after backfill

After any large backfill, check for anomalously large compressed chunks:

```sql
SELECT chunk_name, pg_size_pretty(total_bytes)
FROM timescaledb_information.chunks
WHERE hypertable_name = 'market_data_ohlcv'
ORDER BY total_bytes DESC
LIMIT 10;

-- Recompress a specific chunk
CALL recompress_chunk('_timescaledb_internal._hyper_1_42_chunk');
```

---

## VACUUM

Cannot run inside a transaction block. Use standalone command:

```bash
docker exec timescaledb psql -U postgres -d indicagent -c "VACUUM ANALYZE market_data_ohlcv;"
```

### Autovacuum on hypertables

`ALTER TABLE` settings only apply to the parent, not existing chunks. To cover all chunks:

```sql
DO $$
DECLARE r record;
BEGIN
  FOR r IN SELECT chunk_schema, chunk_name FROM timescaledb_information.chunks
           WHERE hypertable_name = 'market_data_ohlcv' AND hypertable_schema = 'public'
  LOOP
    EXECUTE format('ALTER TABLE %I.%I SET (autovacuum_vacuum_scale_factor = 0.01)', r.chunk_schema, r.chunk_name);
  END LOOP;
END $$;
```

**Important:** Use `record` type (not `text`) to avoid ambiguous column name conflicts with `chunk_name`.

### TRUNCATE Behavior

`TRUNCATE` removes all chunks — after `TRUNCATE`, `timescaledb_information.chunks` returns 0 rows. Autovacuum settings on parent automatically apply to all future chunks.

`set_chunk_time_interval()` applies to new chunks only — best done while table is empty after TRUNCATE:

```sql
TRUNCATE your_table;
SELECT set_chunk_time_interval('your_table', INTERVAL '1 month');
```

---

## Performance Analysis

### Slow query analysis

`pg_stat_statements` is enabled:

```sql
SELECT calls, round(mean_exec_time::numeric, 2) AS mean_ms, query
FROM pg_stat_statements
ORDER BY total_exec_time DESC
LIMIT 10;
```

### Parallel query errors in Docker

```sql
SET max_parallel_workers_per_gather = 0;
```

### Index usage

`pg_stat_user_indexes.idx_scan` is always 0 for hypertable parents — chunk-level indexes are tracked separately. Never use idx_scan=0 to identify unused indexes on hypertables.

### Table size

`pg_total_relation_size()` returns near-zero for hypertable parents. Use:

```sql
SELECT pg_size_pretty(hypertable_size('market_data_ohlcv'));
```

### Row count estimates

`COUNT(*)` locks all chunks on multi-chunk hypertables. Use `reltuples` for estimates:

```sql
SELECT reltuples::bigint FROM pg_class WHERE relname = 'market_data_ohlcv';
```

---

## Backups

Backups are base backups plus the WAL archive on `ubuntu2`; restore and drill procedures are in
`docs/operations/operations-disaster-recovery.md`. **Do not use `pg_dump` for hypertables**: chunks
do not restore cleanly.

### Schema-only dump

If you must use `pg_dump` (schema only, or non-hypertable data), always redirect stderr separately — `pg_dump ... 2>&1` corrupts `--Fc` binary output:

```bash
pg_dump -U postgres -h localhost -d indicagent -Fc -f backup.dump 2>dump_errors.log
```

---

## Compression Settings Verification

`compression_enabled=true` ≠ policy exists. Verify:

```sql
SELECT hypertable_name, config
FROM timescaledb_information.jobs
WHERE application_name LIKE 'Columnstore%';
```

---

## Materialized Views

A materialized view appears in `pg_stat_user_tables` but cannot be TRUNCATEd; refresh it with `REFRESH MATERIALIZED VIEW <name>`. The only one now is `remediation_success_rates`.

---

## Hypertable Migration

Never use `pg_dump/restore` for hypertables; chunks do not restore cleanly. Use raw volume copy,
with the `timescaledb` container stopped and no run or heavy job in flight:

```bash
docker run --rm -v old-vol:/src:ro -v new-vol:/dst alpine sh -c "cd /src && cp -a . /dst/"
```

---

## Freshness Checks

These scan whole hypertables: not beside a heavy job.

```bash
# Latest canonical bars per timeframe
psql -U postgres -h localhost -d indicagent -c \
  "SELECT timeframe, MAX(timestamp) AS last_bar FROM market_data_ohlcv GROUP BY timeframe"

# Latest feature rows per timeframe
psql -U postgres -h localhost -d indicagent -c \
  "SELECT tf, MAX(bar_ts) AS last_feature FROM feature_vectors GROUP BY tf"
```

---

## See Also

- **Infrastructure:** `docs/operations/operations-infrastructure.md` — Docker, systemd
- **Observability:** `docs/operations/operations-observability.md` — Metrics, dashboards
- **Migrations:** `production/migrations/` — Migration scripts

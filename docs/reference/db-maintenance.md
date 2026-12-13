<!-- generated-by: gsd-doc-writer -->
# Database Maintenance Runbook

**Version:** 4.0
**Last Updated:** 2026-12-12
**Status:** current

TimescaleDB handles most routine maintenance automatically (compression, retention). This doc covers what is automated, what requires manual intervention, and the scheduled cadence for health checks. Compressed-hypertable column type migrations follow a separate, mandatory pattern — see `docs/foundation/timescaledb-compressed-column-migration.md` (the `VACUUM` after recompress step) — this doc does not duplicate that content. Diagnosing a slow batch job against a hypertable (chunk count, compression status) follows `docs/foundation/performance-investigation-sop.md` — this doc covers scheduled/routine maintenance, not incident diagnosis.

## Data retention

**We do not drop signal-bearing data.** Retention policies exist for audit and infrastructure tables
only. Bars, raw vendor answers and feature rows have none.

## Automated policies (no action needed)

Read from `timescaledb_information.jobs` on 2026-12-12:

| Table | Compression after | Retention |
|---|---|---|
| `ohlcv_raw` | 60 days | none |
| `market_data_ohlcv`, `market_regimes` | 30 days | none |
| `config_history` | 7 days | none |
| `macro_features` | 7 days | 1 year |
| `remediation_ledger` | 7 days | 90 days |
| `dlq_events` | 7 days | 30 days |
| `service_health_events` | 2 days | 7 days |

Check that the background jobs run:

```sql
SELECT j.job_id, j.application_name, j.hypertable_name, j.schedule_interval,
       j.next_start, s.last_run_status
FROM timescaledb_information.jobs j
JOIN timescaledb_information.job_stats s USING (job_id)
ORDER BY j.hypertable_name;
```

---

## Weekly: Slow Query Review (~5 min)

Run after market hours (Friday evening or Sunday). Catches degraded queries early.

```sql
-- Top 10 slowest queries by total execution time
SELECT calls,
       round(mean_exec_time::numeric, 2) AS mean_ms,
       round(total_exec_time::numeric, 0) AS total_ms,
       rows,
       substring(query, 1, 120) AS query
FROM pg_stat_statements
ORDER BY total_exec_time DESC
LIMIT 10;

-- Reset after reviewing so next week is a clean window
SELECT pg_stat_statements_reset();
```

If mean_ms > 100ms for a frequently run query, investigate with EXPLAIN ANALYZE.

---

## Weekly: Vacuum and Statistics Health (~2 min)

Autovacuum handles routine work, but verify it's keeping up:

```sql
SELECT relname,
       last_autovacuum,
       last_autoanalyze,
       n_dead_tup,
       n_live_tup,
       round(100.0 * n_dead_tup / nullif(n_live_tup + n_dead_tup, 0), 1) AS dead_pct
FROM pg_stat_user_tables
WHERE schemaname = 'public'
ORDER BY n_dead_tup DESC;
```

**Action thresholds:**
- `dead_pct > 10%` on any table - run `VACUUM ANALYZE <table>;` manually
- `last_autoanalyze` null or older than 1 week on an active table - run `ANALYZE <table>;`
- `last_autovacuum` null on a table with writes - check autovacuum is running: `SELECT * FROM pg_stat_progress_vacuum;`

Note: `VACUUM` cannot run inside a transaction block. Run as standalone:
```bash
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -c "VACUUM ANALYZE feature_vectors;"
```

**Compressed-hypertable exception:** a plain `VACUUM ANALYZE` here is for routine dead-tuple cleanup on normal write activity. It is not a substitute for the mandatory bare `VACUUM <table>;` step after any migration that runs `decompress_chunk()` → `ALTER COLUMN TYPE` → `compress_chunk()` on a compressed hypertable — see `docs/foundation/timescaledb-compressed-column-migration.md`. That step reclaims decompressed heap pages left behind by the migration itself; autovacuum is not guaranteed to pick them up promptly.

---

## Weekly: Index Health (~2 min)

```sql
-- Check for bloated or unused indexes
SELECT schemaname, relname AS table, indexrelname AS index,
       idx_scan, pg_size_pretty(pg_relation_size(indexrelid)) AS size
FROM pg_stat_user_indexes
WHERE schemaname = 'public'
ORDER BY idx_scan ASC, pg_relation_size(indexrelid) DESC;
```

**Action thresholds:**
- Index with `idx_scan = 0` after 2+ weeks of normal use - candidate for removal (confirm query patterns first)
- Index size > 500MB - check for bloat with `pgstattuple` extension

---

## Monthly: Chunk and Storage Audit (~5 min)

**Gotcha (TimescaleDB 2.27.1):** `timescaledb_information.hypertable_compression_stats` no longer exists as a catalog view — it is now a **function**, `hypertable_compression_stats(regclass)`, taking one hypertable at a time. Cross-hypertable queries need a `LATERAL` join:

```sql
-- Total size + compression ratio per hypertable
SELECT h.hypertable_name, s.total_chunks, s.number_compressed_chunks,
       pg_size_pretty(s.before_compression_total_bytes) AS uncompressed,
       pg_size_pretty(s.after_compression_total_bytes) AS compressed,
       round((100.0 * (1 - s.after_compression_total_bytes::numeric /
             nullif(s.before_compression_total_bytes, 0)))::numeric, 1) AS compression_pct
FROM timescaledb_information.hypertables h,
     LATERAL hypertable_compression_stats(format('%I.%I', h.hypertable_schema, h.hypertable_name)::regclass) s
WHERE h.compression_enabled
ORDER BY s.after_compression_total_bytes DESC NULLS LAST;

-- Number of chunks per hypertable
SELECT hypertable_name, count(*) AS chunks,
       sum(is_compressed::int) AS compressed_chunks
FROM timescaledb_information.chunks
GROUP BY hypertable_name
ORDER BY hypertable_name;
```

Same `chunks`/`is_compressed` diagnostic that `docs/foundation/performance-investigation-sop.md` calls out as a first-class suspect before theorizing about a slow batch job — check chunk count and compression status there before assuming disk-locality or another root cause.

If compression_pct < 50% on a table that should be compressing, check that the compression job ran:
```sql
SELECT j.job_id, j.hypertable_name, s.last_run_status, s.last_successful_finish
FROM timescaledb_information.jobs j
JOIN timescaledb_information.job_stats s USING (job_id)
WHERE j.proc_name = 'policy_compression';
```

---

## As-needed: after a large load

```bash
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -c "ANALYZE market_data_ohlcv;"
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -c "ANALYZE feature_vectors;"
```

Manual compression, only past the policy's 30 days (the nightly derivation writes recent chunks):

```sql
SELECT compress_chunk(c, if_not_compressed => true)
FROM show_chunks('market_data_ohlcv', older_than => INTERVAL '30 days') c;
```

---

## Autovacuum tuning

`market_data_ohlcv` sets `autovacuum_vacuum_scale_factor` 0.05 and
`autovacuum_analyze_scale_factor` 0.02 (`pg_class.reloptions`, 2026-12-12); `feature_vectors` and
`ohlcv_raw` use the defaults on the parent table.

---

## Scheduled Maintenance Summary

| Cadence | Task | Who |
|---------|------|-----|
| Continuous | Chunk compression, retention (no continuous aggregates exist) | TimescaleDB jobs (automated) |
| Weekly | Slow query review + pg_stat_statements_reset | Manual (Friday/Sunday) |
| Weekly | Vacuum health check | Manual — act if dead_pct > 10% |
| Weekly | Index scan count check | Manual — flag zero-scan indexes |
| Monthly | Chunk/storage audit | Manual |
| After large loads | ANALYZE + manual compress old chunks | Manual |

---

## Quick Reference: DB Shell

```bash
# Direct psql (always include password and host)
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent

# Via Docker
docker exec timescaledb psql -U postgres -d indicagent
```

> **Gotcha:** Plain `psql -U postgres` fails — password and host are required.

Table owners are listed in `docs/foundation/canonical-truth-registry.md`.

---
objective: O3
status: pending
priority: P3
filed: 2026-12-03
source: lead indicagent-e2 ruling 2026-12-03 (site load-speed lane, wip/site-load-speed)
claimable: false
---

# integrity_monitor: an index for the newest result per check

## What

The Data page's integrity section (`src/api/routes/data.py`, `_INTEGRITY_SQL`) first takes `max(evaluated_at)` per (monitor_type, metric_name), then each subject's newest result inside a window of that. `integrity_monitor` is a hypertable of about 3.9 million rows in three uncompressed chunks, and its indexes are (evaluated_at DESC), (monitor_type, evaluated_at), the idempotency unique index (monitor_type, training_window_end, metric_name, subject, evaluated_at) and the primary key. None serves a per-metric maximum, so the planner reads every row: `EXPLAIN` (no ANALYZE, 2026-12-03) of the `latest` CTE joined back to the table shows a Gather over four workers, a Parallel Append of seq scans on all three chunks (about 934,000, 98,000 and 121 rows estimated per scan node) and a total cost of about 202,000. One timed cold request of `/api/data/summary` took 10.5 s on 2026-12-03 (3 ms warm).

The site load-speed change (wip/site-load-speed) already stops the scan running at every 60 s expiry: the integrity section has its own cache at the 900 s passport interval and an expired value is served while one refresh runs. The scan still runs once per interval, in parallel, on the shared database, which matters while a heavy job holds the slot.

## Fix

- One migration: `CREATE INDEX integrity_monitor_metric_time_idx ON integrity_monitor (monitor_type, metric_name, evaluated_at DESC)`. It is a shared hypertable, so build it in a planned window and not while the corpus stage or a counted run reads the database; a chunk index build blocks writers of that chunk for its duration (a few seconds at this size).
- Re-measure with `EXPLAIN` (no ANALYZE) first: the `latest` CTE should become an index-only loose scan per pair (a recursive CTE over the pairs, 22 of them at a 0.5 percent sample) or at least an index scan per pair; if the planner still scans, rewrite `latest` as a lateral `max` per pair taken from a distinct list of pairs.
- Keep the semantics: a check that last ran weeks ago still shows its last run, and each subject counts once at its newest result inside `ui.dashboard.integrity_window_hours` of the check's own newest row.
- Tests: the route test that pins the query text (`tests/unit/api/test_data_route.py`) follows any rewrite; the index goes through the compressed-hypertable migration rules only if the chunks are compressed by then (they are not today).

## Done when

The cold `/api/data/summary` integrity section answers in well under a second on `EXPLAIN` cost and one timed request, the index is applied live and committed in the same commit, and the PRIORITIES row is removed.

## Not before

After the corpus stage and the counted sweep end (the heavy slot includes database reads); claimable stays false until then.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-03, P3, not claimable until the sweep ends (lead indicagent-e2 ruling, from the site load-speed lane): the Data page's integrity query scans all of `integrity_monitor` (about 3.9 million rows, no index serves the per-check maximum; EXPLAIN cost about 202,000, one cold request 10.5 s); an index on (monitor_type, metric_name, evaluated_at DESC) in a planned window after the stage.

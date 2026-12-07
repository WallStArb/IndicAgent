-- 662: the ridge_multi book run's memory floor (todo 442, plan 2 T10; docs/plans/2026-12-07-442-plan2-counted-run.md).
--
-- infra.run_guarded.mem_floor_gib.book_run: the memory in GiB the launcher (scripts/ops/ic_sweep_launch.sh mode book-run,
-- plan 2 T13) guarantees a ridge_multi book run; it hands the value to run_book as RunContext.mem_floor_gib, and the
-- run refuses when its estimated S7/S8 peak (member_store.book_run_peak_bytes) exceeds it or MemAvailable. Seeded at
-- 24: the estimate at full size (n 5,530, m 12,857, K 240, a 21-row block) is about 10 GiB (prefix moments 2.6 GB,
-- the walker's ring and block 3.7 GB, eight [n, m] float64 planes 4.6 GB), plus the power replicates and headroom;
-- [initial_estimate], replaced by the T13 smoke's measured peak RSS plus 10 percent, never below it.
-- Read only by the launcher: no unit identity, corpus apr_hash, recipe or spec hash moves. Idempotent; no table is
-- rewritten, so no VACUUM is owed.
-- Reverse: DELETE the rows of this key from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.run_guarded.mem_floor_gib.book_run', 'int', '24', 8, 512,
 '[initial_estimate] Memory in GiB the launcher guarantees a ridge_multi book run (todo 442, plan 2 T10, T13); run_book refuses when its estimated S7/S8 peak exceeds it or MemAvailable. Seeded from the full-size estimate (about 10 GiB) plus the power replicates and headroom; set it from the T13 smoke''s measured peak RSS plus 10 percent, never below it. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.run_guarded.mem_floor_gib.book_run', '24', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_662',
       'Initial value for the ridge_multi book run memory floor [initial_estimate]'
  FROM config_state
 WHERE config_key = 'infra.run_guarded.mem_floor_gib.book_run'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_662');

COMMIT;

-- 665: the counted ridge_multi book run's free-disk floor (todo 442; docs/plans/2026-12-07-442-plan2-counted-run.md,
-- T10, T13; group B review nit N4).
--
-- infra.run_guarded.disk_floor_gib.book_run: the free space in GiB the launcher (scripts/ops/ic_sweep_launch.sh mode
-- book-run) requires on the filesystem of the run's member store directory before it starts the run, so a short disk
-- refuses before the ledger instead of failing a counted run part way. The run's estimator (T10,
-- member_store.book_run_peak_bytes) is a memory estimate and gives no disk figure, so the floor is an APR key. Seeded
-- at 200 from a code read of the store's peak at full shape (n 5,530, m 12,857, K 240): about 190 GB, the K float32
-- member planes (83 GB) and the row slab they are transposed into (83 GB) on disk together before finish deletes the
-- planes, plus the power mask (21 GB); about 177 GiB, plus headroom. [initial_estimate], derived, not measured; set it
-- from the counted run's measured peak store size plus 10 percent, never below it. Read only by the launcher: no unit
-- identity, corpus apr_hash, recipe or spec hash moves. Idempotent; no table is rewritten, so no VACUUM is owed.
-- Reverse: DELETE the rows of this key from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.run_guarded.disk_floor_gib.book_run', 'int', '200', 8, 512,
 '[initial_estimate] Free disk in GiB the launcher requires under a ridge_multi book run''s member store directory before the run starts (todo 442, plan 2 T13). Seeded from a code read of the store''s full-shape peak (member planes and row slab together plus the power mask, about 190 GB) plus headroom; set it from the counted run''s measured peak store size plus 10 percent, never below it. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('infra.run_guarded.disk_floor_gib.book_run', '200', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_665',
       'Initial value for the plan 2 book run free-disk floor [initial_estimate]'
  FROM config_state
 WHERE config_key = 'infra.run_guarded.disk_floor_gib.book_run'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_665');

COMMIT;

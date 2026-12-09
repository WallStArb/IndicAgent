-- 661: the E17 certificate battery's launcher keys (todo 442; scripts/ops/ic_sweep_launch.sh mode e17-battery).
--
-- infra.e17_battery.workers: pool size of scripts/research/e17_null_battery.py under the guarded launcher. Seeded at 8
-- (each worker is one single-BLAS-thread simulation; the 4-worker cap of migration 630 is the StepM battery's, a lighter
-- job); [initial_estimate], raise it only from a measured DIMM temperature and peak RSS.
-- infra.run_guarded.mem_floor_gib.e17_battery: smallest MemAvailable in GiB at which the launcher starts the battery.
-- Seeded at 48: the 5.0 GB peak RSS the Task 5 smoke measured for ONE cfr_hostile_n600 simulation, times 8 workers,
-- plus the parent's pooled results and headroom; [initial_estimate], replaced by the smoke's measured peak under 8
-- concurrent workers (docs/plans/2026-12-06-442-task5-drafts.md, smoke 3) plus 10 percent, never below it.
-- Read only by the launcher: no unit identity, corpus apr_hash or spec hash moves. Idempotent; no table is rewritten,
-- so no VACUUM is owed.
-- Reverse: DELETE the rows of these two keys from config_history, config_state and config_schema, and remove the
-- e17-battery mode from the launcher.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.e17_battery.workers', 'int', '8', 1, 24,
 '[initial_estimate] Worker processes of the E17 certificate battery (scripts/research/e17_null_battery.py) under scripts/ops/ic_sweep_launch.sh mode e17-battery (todo 442). Each worker is one single-BLAS-thread simulation; the launcher appends it last so a caller''s --workers cannot override it. Raise only from a measured DIMM temperature and peak RSS. Not a learning target.'),
('infra.run_guarded.mem_floor_gib.e17_battery', 'int', '48', 8, 512,
 '[initial_estimate] Smallest MemAvailable in GiB at which scripts/ops/ic_sweep_launch.sh starts the E17 certificate battery (todo 442). Seeded from the 5.0 GB peak of one cfr_hostile_n600 simulation times the 8 workers plus headroom; set it from the smoke that runs cfr_hostile_n600 with 8 workers (peak RSS plus 10 percent), never below it. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.e17_battery.workers', '8', 1),
    ('infra.run_guarded.mem_floor_gib.e17_battery', '48', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_661',
       'Initial value for the E17 certificate battery launcher key [initial_estimate]'
  FROM config_state
 WHERE config_key IN ('infra.e17_battery.workers', 'infra.run_guarded.mem_floor_gib.e17_battery')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_661');

COMMIT;

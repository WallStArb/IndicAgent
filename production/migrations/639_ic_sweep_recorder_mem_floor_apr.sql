-- 639: the IC sweep recorder's own MemAvailable floor (todo 719, scripts/ops/ic_sweep_launch.sh floor_key_for_mode).
--
-- Until now one key, infra.run_guarded.mem_floor_gib.ic_sweep (migration 626), gated every launcher mode. The recorder's
-- dry-run and record modes build the same 1d panels as the IC measure, whose run 903dd334 peaked at 32.4 GiB RSS by the
-- 2 s sampler and 34,270 MiB (33.5 GiB) by the launcher's process-group peak_rss_mb (2026-11-30; todo 471), while the
-- StepM check and battery modes need about 2 GB. One value cannot serve both: 24 has no measured basis for the
-- recorder (dry run A never completed), and 34 would refuse the StepM modes during the nightly derivations. The recorder modes now read this key, seeded at 34, the IC
-- measure's floor by the todo 471 ruling (the sampler's 32.4 GiB plus about 5 percent; about 1.6 percent over the
-- launcher's 33.5 GiB process-group peak); the StepM modes keep the 626 key. Read only by the
-- launcher: no unit identity, corpus apr_hash (a fixed list of pinned keys) or spec hash moves. Idempotent; no table is
-- rewritten, so no VACUUM is owed.
-- Reverse: DELETE the three rows of this key from config_history, config_state and config_schema, and point the
-- launcher's recorder modes back at the 626 key.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.run_guarded.mem_floor_gib.ic_sweep_recorder', 'int', '34', 8, 512,
 '[rca_analysis] Smallest MemAvailable in GiB at which scripts/ops/ic_sweep_launch.sh starts a sweep recorder dry run or recorded block (todo 719). The recorder builds the IC measure''s 1d panels, so it is seeded at the IC measure floor (34, the todo 471 ruling: the 903dd334 peak of 32.4 GiB by the 2 s sampler plus about 5 percent; the launcher''s process-group peak was 34,270 MiB, 33.5 GiB); set it from the recorder''s own measured peak_rss_mb once a full dry run completes, never below it. The StepM check and battery modes read infra.run_guarded.mem_floor_gib.ic_sweep instead. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.run_guarded.mem_floor_gib.ic_sweep_recorder', '34', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_639',
       'Initial value for the IC sweep recorder memory floor: the IC measure floor, the same 1d panels [rca_analysis]'
  FROM config_state
 WHERE config_key = 'infra.run_guarded.mem_floor_gib.ic_sweep_recorder'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_639');

COMMIT;

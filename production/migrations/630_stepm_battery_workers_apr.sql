-- 630: the worker count of the guarded StepM null battery (scripts/ops/ic_sweep_launch.sh battery, todo 698).
--
-- The battery (scripts/research/stepm_null_battery.py) last ran at 16 workers (2026-11-22, 8.1 h); on 2026-11-23 a
-- 16-worker battery block drove the SODIMMs to 117 C and corrupted memory, and every heavy run has run at 4 workers
-- since (docs/operations/guarded-run-runbook.md). The launcher reads this key and appends it as the job's last
-- --workers, so a caller cannot raise it on the command line. Seeded 4; raise it only after a measured run holds both
-- DIMMs under the watchdog's CONT temperature, through ConfigService with a changed_by and reason. Read only by the
-- launcher: no unit identity, corpus apr_hash or spec hash moves, and the battery record does not carry it (the
-- simulation seeds are by position, so the worker count cannot change a result). Idempotent; no table is rewritten,
-- so no VACUUM is owed. Reverse: DELETE the three rows of this key from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.stepm_battery.workers', 'int', '4', 1, 24,
 '[rca_analysis] Worker processes of the StepM null battery run by scripts/ops/ic_sweep_launch.sh battery (todo 698). Seeded at the 4-worker thermal limit set after the 2026-11-23 DIMM overheating; the bounds 1 to 24 (the host''s threads) are mirrored in the launcher''s battery_workers_judge. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.stepm_battery.workers', '4', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_630',
       'Initial value for the guarded StepM battery worker count [rca_analysis]'
  FROM config_state
 WHERE config_key = 'infra.stepm_battery.workers'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_630');

COMMIT;

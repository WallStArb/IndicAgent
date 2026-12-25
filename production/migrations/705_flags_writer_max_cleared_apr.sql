-- 705: the instrument flags writer's limit on names that lose a flag in one run (todo 650).
-- Reverse: DELETE the key from config_state and config_schema.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('threshold.universe_flags.max_cleared_names', 'int', '75', 0, NULL,
 'The flags writer refuses a run in which more names than this lose a flag: a build that is too small but matches its own count would clear every other name. Month-end tier exits since 2021 are at most 43 [initial_estimate] (todo 650). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('threshold.universe_flags.max_cleared_names', '75', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_705',
       'Initial value of the flags writer clear limit (todo 650)'
  FROM config_state
 WHERE config_key = 'threshold.universe_flags.max_cleared_names'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_705');

COMMIT;

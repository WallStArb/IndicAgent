-- 708: the month-end guard's limit on names excused for an unresolved load (todo 650 F3).
-- Apply before the next month-end build. Reverse: DELETE the key from config_state and
-- config_schema.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('threshold.universe_membership.max_excused_unresolved', 'int', '60', 0, NULL,
 'The universe writer refuses a month-end after the archive list date in which more candidates than this are excused for an unresolved load (they enter on bars up to their last vouched day). 60 is about 1% of 6,013 members at 2026-10-30, where about 48 names were unlisted or in doubt [initial_estimate] (todo 650). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('threshold.universe_membership.max_excused_unresolved', '60', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_708',
       'Initial value of the month-end excused-name limit (todo 650 F3)'
  FROM config_state
 WHERE config_key = 'threshold.universe_membership.max_excused_unresolved'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_708');

COMMIT;

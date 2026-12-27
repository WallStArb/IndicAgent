-- 712: the month-end guard's limit on names excused for a split doubt (todo 650, lead ruling
-- 2026-12-27). Apply before the next month-end build. Reverse: DELETE the key from config_state
-- and config_schema.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('threshold.universe_membership.max_excused_split_doubt', 'int', '0', 0, NULL,
 'The universe writer refuses a month-end after the archive list date in which more candidates than this are excused for a split doubt (they enter on bars up to their last derived day). Zero excuses none, as before the split-doubt hold existed; raising it loosens this guard and needs a ledger entry with the owner confirmation. Measured 2026-12-27: 18 capture-set names stay held for an unrecorded split after the reviewed split rows (todo 650). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('threshold.universe_membership.max_excused_split_doubt', '0', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_712',
       'Initial value of the month-end split-doubt excused limit (todo 650)'
  FROM config_state
 WHERE config_key = 'threshold.universe_membership.max_excused_split_doubt'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_712');

COMMIT;

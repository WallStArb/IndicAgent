-- 685: APR key of the lag IC term structure record (184-11, B4): the fewest admissible session shifts
-- for which a member's or book's joint band is recorded; fewer records the curve with no band.
-- A record-only disclosure: nothing reads it. Not a learning target. Applies at landing of 184-11.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('alpha.research.term_structure.min_band_shifts', 'int', '20', 2, 1000,
 'Fewest admissible session shifts for which the lag IC term structure records its joint band [initial_estimate] (184-11). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('alpha.research.term_structure.min_band_shifts', '20', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_685',
       'Initial value for the lag IC term structure band floor (184-11)'
  FROM config_state
 WHERE config_key = 'alpha.research.term_structure.min_band_shifts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_685');

COMMIT;

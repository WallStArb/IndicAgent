-- Migration 684: APR key for the ALFRED release-before-observation tolerance (todo 482)
--
-- ALFRED holds some values under a vintage dated before the observation day (NASDAQCOM and
-- NASDAQ100, first seen on 2014-11-07 under vintage 2014-11-06; NASDAQCOM 2019-03-22 under
-- vintage 2019-03-19, a gap of 3): a vendor date shift. The fetch
-- clamps a release earlier than its observation by at most this many days to the observation day
-- (available_at is then the end of that day: errs late) and counts the clamps; a larger gap fails
-- the series. Seeds the key and its config_schema row only; no observation row is touched and
-- migration 683 is unchanged. Idempotent: a rerun inserts nothing.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
(
    'infra.economic_series.release_before_observation_tolerance_days',
    'int', '3', 0, 7,
    '[initial_estimate] Largest number of days an ALFRED release date may precede its observation '
    'date before the series fails: a release inside it is clamped to the observation day (the '
    'value is available from the end of that day, never earlier) and counted in the run log; 0 '
    'refuses any such release. Measured 2026-12-16: the vendor shifts by one day, and by three '
    '(a weekend plus a day) for NASDAQCOM 2019-03-22. Not an ML learning target.'
)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
SELECT config_key, default_value, 1 FROM config_schema
WHERE config_key = 'infra.economic_series.release_before_observation_tolerance_days'
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, 1, s.default_value, 'migration_684',
       'Initial value (todo 482): clamp a release dated before its observation'
FROM config_schema s
WHERE s.config_key = 'infra.economic_series.release_before_observation_tolerance_days'
  AND NOT EXISTS (
    SELECT 1 FROM config_history h
    WHERE h.config_key = s.config_key AND h.changed_by = 'migration_684'
);

COMMIT;

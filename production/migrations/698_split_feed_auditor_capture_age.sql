-- Migration 698: the split feed auditor reads the Massive split capture (todo 649).
--
-- A capture older than this fails the job, so a missing capture never reads as "no splits".
-- Retires infra.split_feed_auditor.lookback_days (every split since the earliest ex-date is
-- judged until a row exists) and factor_rel_tol (the gap script's rule matches the factor
-- exactly). config_history keeps their record.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES (
    'infra.split_feed_auditor.max_capture_age_days', 'int', '3', 0, 60,
    '[initial_estimate] Days old the newest Massive split capture may be before the split feed '
    'auditor fails. Not an ML learning target.'
)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
SELECT config_key, default_value, 1
FROM config_schema
WHERE config_key = 'infra.split_feed_auditor.max_capture_age_days'
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), c.config_key, 1, c.config_value, 'migration_698',
       'Capture age limit for the split feed auditor (todo 649)'
FROM config_state c
WHERE c.config_key = 'infra.split_feed_auditor.max_capture_age_days'
  AND NOT EXISTS (
    SELECT 1 FROM config_history h
    WHERE h.config_key = c.config_key AND h.changed_by = 'migration_698'
);

DELETE FROM config_state WHERE config_key IN ('infra.split_feed_auditor.lookback_days', 'infra.split_feed_auditor.factor_rel_tol');

DELETE FROM config_schema WHERE config_key IN ('infra.split_feed_auditor.lookback_days', 'infra.split_feed_auditor.factor_rel_tol');

COMMIT;

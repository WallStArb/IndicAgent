-- 629: APR keys of the report-only ServiceAuditor (todo 693): its cycle period and the consecutive
-- over-threshold lag checks before a degraded event. Both were constants in services/service_auditor.py
-- (migrate as you go). Read through BaseDaemon.get_config; no table is rewritten, so no VACUUM is owed.
-- Reverse: DELETE the rows of these two keys from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.service_auditor.check_interval_seconds', 'int', '30', 10, 600,
 '[initial_estimate] Seconds between ServiceAuditor cycles (one systemctl list-units and one batched systemctl show). ServiceDown holds for 1 m, so the period stays well under it. Not a learning target.'),
('infra.service_auditor.degraded_checks', 'int', '2', 1, 20,
 '[initial_estimate] Consecutive cycles with consumer lag above the unit''s alert.lag.* threshold before ServiceAuditor writes a degraded event. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.service_auditor.check_interval_seconds', '30', 1),
    ('infra.service_auditor.degraded_checks', '2', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_629',
       'Seed for the report-only ServiceAuditor (todo 693) [initial_estimate]'
  FROM config_state
 WHERE config_key IN ('infra.service_auditor.check_interval_seconds',
                      'infra.service_auditor.degraded_checks')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_629');

COMMIT;

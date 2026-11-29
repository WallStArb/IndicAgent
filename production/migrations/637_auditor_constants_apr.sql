-- Migration 637: the bar and service auditors' remaining constants become APR keys (todo 614 row 12).
--
-- services/bar_auditor.py: the audit period (300 s), the per-session completeness gate (0.97 of
-- the session's achievable bars), the sessions looked back per audit (3), the gap-request retry
-- backoffs ([300, 1800] s, the last repeating) and the requests per gap before the DLQ (3).
-- services/service_auditor.py: the Prometheus query endpoint and its timeout (5 s), and the systemctl
-- call timeout (20 s).
-- Values equal the constants they replace, so behaviour is unchanged. Both daemons read them through
-- BaseDaemon.get_config (the service auditor's prefix filter already admits
-- infra.service_auditor.*). Both units are disabled and inactive today.
--
-- Seeded schema, history and state in one transaction (the migration 632 guard). No table is
-- rewritten, so no VACUUM is owed. Rerun: every INSERT is guarded by NOT EXISTS / ON CONFLICT.
-- Reverse: a retirement migration (633: delete state and schema, keep history).

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.bar_auditor.audit_interval_seconds', 'int', '300', 30, 86400,
 '[initial_estimate] Seconds between BarAuditor audits (one startup audit, then this period). Was _AUDIT_INTERVAL. Not a learning target.'),
('threshold.bar_auditor.completeness_gate', 'float', '0.97', 0.5, 1.0,
 '[initial_estimate] A session window is complete when its stored bars reach this share of the session''s achievable bars (session.max_achievable_pct() times this). Was _COMPLETENESS_GATE. Not a learning target.'),
('infra.bar_auditor.lookback_days', 'int', '3', 1, 30,
 '[initial_estimate] Calendar days before today (UTC) whose sessions BarAuditor checks per audit. Was _DEFAULT_LOOKBACK_DAYS. Not a learning target.'),
('infra.bar_auditor.retry_backoff_seconds', 'json', '[300, 1800]', NULL, NULL,
 '[initial_estimate] JSON list: after the N-th gap request for a gap, wait the N-th listed seconds before the next (the last entry repeats). Was _RETRY_BACKOFFS_SECS. Not a learning target.'),
('infra.bar_auditor.max_gap_retries', 'int', '3', 1, 20,
 '[initial_estimate] Gap requests per gap before BarAuditor sends it to the gap-fill DLQ. Was MAX_GAP_RETRIES. Not a learning target.'),
('infra.service_auditor.prometheus_query_url', 'str', 'http://localhost:9090/api/v1/query', NULL, NULL,
 '[conventional] Prometheus instant-query endpoint ServiceAuditor reads consumer lag from. Was _PROMETHEUS_URL. Not a learning target.'),
('infra.service_auditor.prometheus_timeout_seconds', 'int', '5', 1, 60,
 '[initial_estimate] Seconds ServiceAuditor waits for one Prometheus lag query before the cycle fails it. Was a literal in _query_prometheus. Not a learning target.'),
('infra.service_auditor.subprocess_timeout_seconds', 'int', '20', 1, 120,
 '[initial_estimate] Seconds a systemctl or D-Bus call may take before ServiceAuditor kills it and fails the read, so a hung call never wedges the loop. Was _SUBPROCESS_TIMEOUT_S. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), v.config_key, 1, v.config_value, 'migration_637', 'seed (todo 614 row 12)'
FROM (VALUES
    ('infra.bar_auditor.audit_interval_seconds', '300'),
    ('threshold.bar_auditor.completeness_gate', '0.97'),
    ('infra.bar_auditor.lookback_days', '3'),
    ('infra.bar_auditor.retry_backoff_seconds', '[300,1800]'),
    ('infra.bar_auditor.max_gap_retries', '3'),
    ('infra.service_auditor.prometheus_query_url', 'http://localhost:9090/api/v1/query'),
    ('infra.service_auditor.prometheus_timeout_seconds', '5'),
    ('infra.service_auditor.subprocess_timeout_seconds', '20')
) AS v(config_key, config_value)
WHERE NOT EXISTS (SELECT 1 FROM config_history h WHERE h.config_key = v.config_key);

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.bar_auditor.audit_interval_seconds', '300', 1),
    ('threshold.bar_auditor.completeness_gate', '0.97', 1),
    ('infra.bar_auditor.lookback_days', '3', 1),
    ('infra.bar_auditor.retry_backoff_seconds', '[300,1800]', 1),
    ('infra.bar_auditor.max_gap_retries', '3', 1),
    ('infra.service_auditor.prometheus_query_url', 'http://localhost:9090/api/v1/query', 1),
    ('infra.service_auditor.prometheus_timeout_seconds', '5', 1),
    ('infra.service_auditor.subprocess_timeout_seconds', '20', 1)
ON CONFLICT (config_key) DO NOTHING;

COMMIT;

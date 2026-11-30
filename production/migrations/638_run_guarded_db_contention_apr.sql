-- 638: the heavy-slot guard's database contention probe (todo 706, scripts/ops/db_contention.py).
--
-- The guarded launchers refuse a start while another session's query has been active in Postgres longer than
-- min_query_age_s and more such backends are foreign than max_foreign_backends allows; the watchdog of a running
-- guarded job logs a warning line when the probe trips. Read only by the probe: no unit identity or apr_hash
-- moves. Idempotent; no table is rewritten, so no VACUUM clause is owed.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.run_guarded.db_contention.min_query_age_s', 'int', '600', 60, 86400,
 '[rca_analysis] Age in seconds above which another session''s active query counts against a heavy-job launch (todo 706). The 2026-11-29 miss: a read-only replay''s canonical_bar_lineage reads ran for hours beside IC sweep dry run A. Short queries (a psql check, a nightly lookup) stay well under 10 minutes. Not an ML learning target.'),
('infra.run_guarded.db_contention.max_foreign_backends', 'int', '0', 0, 64,
 '[rca_analysis] How many foreign client backends active longer than infra.run_guarded.db_contention.min_query_age_s a heavy-job launch tolerates (todo 706). 0: any one refuses, as the heavy slot is one job at a time. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.run_guarded.db_contention.min_query_age_s', '600', 1),
    ('infra.run_guarded.db_contention.max_foreign_backends', '0', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_638',
       'Initial value for the heavy-slot database contention probe [rca_analysis]'
  FROM config_state
 WHERE config_key IN ('infra.run_guarded.db_contention.min_query_age_s',
                      'infra.run_guarded.db_contention.max_foreign_backends')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_638');

COMMIT;

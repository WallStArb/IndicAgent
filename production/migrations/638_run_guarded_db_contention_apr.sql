-- 638: the heavy-slot guard's database contention probe (todo 706, scripts/ops/db_contention.py).
--
-- The guarded launchers refuse a start while another session's backend is busy in Postgres (active in at least
-- busy_share of window_s one-second samples, session older than min_session_age_s) and more such backends are foreign
-- than max_foreign_backends allows; the watchdog of a running guarded job logs a warning line when the probe trips.
-- Read only by the probe: no unit identity or apr_hash moves. Idempotent; no table is rewritten, so no VACUUM clause
-- is owed.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.run_guarded.db_contention.min_session_age_s', 'int', '600', 60, 86400,
 '[rca_analysis] A client backend counts against a heavy-job launch only if its session is older than this many seconds (todo 706): a job that has held the database for 10 minutes, not a passing connection. The 2026-11-29 miss: a read-only replay held two sessions for hours beside IC sweep dry run A. Not an ML learning target.'),
('infra.run_guarded.db_contention.window_s', 'int', '10', 2, 60,
 '[initial_estimate] Seconds of one-per-second pg_stat_activity samples the heavy-slot probe takes (todo 706). The launch preflight waits this long; the 90 s probe timeout in guarded_run_common.sh bounds the maximum. Not an ML learning target.'),
('infra.run_guarded.db_contention.busy_share', 'float', '0.8', 0.1, 1.0,
 '[initial_estimate] Share of the samples in which a backend must be active to count as busy (todo 706). Uncalibrated: a long query is active in every sample, but the share of a chunked reader (the 2026-11-29 replay issued 7,652 reads in one report, with Python between them) is unmeasured. The contention watcher logs every candidate''s share on each probe; the 2026-12-27 retro calibrates this value from that log. Not an ML learning target.'),
('infra.run_guarded.db_contention.max_foreign_backends', 'int', '0', 0, 64,
 '[rca_analysis] How many busy foreign client backends a heavy-job launch tolerates (todo 706). 0: any one refuses, as the heavy slot is one job at a time. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.run_guarded.db_contention.min_session_age_s', '600', 1),
    ('infra.run_guarded.db_contention.window_s', '10', 1),
    ('infra.run_guarded.db_contention.busy_share', '0.8', 1),
    ('infra.run_guarded.db_contention.max_foreign_backends', '0', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_638',
       'Initial value for the heavy-slot database contention probe'
  FROM config_state
 WHERE config_key LIKE 'infra.run_guarded.db_contention.%'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_638');

COMMIT;

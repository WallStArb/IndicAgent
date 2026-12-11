-- 671: worker processes of the intraday verdict loop of the D7 audit (todo 702 follow-up, audit runtime plan 2026-12-11).
--
-- infra.bar_integrity.intraday_workers: the number of ProcessPoolExecutor workers that judge the intraday names in
-- services/bar_reconciliation_audit.py (_verdict_report_intraday). Each worker reads on its own connection and returns
-- verdicts; every write stays in the main process, and the facts merge in the names' order, so the verdicts equal the
-- serial loop's. 1 is the serial loop. Seeded at 4, the host's heavy-job worker cap (DIMM thermal rule);
-- [initial_estimate], raise it only from a measured DIMM temperature and Postgres read contention. Read only by the
-- audit at start: no unit identity, corpus apr_hash or spec hash moves. Idempotent; no table is rewritten, so no
-- VACUUM is owed.
-- Reverse: DELETE the key's rows from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.bar_integrity.intraday_workers', 'int', '4', 1, 8,
 '[initial_estimate] Worker processes judging the intraday names of the D7 bar integrity audit (services/bar_reconciliation_audit.py). Each reads on its own connection; all writes stay in the main process and the verdicts equal the serial loop''s. 1 runs the serial loop. Raise only from a measured DIMM temperature and Postgres read contention. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.bar_integrity.intraday_workers', '4', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_671',
       'Initial value for the intraday verdict loop workers [initial_estimate]'
  FROM config_state
 WHERE config_key = 'infra.bar_integrity.intraday_workers'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_671');

COMMIT;

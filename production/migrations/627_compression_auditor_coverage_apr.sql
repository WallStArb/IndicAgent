-- 627: APR keys of the CompressionAuditor coverage check (todo 694): the size floor in MiB, and
-- exempt_tables, a JSON object {plain table: reason} (hypertables cannot be exempted), seeded empty.
-- Read only by services/compression_auditor.py; no table is rewritten, so no VACUUM is owed.
-- Reverse: DELETE the rows of these two keys from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.compression_auditor.uncompressed_min_mb', 'int', '256', 16, 65536,
 '[initial_estimate] Size floor in MiB for the CompressionAuditor coverage check: a hypertable''s closed uncompressed chunks with no compression policy, or a plain public table, at or above it are reported. 256 MiB keeps small catalog and log tables out while catching every table that matters for disk. Not a learning target.'),
('infra.compression_auditor.exempt_tables', 'json', '{}', NULL, NULL,
 '[user_preference] JSON object {table: reason} of plain (non-hypertable) tables the CompressionAuditor coverage check does not report, each with the written reason it stays plain (todo 694); hypertables cannot be exempted. Seeded empty. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.compression_auditor.uncompressed_min_mb', '256', 1),
    ('infra.compression_auditor.exempt_tables', '{}', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_627',
       'Seed for the CompressionAuditor coverage check (todo 694)'
  FROM config_state
 WHERE config_key IN ('infra.compression_auditor.uncompressed_min_mb',
                      'infra.compression_auditor.exempt_tables')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_627');

COMMIT;

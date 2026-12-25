-- 704: how old the Massive active-ticker and split lists may be before a bar load refuses (todo 650).
--
-- infra.massive_reference.max_capture_age_days (reader: scripts/ops/bars/ops_massive_identity_check.py,
-- which every recorded load runs first). UTC days between the fetch of the newest capture and the
-- load. The lists are captured daily at 11:00 UTC and the nightly loads at 12:00 UTC, so 1 lets one
-- capture fail before loads stop. The reader's default is the same 1. Not an ML learning target.
-- Reverse: delete the key from config_state and config_schema; config_history keeps its record.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    (
        'infra.massive_reference.max_capture_age_days', 'int', '1',
        0, 30,
        '[initial_estimate] UTC days old the newest Massive tickers_active or splits capture may be before a Massive bar load is refused. Captured daily, so 1 lets one capture fail. A stale listing hides a reassigned ticker and a stale split list hides a false step. Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version) VALUES
    ('infra.massive_reference.max_capture_age_days', '1', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT now(), 'infra.massive_reference.max_capture_age_days', 1, '1', 'migration_704',
       'seed: age limit of the Massive lists a bar load depends on (todo 650)'
WHERE NOT EXISTS (
    SELECT 1 FROM config_history h
    WHERE h.config_key = 'infra.massive_reference.max_capture_age_days'
      AND h.changed_by = 'migration_704'
);

COMMIT;

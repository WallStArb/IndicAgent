-- Migration 701: when the Data page drops an integrity check nothing writes any more (todo 650).
--
-- ui.dashboard.integrity_retired_days (reader: src/api/routes/data.py): each check shows its last
-- run however old that is, so a deleted check that last failed would show failing for ever. A check
-- whose newest row is more than this many days older than the newest row of its own monitor is
-- dropped from the page; its rows stay in integrity_monitor. Measured against the monitor, not the
-- clock: a monitor that stopped altogether keeps its last run on the page. The audits run nightly,
-- so 7 days outlasts a week of a check failing to run. Not an ML learning target.
-- The reader's default is the same 7, so the page behaves alike before this is applied.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    (
        'ui.dashboard.integrity_retired_days',
        'int',
        '7',
        1, NULL,
        '[initial_estimate] Days an integrity check''s newest row may trail the newest row of its own monitor before the Data page treats the check as retired and drops it. The audits run nightly, so 7 days outlasts a week of missed runs. Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version) VALUES
    ('ui.dashboard.integrity_retired_days', '7', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT now(), 'ui.dashboard.integrity_retired_days', 1, '7', 'migration_701',
       'seed: drop integrity checks their monitor stopped writing (todo 650 review)'
WHERE NOT EXISTS (
    SELECT 1 FROM config_history h
    WHERE h.config_key = 'ui.dashboard.integrity_retired_days' AND h.changed_by = 'migration_701'
);

COMMIT;

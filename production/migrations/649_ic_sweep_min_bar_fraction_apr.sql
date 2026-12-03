-- Migration 649: the intraday IC sweep's qualifying-bar fraction (ledger, intraday sweep entry)
--
-- An intraday sweep cell's series is one value per session: the mean of the session's per-bar
-- cross-sectional rank ICs (src/intelligence/measure/session_ic.py session_mean_ic). A session has
-- a value only when at least this share of its bars (the bars on which some name traded) has a
-- finite per-bar IC; below it the session is missing, never filled. Not an ML learning target.
--
-- PRE-REGISTERED CONSTANT (lead ruling 2026-12-03): declared in the ledger before any intraday look
-- and never tuned after a result; changed only by a dated amendment. Do not change this row to chase
-- a result.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    ('alpha.ic_sweep.min_bar_fraction', 'float', '0.2', '0.01', '1.0',
     '[conventional] Share of a session''s bars that must have a finite per-bar rank IC for the intraday sweep to give the session a value (one fifth). PRE-REGISTERED constant, declared in the methodology ledger before any intraday look; not tunable after results; a change needs a dated ledger amendment. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version) VALUES
    ('alpha.ic_sweep.min_bar_fraction', '0.2', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason) VALUES
    (NOW(), 'alpha.ic_sweep.min_bar_fraction', 1, '0.2', 'migration_649', 'Initial value [conventional], pre-registered')
ON CONFLICT DO NOTHING;

COMMIT;

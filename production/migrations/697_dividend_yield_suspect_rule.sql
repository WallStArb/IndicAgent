-- Migration 697: the stored dividend_yield applies the panel's suspect-event rule (dividend fix step 6,
-- docs/plans/2026-12-24-dividend-data-fix.md).
--
-- Apply: with the rebuild window, before the 1d features are rebuilt. The code defaults to the same value.
-- The value is the specs' panel.total_return.suspect_yield (0.10); a spec that changes it changes this key too.
-- Guarded like the other keys whose value moves stored results (689). No column type change, so no VACUUM.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    (
        'feature.dividend_yield.suspect_yield',
        'float', '0.10', '0.0', '1.0',
        '[conventional] the research specs'' panel.total_return.suspect_yield: A dividend that only one source reports above this yield makes its date unknown in the stored dividend_yield, as the panel splits the name there. Changing it changes stored values (a rebuild of the column). Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version) VALUES
    ('feature.dividend_yield.suspect_yield', '0.10', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT now(), 'feature.dividend_yield.suspect_yield', 1, '0.10', 'migration_697',
       'seed: the panel suspect-event rule, applied to the stored yield'
WHERE NOT EXISTS (
    SELECT 1 FROM config_history h
     WHERE h.config_key = 'feature.dividend_yield.suspect_yield' AND h.changed_by = 'migration_697'
);

CREATE TEMP TABLE _guard_seed (config_key text PRIMARY KEY, group_name text NOT NULL) ON COMMIT DROP;
INSERT INTO _guard_seed (config_key, group_name) VALUES
    ('feature.dividend_yield.suspect_yield', 'feature_factory');

INSERT INTO config_guarded_key (config_key, group_name, reason)
SELECT g.config_key, g.group_name, 'read by the feature factory code path; its value moves stored or counted results (todo 812)'
  FROM _guard_seed g
  JOIN config_schema s ON s.config_key = g.config_key
ON CONFLICT (config_key) DO NOTHING;

COMMIT;

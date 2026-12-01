-- 640: two support/resistance numbers become APR keys (todo 472): the lookback of a timeframe with no entry in
-- feature.sr.lookback_by_tf (120, also the floor of the kernel's declared memory) and the cap on one pivot's
-- volume-weighted strength (2.0 times the mean volume). Both are seeded at the numbers the kernel has always used
-- (vp_sr.py _SR_DEFAULT_LOOKBACK and the literal in _finalize_cluster), so no stored value moves; they join
-- FeatureFactoryConfig, so the corpus apr_snapshot gains two fields and every unit key moves with the re-pin batch's
-- code key (one recompute, landed before --new-run). Idempotent; no table is rewritten, so no VACUUM is owed.
-- Reverse: DELETE the two keys' rows from config_history, config_state and config_schema, and restore the constants.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('feature.sr.default_lookback', 'int', '120', 10, 5000,
 '[conventional] Support/resistance lookback in bars for a timeframe with no entry in feature.sr.lookback_by_tf; also the floor of the kernel''s declared memory. Seeded at the value the kernel used before it became a key (todo 472). Changing it moves stored sr_* columns, so it needs a re-pin. Not a learning target.'),
('feature.sr.strength_cap', 'float', '2.0', 1.0, 100.0,
 '[conventional] Cap on one pivot''s volume weight in a support/resistance cluster''s strength, as a multiple of the lookback mean volume. Seeded at the value the kernel used before it became a key (todo 472). Changing it moves stored sr_* columns, so it needs a re-pin. Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('feature.sr.default_lookback', '120', 1),
    ('feature.sr.strength_cap', '2.0', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_640',
       'Initial value for a support/resistance number that was a code constant: the value the kernel used [conventional]'
  FROM config_state
 WHERE config_key IN ('feature.sr.default_lookback', 'feature.sr.strength_cap')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_640');

COMMIT;

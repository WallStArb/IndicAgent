-- Migration 656: flight_quality_trailing, the trailing-window sibling of flight_quality (todo 601, group C).
--
-- flight_quality is the TLT return minus the SPY return since the first available close of each
-- series, so its value depends on where the cross-asset builder's series starts and the research
-- member path refuses it. It stays as it is (refused, deprecated through ConceptRegistryService
-- when the owner rules it, never deleted). flight_quality_trailing is the same divergence over
-- the last feature.flight_quality.window dates: (TLT close / TLT close that many dates back - 1)
-- minus (SPY close / SPY close that many dates back - 1), NaN until that many dates precede the
-- row. Its value depends on no date before the window, so the column declares that reach.
--
-- Column: nullable real on feature_vectors (a catalog change; ADD COLUMN puts it after the
-- existing columns and the rebuild writer COPYs with an explicit column list). No chunk is
-- compressed here and no type changes, so no VACUUM clause is owed.
-- APR key: [conventional] one trading year, the length the other 252-record windows of this
-- table use. Changing it changes stored values (a rebuild of the column). Idempotent.
-- Rollback: drop the column, delete the key's state and schema rows (keep config_history).

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
    (
        'feature.flight_quality.window',
        'int', '252', 5, 2520,
        '[conventional] one trading year: Trailing window, in daily cross-asset records, of flight_quality_trailing = (TLT return) - (SPY return) over the last N dates, NaN until N dates precede the row. Unlike flight_quality it anchors to no first close, so the column has a finite reach (todo 601). Changing it changes stored feature_vectors values (a rebuild of the column). Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('feature.flight_quality.window', '252', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, s.version, s.config_value, 'migration:656',
       'seed: trailing window of flight_quality_trailing (todo 601 group C)'
  FROM config_state s
 WHERE s.config_key = 'feature.flight_quality.window'
   AND NOT EXISTS (
       SELECT 1 FROM config_history h
        WHERE h.config_key = s.config_key AND h.version = s.version
          AND h.changed_by = 'migration:656'
   );

-- Conditional: a baseline replay without the table (see migration 526) has nothing to alter.
DO $$
BEGIN
    IF to_regclass('feature_vectors') IS NOT NULL THEN
        ALTER TABLE feature_vectors
            ADD COLUMN IF NOT EXISTS flight_quality_trailing real;
    END IF;
END $$;

-- Registry row: the column enters concept_registry as a candidate (feature domain rows are
-- seeded by migration, as in 289 and 559). Promotion happens only through ConceptRegistryService
-- when a family prereg names the column.
INSERT INTO concept_registry (domain, name, description, status, enabled, added_phase, metadata)
SELECT 'feature', v.name, v.description, 'candidate', false, '601',
       jsonb_build_object('module', v.module, 'apr_namespace', 'feature.', 'todo', '601')
FROM (VALUES
    ('flight_quality_trailing', 'TLT return minus SPY return over the last feature.flight_quality.window daily records; NaN until the window exists; no first-close anchor', 'kernels/macro.py')
) AS v(name, description, module)
ON CONFLICT DO NOTHING;

COMMIT;

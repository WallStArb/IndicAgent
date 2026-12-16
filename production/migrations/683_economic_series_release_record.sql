-- Migration 683: economic series point in time from ALFRED release records (todo 482)
--
-- Adds, without touching a stored row:
--   availability_basis   release_record (ALFRED first release date), first_vintage (the release
--                        date is the series' first vintage date: not a true first print) and
--                        declared_rule (a declared publication time, the NY Fed's, not written
--                        yet) join assumed_lag and fetch
--   coverage.kind        per series: daily_level, reference_period or schedule; the writer refuses a
--                        rule-based available_at on a reference_period series
--   CVR namespaces       economic_series_source, economic_series_basis, economic_series_kind (the
--                        fixed code sets the migration check constraints and the writer both held)
--   APR                  infra.economic_series.sources loses `revision` (release records measure
--                        it) and gains `kind`; alfred_window_days and audit_tolerance are new
--
-- The FRED rows are then deleted and reloaded by the runbook
-- (docs/operations/economic-series-alfred-reload-runbook.md); this migration does not delete or
-- relabel any observation row. Guarded: the APR rewrite runs only while the first entry still has no `kind`, so a rerun changes nothing and writes no second
-- history row.

BEGIN;

ALTER TABLE economic_series_observation
    DROP CONSTRAINT IF EXISTS economic_series_observation_availability_basis_check;
ALTER TABLE economic_series_observation
    ADD CONSTRAINT economic_series_observation_availability_basis_check
    CHECK (availability_basis IN ('assumed_lag', 'fetch', 'release_record', 'first_vintage', 'declared_rule'));

ALTER TABLE economic_series_observation_coverage ADD COLUMN IF NOT EXISTS kind TEXT;
-- Every series stored so far is a daily level (FRED and NY Fed dailies, Yahoo index closes).
UPDATE economic_series_observation_coverage SET kind = 'daily_level' WHERE kind IS NULL;
ALTER TABLE economic_series_observation_coverage ALTER COLUMN kind SET NOT NULL;
ALTER TABLE economic_series_observation_coverage
    DROP CONSTRAINT IF EXISTS economic_series_observation_coverage_kind_check;
ALTER TABLE economic_series_observation_coverage
    ADD CONSTRAINT economic_series_observation_coverage_kind_check
    CHECK (kind IN ('daily_level', 'reference_period', 'schedule'));

COMMENT ON COLUMN economic_series_observation_coverage.kind IS
    'daily_level (a value per observation day, published days later), reference_period (a value '
    'about a period, published weeks later: a rule-based available_at is refused) or schedule '
    '(a published calendar of dates). Declared in APR infra.economic_series.sources (todo 482).';

-- The view's column list is unchanged; recreate nothing.

INSERT INTO controlled_vocabulary (namespace, code, label, description, sort_order) VALUES
('economic_series_source', 'fred', 'FRED', 'St. Louis Fed FRED and ALFRED', 1),
('economic_series_source', 'nyfed', 'NY Fed', 'New York Fed reference rates', 2),
('economic_series_source', 'yahoo', 'Yahoo', 'Index closes, context only, never a tradeable price', 3),
('economic_series_basis', 'release_record', 'Release record', 'The publisher''s dated first release (ALFRED)', 1),
('economic_series_basis', 'first_vintage', 'First vintage', 'Release date is the series'' first vintage date (ALFRED''s first snapshot): not a true first print, available from that date, errs late', 2),
('economic_series_basis', 'declared_rule', 'Declared rule', 'A declared publication time where no record exists', 3),
('economic_series_basis', 'assumed_lag', 'Assumed lag', 'Estimate: end of the business day an APR lag after the observation date', 4),
('economic_series_basis', 'fetch', 'Fetch', 'The fetch time of a new or changed value, an upper bound', 5),
('economic_series_kind', 'daily_level', 'Daily level', 'A value per observation day, published days later', 1),
('economic_series_kind', 'reference_period', 'Reference period', 'A value about a period, published weeks later', 2),
('economic_series_kind', 'schedule', 'Schedule', 'A published calendar of dates', 3)
ON CONFLICT (namespace, code) DO NOTHING;

-- APR: sources list rewritten (revision removed, kind added), new keys.
WITH updated AS (
    UPDATE config_state
    SET config_value = (
            SELECT jsonb_agg((e - 'revision') || '{"kind": "daily_level"}'::jsonb ORDER BY ord)
            FROM jsonb_array_elements(config_value::jsonb) WITH ORDINALITY AS t(e, ord)
        )::text,
        version = version + 1,
        updated_at = NOW()
    WHERE config_key = 'infra.economic_series.sources'
      AND (config_value::jsonb -> 0 -> 'kind') IS NULL
    RETURNING config_key, config_value, version
)
INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_683',
       'revision removed, kind added (todo 482): release records measure revision'
FROM updated;

UPDATE config_schema
SET default_value = (
        SELECT jsonb_agg((e - 'revision') || '{"kind": "daily_level"}'::jsonb ORDER BY ord)
        FROM jsonb_array_elements(default_value::jsonb) WITH ORDINALITY AS t(e, ord)
    )::text,
    description = '[initial_estimate] Series economic_series_writer.py fetches (todos 480, 482): '
        'list of {source, series_id, kind, consumer}; source is fred (series_id is the FRED id), '
        'yahoo (an index ticker, context only, never a tradeable price) or nyfed (series_id is the '
        'NY Fed rate type, expanded to one series per published field, named NYFED_<type>_<field>). '
        'kind is daily_level, reference_period or schedule (CVR economic_series_kind). Every entry '
        'names a consumer. Behavioral list, not an ML learning target.'
WHERE config_key = 'infra.economic_series.sources'
  AND (default_value::jsonb -> 0 -> 'kind') IS NULL;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
(
    'infra.economic_series.alfred_window_days',
    'int', '2000', 1, 2000,
    '[conventional] Calendar days per ALFRED release-record request. ALFRED answers at most 2,000 '
    'release dates per request and one calendar day holds at most one, so the maximum is safe by '
    'construction. Not an ML learning target.'
),
(
    'infra.economic_series.audit_tolerance',
    'float', '0.011', 0, 1,
    '[initial_estimate] Largest absolute difference, in the series'' own unit (percent), the '
    'writer''s identity audit (T10Y2Y = DGS10 - DGS2) accepts on a common day: the published '
    'values carry two decimals, so rounding alone can differ by 0.01. Reported, never repaired. '
    'Not an ML learning target.'
)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
SELECT config_key, default_value, 1 FROM config_schema
WHERE config_key IN ('infra.economic_series.alfred_window_days',
                     'infra.economic_series.audit_tolerance')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, 1, s.default_value, 'migration_683',
       'Initial value (todo 482): economic series release records and audits'
FROM config_schema s
WHERE s.config_key IN ('infra.economic_series.alfred_window_days',
                       'infra.economic_series.audit_tolerance')
  AND NOT EXISTS (
    SELECT 1 FROM config_history h
    WHERE h.config_key = s.config_key AND h.changed_by = 'migration_683'
);

COMMIT;

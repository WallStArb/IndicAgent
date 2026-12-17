-- Migration 686: known_defect coverage exceptions and the rebuild grace window (todo 754, lead 2026-12-17)
--
-- KDP (todo 783), SSB and SW (todo 624) are diagnosed, tracked data defects that kept the nightly auditor red
-- and would have hidden the next gap. Each is excepted until 2027-01-31, then fails the job again.
-- Apply only after services/regime_coverage_auditor.py with the known_defect kind is on the shared checkout:
-- the previous code refuses an unknown kind at startup. No table is rewritten, so no VACUUM.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('alpha.regime.coverage_auditor.rebuild_grace_days', 'int', '7', 1, 60,
 'Days a corpus_run may stay started and still excuse an empty feature_vectors in the regime coverage auditor [initial_estimate] (todo 754). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('alpha.regime.coverage_auditor.rebuild_grace_days', '7', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_686',
       'Initial grace window for an empty feature_vectors during a rebuild (todo 754)'
  FROM config_state
 WHERE config_key = 'alpha.regime.coverage_auditor.rebuild_grace_days'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_686');

DO $$
DECLARE
    cur jsonb;
    added jsonb := $json$[
  {"symbol": "KDP", "kind": "known_defect", "todo": "783", "expires": "2027-01-31", "reason": "A 2018-07-10 special dividend of 103.75 on a 123.66 close reads as a -1.72 price return; 9 of 9 trend segments degenerate."},
  {"symbol": "SSB", "kind": "known_defect", "todo": "624", "expires": "2027-01-31", "reason": "Reused ticker: the proven start 2004-02-05 admits a structured note's bars before 2004-03-09; 0 of 21 trend segments label."},
  {"symbol": "SW", "kind": "known_defect", "todo": "624", "expires": "2027-01-31", "reason": "Reused ticker: Alpaca bars before 2024-07-08 belong to other issuers; 0 of 9 trend segments label."}
]$json$::jsonb;
BEGIN
    SELECT config_value::jsonb INTO cur FROM config_state
     WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions'
       FOR UPDATE;
    IF EXISTS (SELECT 1 FROM config_history
                WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions'
                  AND changed_by = 'migration_686') THEN
        RETURN;
    END IF;
    IF cur IS NULL OR EXISTS (SELECT 1 FROM jsonb_array_elements(cur) e
                               WHERE e->>'symbol' IN ('KDP', 'SSB', 'SW')) THEN
        RAISE EXCEPTION 'known_exceptions is missing or already lists KDP, SSB or SW: nothing is changed';
    END IF;

    UPDATE config_state
       SET config_value = (cur || added)::text, version = version + 1, updated_at = NOW()
     WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions';

    INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
    SELECT NOW(), config_key, version, config_value, 'migration_686',
           'known_defect exceptions for KDP (783), SSB and SW (624), until 2027-01-31 (todo 754)'
      FROM config_state
     WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions';
END
$$;

COMMIT;

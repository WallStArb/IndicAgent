-- 643: hold BOW's session_coverage verdict in d2_landed and in the data gate's held names (lead record,
-- owner veto reserved; template migration 620).
--
-- BOW (Bowhead Specialty) has 631 canonical Alpaca 1d bars to 2026-11-27 and none for 2026-11-30, the
-- latest delivered session (1,512 of 1,513 names with a 2026-11-27 bar have one for 2026-11-30; BOW is the
-- only one without; the vendor answered no bar, none in ohlcv_raw). Yahoo lists 2026-11-30 as open 34.05,
-- close 34.05, volume 0 (a no-trade carry-forward) and agrees with the tape on 2026-11-27 (open 34.15,
-- close 34.05, volume 2,707,920 against Alpaca 2,707,926): a real no-trade session, cause not recorded.
-- session_coverage is 0.99842 (one of about 632) against the 0.999 minimum, and proven_start_1d is
-- empty because the last session is unanswered. BOW is a universe member (27 member months, 2024 to 2026),
-- and the pin gate reads d2_landed over the whole 1d set, so the verdict refuses the run.
--
-- 1. infra.corpus_rerun.d2_landed.held_verdicts gains {BOW, session_coverage}.
-- 2. infra.corpus_rerun.data_gate.held_names gains BOW (no proven start), same evidence class as the
--    11 names seeded by migration 610.
-- Both entries are removable once BOW trades again or a 1d answered-empty record covers 2026-11-30.
-- Idempotent (an entry already present is not added again, a second run changes nothing); no table is
-- rewritten, so no VACUUM clause is owed. Both keys are in apr_hash, so they join every run created
-- after this migration.

BEGIN;

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
      {"symbol": "BOW", "check": "session_coverage", "evidence": "No bar for 2026-11-30, the latest delivered session (631 canonical Alpaca 1d bars, last 2026-11-27; no row for it in ohlcv_raw; of 1,513 names with a 2026-11-27 bar, BOW is the only one without a 2026-11-30 bar). Yahoo lists 2026-11-30 as open 34.05, close 34.05, volume 0 (a no-trade carry-forward) and agrees on 2026-11-27 (open 34.15, close 34.05, volume 2,707,920 against Alpaca 2,707,926): a real no-trade session, cause not recorded. Session coverage 0.99842 (one of about 632) against 0.999. Disposition: one vendor-absent no-trade session of a thin name; removable once BOW trades again or an answered-empty record covers the session."}
    ]$json$::jsonb)
)
UPDATE config_state
   SET config_value = (
           (config_value::jsonb) || COALESCE((
               SELECT jsonb_agg(n.entry) FROM new_entries n
                WHERE NOT EXISTS (
                    SELECT 1 FROM jsonb_array_elements(config_state.config_value::jsonb) e
                     WHERE e->>'symbol' = n.entry->>'symbol' AND e->>'check' = n.entry->>'check')
           ), '[]'::jsonb)
       )::text,
       version = version + 1
 WHERE config_key = 'infra.corpus_rerun.d2_landed.held_verdicts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_643');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_643',
       'Hold BOW session_coverage (one vendor-absent no-trade session, 2026-11-30, Yahoo volume 0; corpus pin gate d2_landed; lead record, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.d2_landed.held_verdicts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_643');

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
      {"symbol": "BOW", "evidence": "No proven_start_1d fact because its latest session, 2026-11-30, is unanswered: the vendor served no bar and Yahoo lists volume 0 (open 34.05, close 34.05), a real no-trade session of a thin name, cause not recorded (631 canonical bars to 2026-11-27; session coverage 0.99842, held in d2_landed by migration 643). Removable once BOW trades again or an answered-empty record covers the session."}
    ]$json$::jsonb)
)
UPDATE config_state
   SET config_value = (
           (config_value::jsonb) || COALESCE((
               SELECT jsonb_agg(n.entry) FROM new_entries n
                WHERE NOT EXISTS (
                    SELECT 1 FROM jsonb_array_elements(config_state.config_value::jsonb) e
                     WHERE e->>'symbol' = n.entry->>'symbol')
           ), '[]'::jsonb)
       )::text,
       version = version + 1
 WHERE config_key = 'infra.corpus_rerun.data_gate.held_names'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_643');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_643',
       'Hold BOW as a name with no proven start (its last session is a vendor-absent no-trade day; corpus data gate; lead record, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.data_gate.held_names'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_643');

COMMIT;

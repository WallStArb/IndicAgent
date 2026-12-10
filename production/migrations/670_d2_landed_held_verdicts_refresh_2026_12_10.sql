-- 670: hold five d2_landed verdicts and two data-gate start exemptions after the member 1d verdict refresh of 2026-12-10 (lead ruling
-- 2026-12-10, owner veto reserved; template migrations 668 and 610).
--
-- The scope-all pilot probe of 2026-12-10 13:52Z refused twice. (1) d2_landed failed AES and TECH on session_coverage (the stale tail
-- migration 668 held on freshness_1d) and CHWY, MAMA and MBX on unexplained_seam. (2) The data gate counted two names without a proven
-- start that the held_names list did not cover: AES and TECH, whose latest 1d verdict fact is now a failure, so they have no passing
-- proven_start_1d fact. No name-year fails (failing name-years 0).
--
-- Yahoo witness (daily closes, read 2026-12-10, closes matched to the cent against canonical 1d):
--   CHWY 2026-12-08 to 12-09: 20.57 to 26.38 (log step +0.249), volume 13.5M to 48.9M; MAMA 11.88 to 9.05 (-0.272), volume 0.70M to 11.4M;
--   MBX 48.99 to 80.38 (+0.495) on volume 7.76M (738k the session before, which itself fell 58.07 to 48.99). All three are single
--   event-shaped moves with a volume surge on both feeds, no split ratio, and the next close is not reverted.
--   AES and TECH: canonical 1d ends 2026-12-01 (volume 74.5M and 6.61M); the Alpaca raw rows stop there (TECH's only later row, 2026-12-02,
--   is a volume-0 placeholder). Yahoo's last bar for TECH is the same 2026-12-01 bar; Yahoo's only bar for AES after 2026-11-13 is dated
--   2026-12-04 with close 15.04 and volume 74,496,917, the 2026-12-01 bar (ours 15.04 on 74,504,942) under another date label, so no
--   later trading session exists on either feed.
--
-- Press reports describe both AES and TECH as acquisitions completed in early December 2026; a listing_end row (migration 647's pattern) with
-- a verdict re-run is the clean fix and follows once the Form 25 or 15 is read. Until then both are held.
-- infra.corpus_rerun.d2_landed.held_verdicts gains five entries and infra.corpus_rerun.data_gate.held_names gains AES and TECH. Idempotent
-- (an entry already present is not added again); no table is rewritten, so no VACUUM clause is owed. Both keys are in apr_hash, so they
-- join every run created after this migration. Rollback: a later migration removing the entries.

BEGIN;

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
 {"symbol": "AES", "check": "session_coverage", "evidence": "The AES Corp has no session after 2026-12-01: canonical 1d ends 2026-12-01 (volume 74,504,942), the Alpaca raw rows stop there and Massive raw ends 2026-11-18. Yahoo's only bar after 2026-11-13 is dated 2026-12-04 (close 15.04, volume 74,496,917), the same bar as our 2026-12-01 one under another date label, so no later session exists on either feed. The verdict counts the sessions since 2026-12-01 as missing (coverage 0.99897); the same stale tail migration 668 holds on freshness_1d. stage_1d reads a missing session as NaN (no_fill) and the research panel reads member years only."},
 {"symbol": "TECH", "check": "session_coverage", "evidence": "Bio-Techne has no session after 2026-12-01: canonical 1d ends 2026-12-01 (volume 6,611,382), the Alpaca raw rows stop there (the only later row, 2026-12-02, is a volume-0 placeholder excluded by the tradeable view) and Massive raw ends 2026-11-18. Yahoo's last bar is the same 2026-12-01 bar (volume 6,610,732). The verdict counts the sessions since 2026-12-01 as missing (coverage 0.99897); the same stale tail migration 668 holds on freshness_1d. stage_1d reads a missing session as NaN (no_fill) and the research panel reads member years only."},
 {"symbol": "CHWY", "check": "unexplained_seam", "evidence": "Alpaca bars 2026-12-08 to 2026-12-09: close 20.57 to 26.38 (log step +0.249) on volume 13.5M then 48.9M. Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a single event-shaped up gap with a volume surge and no split ratio. The verdict row stores only the count (1.0); the check reads a recent window of sessions and the seam is the 2026-12-09 session of the nightly load."},
 {"symbol": "MAMA", "check": "unexplained_seam", "evidence": "Alpaca bars 2026-12-08 to 2026-12-09: close 11.88 to 9.05 (log step -0.272) on volume 0.70M then 11.4M. Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a single event-shaped down gap with a volume surge and no split ratio. The verdict row stores only the count (1.0); the seam is the 2026-12-09 session of the nightly load."},
 {"symbol": "MBX", "check": "unexplained_seam", "evidence": "Alpaca bars 2026-12-08 to 2026-12-09: close 48.99 to 80.38 (log step +0.495) on volume 0.74M then 7.76M; the session before also fell 58.07 to 48.99. Yahoo daily closes agree to the cent on every day (same closes, same dates), so the moves are real data, not a scale break: event-shaped gaps with a volume surge and no split ratio. The verdict row stores only the count (1.0); the seam is the 2026-12-09 session of the nightly load."}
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
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_670');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_670',
       'Hold five d2_landed verdicts (AES, TECH session_coverage stale tails; CHWY, MAMA, MBX unexplained_seam real moves; Yahoo witnessed; corpus pin gate; lead ruling 2026-12-10, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.d2_landed.held_verdicts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_670'
                      AND h.reason LIKE 'Hold five d2_landed%');

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
 {"symbol": "AES", "evidence": "No passing proven_start_1d fact: its latest session (every session after 2026-12-01) is unanswered because no vendor serves a bar after 2026-12-01 (canonical 1d ends 2026-12-01; Yahoo has no later session; held in d2_landed by migrations 668 and 670). Press reports say the company was acquired in early December 2026 (not yet recorded as a listing_end row; the Form 25 is unread). This gate judges no name-year of a name without a start; the 1d verdict judged the span (session coverage 0.99897, only the sessions after 2026-12-01 missing). stage_1d reads a name without a start from its series start and a missing session stays NaN (no_fill); the research panel reads member years only."},
 {"symbol": "TECH", "evidence": "No passing proven_start_1d fact: its latest session (every session after 2026-12-01) is unanswered because no vendor serves a bar after 2026-12-01 (canonical 1d ends 2026-12-01; Yahoo has no later session; held in d2_landed by migrations 668 and 670). Press reports say the company was acquired in early December 2026 (not yet recorded as a listing_end row; the Form 25 is unread). This gate judges no name-year of a name without a start; the 1d verdict judged the span (session coverage 0.99897, only the sessions after 2026-12-01 missing). stage_1d reads a name without a start from its series start and a missing session stays NaN (no_fill); the research panel reads member years only."}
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
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_670');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_670',
       'Hold AES and TECH as names without a proven start (stale tails after 2026-12-01; corpus pin gate; lead ruling 2026-12-10, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.data_gate.held_names'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_670');

COMMIT;

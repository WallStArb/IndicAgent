-- Migration 681: the regime coverage auditor's exception list, rediagnosed (todo 754)
--
-- Diagnosed 2026-12-14 on the writer's own series (proven start through the 2026-12-01 horizon, and
-- through 2026-12-11). Names whose history is too short are now derived by the auditor, so CHYM,
-- CRWV, ECG and JBS leave the list. BIL, EMLC, ETHA, IBIT and VIXY have labels and leave it. SSB
-- leaves it because its entry is false: it was a data defect (pre-2004-03-09 bars of another
-- security, todo 624), not a pending rebuild. VSTS is kept with a new diagnosis and seven degenerate
-- fits are added: 11 entries become 8. KDP, SW and SSB are real data defects and are deliberately
-- not listed, so the auditor stays red on them until they are fixed.
--
-- Loud: refuses unless the list holds exactly the 11 symbols read on 2026-12-14, or exactly the 5
-- that migrations 420 and 422 seed (a database built from migrations: live versions 3 and 4 were
-- ConfigService writes, so no migration reproduces the 11); a no-op when already applied. Apply with the auditor code that derives short history. No table is rewritten,
-- so no VACUUM.

BEGIN;

DO $$
DECLARE
    cur jsonb;
    listed text[];
BEGIN
    IF EXISTS (SELECT 1 FROM config_history
                WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions'
                  AND changed_by = 'migration_681') THEN
        RETURN;
    END IF;
    SELECT config_value::jsonb INTO cur FROM config_state
     WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions'
       FOR UPDATE;
    SELECT array_agg(e->>'symbol' ORDER BY e->>'symbol') INTO listed
      FROM jsonb_array_elements(cur) e;
    IF listed IS DISTINCT FROM ARRAY['BIL','CHYM','CRWV','ECG','EMLC','ETHA','IBIT','JBS','SSB','VIXY','VSTS']
       AND listed IS DISTINCT FROM ARRAY['BIL','EMLC','ETHA','IBIT','VIXY'] THEN
        RAISE EXCEPTION 'known_exceptions is neither the 11-entry list of 2026-12-14 nor the migration seed: nothing is changed';
    END IF;

    UPDATE config_state
       SET config_value = $json$[
  {"symbol": "ARTV", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. 1 of 1 segment degenerate on 2026-12-14 (603 bars). Large one-day moves (0.54 to 0.77 log, volume 8x to 600x median), read as real price moves from the volume, not witnessed; neutralising them labels the segment.", "expires": "2027-10-31", "clears_on": "the next refit segment (more than 795 bars from the proven start), then a rebuild"},
  {"symbol": "BTSG", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. 1 of 1 segment degenerate on 2026-12-14 (723 bars); no one-day log return above 0.2.", "expires": "2027-04-30", "clears_on": "the next refit segment (more than 795 bars from the proven start), then a rebuild"},
  {"symbol": "EU", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. 2 of 2 segments degenerate on 2026-12-14 (977 bars). One large move (-0.62 log, volume 13x median), read as a real price move from the volume, not witnessed; neutralising it labels one segment.", "expires": "2027-04-30", "clears_on": "the next refit segment (more than 1047 bars from the proven start), then a rebuild"},
  {"symbol": "HUT", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. 1 of 1 segment degenerate on 2026-12-14 (759 bars); no one-day log return above 0.3.", "expires": "2027-03-31", "clears_on": "the next refit segment (more than 795 bars from the proven start), then a rebuild"},
  {"symbol": "MBX", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. 1 of 1 segment degenerate on 2026-12-14 (564 bars); still degenerate with its one large one-day move neutralised.", "expires": "2027-12-31", "clears_on": "the next refit segment (more than 795 bars from the proven start), then a rebuild"},
  {"symbol": "VIK", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. 1 of 1 segment degenerate on 2026-12-14 (657 bars); no one-day log return above 0.16.", "expires": "2027-08-31", "clears_on": "the next refit segment (more than 795 bars from the proven start), then a rebuild"},
  {"symbol": "VLTO", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. First segment degenerate; the second labels 8 rows on bars through 2026-12-11, past the stored end 2026-11-30.", "expires": "2027-01-31", "clears_on": "a rebuild whose horizon covers December 2026"},
  {"symbol": "VSTS", "kind": "rebuild_pending", "todo": "754", "reason": "Trend regime is all NULL: degenerate fit (occupation gate) in every segment the stored series reaches. First segment degenerate; the second labels 8 rows on bars through 2026-12-11, past the stored end 2026-11-30.", "expires": "2027-01-31", "clears_on": "a rebuild whose horizon covers December 2026"}
]$json$::jsonb::text,
           version = version + 1,
           updated_at = NOW()
     WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions';

    INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
    SELECT NOW(), config_key, version, config_value, 'migration_681',
           'Rediagnosed regime coverage exceptions; short history is derived by the auditor (todo 754)'
      FROM config_state
     WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions';

    UPDATE config_schema
       SET description = '[user_preference] JSON list of {symbol, kind, reason, clears_on, expires, todo}: symbols whose stored trend regime is all NULL for a diagnosed reason other than short history, which regime_coverage_auditor derives and never needs listed. kind rebuild_pending needs expires (ISO date; after it the entry fails the job again) and clears_on (the trigger that ends it); kind permanent_degenerate needs a reason and no expiry, is capped by alpha.regime.coverage_auditor.max_permanent_exceptions and is listed in the log every run. A listed symbol that is no longer such a gap warns; a malformed list fails the job. Operator-visible switch, not an ML learning target.'
     WHERE config_key = 'alpha.regime.coverage_auditor.known_exceptions';
END
$$;

COMMIT;

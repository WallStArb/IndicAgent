-- 644: hold the BIL, SHV and PCVX unexplained_seam verdicts in d2_landed (lead record, owner veto
-- reserved; template migration 617).
--
-- The 2026-12-02 D7 audit (08:09Z) flagged the 2026-12-01 Alpaca bar of three names as an
-- unexplained seam, and `corpus_pilot.sh --check` refused with "d2_landed: 3 of 12857 symbols fail".
-- Yahoo agrees with the tape on open, close and volume for all three, and none of the steps is a
-- recognised split ratio, so each is a real move, not a scale break:
--   PCVX  close 65.04 -> 50.00 (log step -0.263) on volume 15.48M against 2.0M the session before;
--         Yahoo 65.04 -> 50.00, volume 15,479,700; an adverse company event, range 47.64 to 57.88.
--   BIL   close 91.67 -> 91.39 (-0.0031) and SHV 110.36 -> 110.00 (-0.0033), the first session of
--         the month; the steps (0.28 and 0.36) match the sizes of their monthly distributions (BIL
--         0.308 and SHV 0.386 ex 2026-11-02, 0.263 and 0.299 ex 2026-10-01). The 2026-12-01
--         dividend row is not in dividend_events yet and Yahoo's Dividends column is 0 for the
--         day (a posting lag). The bars are price-only, so a distribution is a step in the close.
-- Each is a one-session real move; the check reads a recent window and clears as it ages out.
--
-- infra.corpus_rerun.d2_landed.held_verdicts gains {BIL, SHV, PCVX} x unexplained_seam. Idempotent
-- (an entry already present is not added again, a second run changes nothing); no table is
-- rewritten, so no VACUUM clause is owed. The key is in apr_hash, so it joins every run created
-- after this migration.

BEGIN;

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
      {"symbol": "PCVX", "check": "unexplained_seam", "evidence": "Alpaca bar 2026-12-01: close 65.04 to 50.00 (log step -0.263) on volume 15.48M against 2.0M the session before, range 47.64 to 57.88. Yahoo agrees (65.04 to 50.00, volume 15,479,700). No recognised split ratio (a split would step by ln 2 or more): a real adverse move with a volume spike, not a scale break. The check reads only a recent window and clears as it ages out."},
      {"symbol": "BIL", "check": "unexplained_seam", "evidence": "Alpaca bar 2026-12-01: close 91.67 to 91.39 (log step -0.0031), the first session of the month, on volume 18.5M against 17.6M. Yahoo agrees (91.39, volume 18,409,700). The step of 0.28 matches the size of the monthly distribution (0.308 ex 2026-11-02, 0.263 ex 2026-10-01); the 2026-12-01 dividend row is not in dividend_events yet and Yahoo's Dividends column is 0 for the day. Bars are price-only, so a distribution is a step in the close, not a scale break. The check reads only a recent window and clears as it ages out."},
      {"symbol": "SHV", "check": "unexplained_seam", "evidence": "Alpaca bar 2026-12-01: close 110.36 to 110.00 (log step -0.0033), the first session of the month, on volume 5.4M against 5.9M. Yahoo agrees (110.00, volume 5,427,400). The step of 0.36 matches the size of the monthly distribution (0.386 ex 2026-11-02, 0.299 ex 2026-10-01); the 2026-12-01 dividend row is not in dividend_events yet and Yahoo's Dividends column is 0 for the day. Bars are price-only, so a distribution is a step in the close, not a scale break. The check reads only a recent window and clears as it ages out."}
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
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_644');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_644',
       'Hold BIL, SHV and PCVX unexplained_seam (real 2026-12-01 moves, Yahoo witnessed; corpus pin gate d2_landed; lead record, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.d2_landed.held_verdicts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_644');

COMMIT;

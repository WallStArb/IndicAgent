-- 674: hold CABO and JOUT 1d unexplained_seam verdicts in d2_landed (lead ruling pending review, owner veto reserved; template migrations 668, 670 and 672).
--
-- The scope-1d pilot 1680b3ed (key 13a8247b3f76) stopped at the pin gate on 2026-12-12: d2_landed failed CABO and JOUT on 1d:unexplained_seam
-- (verdict refresh 13:30Z, after the 2026-12-11 session loaded by the 12-12 nightly; both names passed the 2026-12-11 verdicts).
--
-- Yahoo witness (daily bars, read 2026-12-12; both seams are the 2026-12-11 session):
--   CABO (Cable One, Inc.): 2026-12-10 Yahoo O 1.67 H 1.73 L 1.33 C 1.47 V 634,100; canonical O 1.67 H 1.73 L 1.33 C 1.47 V 635,136.
--     2026-12-11 Yahoo O 1.55 H 4.70 L 1.52 C 3.95 V 55,375,800; canonical O 1.55 H 4.70 L 1.52 C 3.95 V 55,659,678. Close 1.47 to 3.95
--     (log step +0.988, ratio 2.69) on 87x the prior session volume. The name had already fallen from a monthly mean of 134
--     (mid 2025) to 1.47, a distressed small cap; the 15 prior sessions agree with Yahoo to the cent.
--   JOUT (Johnson Outdoors Inc.): 2026-12-10 Yahoo O 44.39 H 44.39 L 41.86 C 42.07 V 35,000; canonical O 44.39 H 44.39 L 41.855 C 42.07 V 35,058.
--     2026-12-11 Yahoo O 33.30 H 33.31 L 29.00 C 30.38 V 226,800; canonical O 33.3 H 33.31 L 29 C 30.375 V 227,085. Close 42.07 to 30.375
--     (log step -0.326, ratio 0.722) on 6.5x the prior session volume.
--   Neither step is a split ratio: no corporate_action row exists for either name, the prices and volumes agree on both feeds, the move is a
--   single event-shaped gap with a volume surge. Raw ohlcv_raw holds the same Alpaca sip_rth rows, so the canonical selection is faithful.
--   The verdict row stores only the count (1.0); the seam is the 2026-12-11 session of the nightly load.
--
-- infra.corpus_rerun.d2_landed.held_verdicts gains two entries (48 to 50). Idempotent (an entry already present is not added again); no
-- table is rewritten, so no VACUUM clause is owed. The key is in apr_hash, so the entries join every run created after this migration.
-- Rollback: a later migration removing the entries.

BEGIN;

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
 {"symbol": "CABO", "check": "unexplained_seam", "evidence": "Alpaca bars 2026-12-10 to 2026-12-11: close 1.47 to 3.95 (log step +0.988; open 1.55, high 4.70, low 1.52) on volume 635k then 55.7M. Yahoo daily bars agree to the cent on both days (2026-12-11 O 1.55 H 4.70 L 1.52 C 3.95 V 55,375,800), so the move is real data, not a scale break: a single event-shaped up gap with a volume surge of 87x and no split ratio or corporate_action row. The verdict row stores only the count (1.0); the seam is the 2026-12-11 session of the nightly load."},
 {"symbol": "JOUT", "check": "unexplained_seam", "evidence": "Alpaca bars 2026-12-10 to 2026-12-11: close 42.07 to 30.375 (log step -0.326; open 33.3, high 33.31, low 29) on volume 35k then 227k. Yahoo daily bars agree to the cent on both days (2026-12-11 O 33.30 H 33.31 L 29.00 C 30.38 V 226,800), so the move is real data, not a scale break: a single event-shaped down gap of about 28 percent with a volume surge of 6.5x and no split ratio or corporate_action row. The verdict row stores only the count (1.0); the seam is the 2026-12-11 session of the nightly load."}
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
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_674');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_674',
       'Hold CABO and JOUT 1d unexplained_seam (real 2026-12-11 gaps on volume surges; Yahoo witnessed; corpus pin gate; lead ruling, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.d2_landed.held_verdicts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_674');

COMMIT;

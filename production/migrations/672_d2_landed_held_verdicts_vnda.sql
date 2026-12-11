-- 672: hold VNDA's 1d unexplained_seam verdict in d2_landed (lead ruling pending review, owner veto reserved; template migrations 668 and 670).
--
-- The scope-1d pilot check of 2026-12-11 refused only on d2_landed: VNDA 1d:unexplained_seam failed (integrity_monitor metric 1, threshold 0,
-- evaluated 2026-12-11 18:19Z, first failed 09:59Z).
--
-- Yahoo witness (daily bars, read 2026-12-11, VNDA, Vanda Pharmaceuticals):
--   2026-12-09: Yahoo O 4.07 H 4.31 L 4.01 C 4.27 V 1,948,400; canonical O 4.07 H 4.31 L 4.01 C 4.27 V 1,953,049.
--   2026-12-10: Yahoo O 5.98 H 6.08 L 5.42 C 5.62 V 26,594,600; canonical O 5.98 H 6.0799 L 5.42 C 5.615 V 26,597,391.
--   Prices agree to the cent (the 5.615 close is Yahoo's rounded 5.62); volumes agree within 0.02 percent. The move is a single up gap of
--   about 40 percent (log step +0.331 on the close, 4.27 to 5.615) on 13.6x the prior session volume, no split ratio, so it is real data and
--   not a scale break.
--
-- infra.corpus_rerun.d2_landed.held_verdicts gains one entry (47 to 48). Idempotent (an entry already present is not added again); no
-- table is rewritten, so no VACUUM clause is owed. The key is in apr_hash, so the entry joins every run created after this migration.
-- Rollback: a later migration removing the entry.

BEGIN;

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
 {"symbol": "VNDA", "check": "unexplained_seam", "evidence": "Alpaca bars 2026-12-09 to 2026-12-10: close 4.27 to 5.615 (log step +0.331; open 5.98, high 6.08, low 5.42) on volume 1.95M then 26.6M. Yahoo daily bars agree to the cent on both days (2026-12-10 O 5.98 H 6.08 L 5.42 C 5.62 V 26,594,600), so the move is real data, not a scale break: a single event-shaped up gap of about 40 percent with a volume surge and no split ratio. The verdict row stores only the count (1.0); the seam is the 2026-12-10 session of the nightly load."}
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
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_672');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_672',
       'Hold VNDA 1d unexplained_seam (2026-12-10 real up gap on a volume surge; Yahoo witnessed; corpus pin gate; lead ruling, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.d2_landed.held_verdicts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_672');

COMMIT;

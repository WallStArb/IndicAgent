-- 668: hold ten d2_landed verdicts: eight real-move unexplained_seam names and two stale-tail freshness_1d names (lead ruling 2026-12-09,
-- owner veto reserved; template migrations 617 and 644).
--
-- corpus_pilot.sh --check refused with "d2_landed: 11 of 12857 symbols fail" after the member 1d verdict refresh of 2026-12-09.
-- Yahoo witness (daily closes, read 2026-12-09): for BIIB, BKV, BLBD, COGT, FRHC, HRL and VSXY our close-to-close move equals Yahoo's to the
-- cent, and DXCM's 2026-12-03 move is the same two closes on both feeds; all eight are real earnings-shaped moves with no split ratio.
-- AES and TECH have no session after 2026-12-01 on either feed. The eleventh failing name, SITM, is an unrecorded 3:1 split and is not held here.
--
-- infra.corpus_rerun.d2_landed.held_verdicts gains these ten entries. Idempotent (an entry already present is not added again, a second run
-- changes nothing); no table is rewritten, so no VACUUM clause is owed. The key is in apr_hash, so it joins every run created after this
-- migration.

BEGIN;

WITH new_entries AS (
    SELECT value AS entry FROM jsonb_array_elements($json$[
 {
  "symbol": "BIIB",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-02 to 2026-12-03: close 259.67 to 308.25 (log step +0.172). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: an upward earnings-shaped gap that persists (301.54, 294.99, 300.06 after). A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "BKV",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-04 to 2026-12-07: close 17.81 to 11.44 (log step -0.443). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a down gap that persists (11.75 on 2026-12-08). A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "BLBD",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-02 to 2026-12-03: close 57.77 to 43.78 (log step -0.277). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a down gap that persists (43.01, 41.71, 40.89 after). A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "COGT",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-07 to 2026-12-08: close 38.47 to 26.20 (log step -0.384). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a down gap that persists (26.20 on 2026-12-08, the latest stored bar). A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "DXCM",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-02 to 2026-12-03: close 85.09 to 71.54 (log step -0.174). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a down gap that partly retraces (72.52, 76.23, 78.05 after). The verdict row stores only the count (1.0), not the seam date; this is the only move in the recent closes at that scale, identified by inference, and Yahoo shows the same two closes. A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "FRHC",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-03 to 2026-12-04: close 175.62 to 131.01 (log step -0.293). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a down gap that retraces within three sessions (143.02, 172.60 by 2026-12-08). A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "HRL",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-02 to 2026-12-03: close 22.07 to 19.51 (log step -0.123). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a down gap that persists (20.30, 19.84, 19.40 after). A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "VSXY",
  "check": "unexplained_seam",
  "evidence": "Alpaca bars 2026-12-02 to 2026-12-03: close 96.63 to 69.26 (log step -0.333). Yahoo daily closes agree to the cent (same two closes, same date), so the move is real data, not a scale break: a down gap that partly retraces (75.92, 80.06 and 81.76 on 2026-12-08, about 85 percent of the drop recovered). A single bar-to-bar move with no split ratio; the check reads only a recent window and clears as it ages out. Held as a disclosed single-bar event under the materiality rule (owner 2026-11-20); lead ruling 2026-12-09."
 },
 {
  "symbol": "AES",
  "check": "freshness_1d",
  "evidence": "The AES Corp has no session after 2026-12-01: the canonical 1d series ends 2026-12-01 (volume 74.5M), the Alpaca raw rows stop there (no raw row after 2026-12-01) and Massive raw ends 2026-11-18. Yahoo's last session bar is the same 2026-12-01 bar. Yahoo does not state a delisting or an acquisition and none is claimed; no listing_end is recorded (todo 673 is the route). Held as a disclosed stale tail under the never-deactivate rule; lead ruling 2026-12-09."
 },
 {
  "symbol": "TECH",
  "check": "freshness_1d",
  "evidence": "Bio-Techne has no session after 2026-12-01: the canonical 1d series ends 2026-12-01 (volume 6.61M), the Alpaca raw rows stop there (the only later row, 2026-12-02, is a volume-0 placeholder excluded by the tradeable view) and Massive raw ends 2026-11-18. Yahoo's last session bar is the same 2026-12-01 bar. Yahoo does not state a delisting or an acquisition and none is claimed; no listing_end is recorded (todo 673 is the route). Held as a disclosed stale tail under the never-deactivate rule; lead ruling 2026-12-09."
 }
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
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_668');

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_668',
       'Hold ten d2_landed verdicts (eight real-move unexplained_seam, two stale-tail freshness_1d; Yahoo witnessed; corpus pin gate; lead ruling 2026-12-09, owner veto reserved)'
  FROM config_state
 WHERE config_key = 'infra.corpus_rerun.d2_landed.held_verdicts'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                    WHERE h.config_key = config_state.config_key AND h.changed_by = 'migration_668');

COMMIT;

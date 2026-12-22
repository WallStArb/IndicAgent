-- 693: APR key of the auction-hold scan runner's per-session time limit (todo 821).
-- scripts/research/scan_auction_gaps.py --jobs N kills a session child that runs past this many seconds
-- and fails the run as for a nonzero exit; before this key the runner waited without bound (the first full
-- scan, 2026-12-21, lost about four hours to a wedged child). Value 7200 = 2 h: about 2.2 times the longest
-- session measured under --jobs 4 (54 min max, 28 min median, 33 sessions, 2026-12-21 run), so a wedge ends in 2 h, not unbounded;
-- do not lower it below the measured max. Not a learning target.
-- Tuning note: the limit is read at run start; a value above the longest healthy session never fires.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.scan_auction_gaps.session_deadline_seconds', 'int', '7200', 60, 86400,
 'Seconds one auction-hold scan session child may run before the runner kills it and fails the run [initial_estimate] (todo 821; longest session measured under --jobs 4 about 3250 s). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('infra.scan_auction_gaps.session_deadline_seconds', '7200', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_693',
       'Initial per-session limit for the auction-hold scan runner: 7200 s, about 2.2 times the longest session measured under --jobs 4 (54 min; median 28 min) (todo 821)'
  FROM config_state
 WHERE config_key = 'infra.scan_auction_gaps.session_deadline_seconds'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_693');

COMMIT;

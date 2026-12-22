-- 693: APR key of the auction-hold scan runner's per-session time limit (todo 821).
-- scripts/research/scan_auction_gaps.py --jobs N kills a session child that runs past this many seconds
-- and fails the run as for a nonzero exit; before this key the runner waited without bound (the first full
-- scan, 2026-12-21, lost about four hours to a wedged child). Value 7200 = 2 h: the measured session cost
-- is about 26 min serial (todo 821), so the limit is about 4.6 times that and a wedge still ends in 2 h, not unbounded;
-- re-measure under --jobs before lowering it. Not a learning target.
-- Tuning note: the limit is read at run start; a value above the longest healthy session never fires.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.scan_auction_gaps.session_deadline_seconds', 'int', '7200', 60, 86400,
 'Seconds one auction-hold scan session child may run before the runner kills it and fails the run [initial_estimate] (todo 821; measured session about 1560 s serial). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('infra.scan_auction_gaps.session_deadline_seconds', '7200', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_693',
       'Initial per-session limit for the auction-hold scan runner: 7200 s, about 4.6 times the measured 26 min session (todo 821)'
  FROM config_state
 WHERE config_key = 'infra.scan_auction_gaps.session_deadline_seconds'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_693');

COMMIT;

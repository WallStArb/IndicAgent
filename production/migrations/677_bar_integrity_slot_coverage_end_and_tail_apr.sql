-- 677: the end grace and the partial-session share of the intraday slot_coverage check (todo 770, lead ruling 2026-12-12, item 2).
--
-- threshold.bar_integrity.intraday_end_grace_sessions: slot_coverage judges a name's 5m series to its recorded listing_end, else to
-- its last canonical 1d bar (never to the 5m series' own last bar, which would let a truncated series pass). When the end is the last 1d bar,
-- the last this many sessions before it are not expected (a recorded listing_end gets no grace), so a series ending earlier
-- leaves its tail slots missing in the worst-year share (a continuous metric; the coverage threshold decides). 5 sessions covers the nightly capture lag between the 1d and 5m legs;
-- [initial_estimate].
-- threshold.bar_integrity.partial_session_share: a slot with no bar counts as answered when its session holds a traded Massive
-- bar (the data gate's day-file answer; thin trading, classes C and D). A name whose thinnest such session holds a smaller share of its expected slots than this (a share of
-- slots per session, the unit of the row's metric) gets a partial_session_tail row (always passed, a disclosure and no gate);
-- [initial_estimate].
-- Read by services/bar_reconciliation_audit.py at init (_IntegrityParams.from_apr). Idempotent; no table is rewritten, so no VACUUM
-- is owed. Not applied live from the worker lane: it lands with the module change, between timer runs.
-- Reverse: DELETE the keys' rows from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('threshold.bar_integrity.intraday_end_grace_sessions', 'int', '5', 0, 60,
 '[initial_estimate] Sessions up to a name''s last canonical 1d bar that slot_coverage does not expect when the name has no recorded listing_end (a recorded one gets no grace; services/bar_integrity_intraday.py); a 5m series ending earlier leaves its tail slots missing in the worst-year share. 0 exempts none. Not an ML learning target.'),
('threshold.bar_integrity.partial_session_share', 'float', '0.25', 0.0, 1.0,
 '[initial_estimate] Share of expected 5m slots per session. A name whose thinnest day-file-answered session holds less than this share is disclosed with a partial_session_tail row (metric = that thinnest share, same unit) that never gates; slot_coverage answers the empty slots of such sessions (the data gate''s day-file answer). 0 discloses nothing. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('threshold.bar_integrity.intraday_end_grace_sessions', '5', 1),
    ('threshold.bar_integrity.partial_session_share', '0.25', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_677',
       'Initial value for the slot_coverage end grace and partial-session share [initial_estimate]'
  FROM config_state
 WHERE config_key IN ('threshold.bar_integrity.intraday_end_grace_sessions',
                      'threshold.bar_integrity.partial_session_share')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_677');

COMMIT;

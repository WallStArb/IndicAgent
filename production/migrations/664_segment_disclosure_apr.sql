-- 664: the segment disclosure APR keys (todo 747, Task 4; docs/plans/2026-12-06-segment-disclosure-plan.md,
-- design docs/plans/2026-12-06-segment-disclosure-design.md section 4).
--
-- alpha.research.segment.liquidity_window_sessions (60) and .idio_vol_window_sessions (60): the trailing windows,
--   in sessions, of the liquidity variable (median of close times volume) and the idiosyncratic-volatility variable
--   (sample sd of the S1 residual bar return); [conventional], the window of the stage 2 universe's liquidity rule.
-- alpha.research.segment.min_names (30): a session with fewer eligible names has no tercile split; [initial_estimate].
-- alpha.research.segment.min_tested_sessions (60): a segment active on fewer tested sessions reports its mean and no t;
--   [initial_estimate], set to E17's own history floor (timing.MIN_HISTORY_SESSIONS), the fewest sessions the pooled
--   statistic lets a cell's mean rest on.
-- Read by the research runner's caller (segments.SEGMENT_KEYS) and recorded in each record's segments block. The table
-- is disclosure, never a test: no decision statistic, spec hash, recipe or corpus apr_hash reads these keys. A changed
-- window after a result is a new table, never an edit of a recorded one. Not learning targets.
-- Order: schema, history, state in one transaction; the migration 632 guard (deferred to commit) finds each state row
-- as its key's newest history row. Idempotent; no table is rewritten, so no VACUUM is owed.
-- Reverse: DELETE the rows of these four keys from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('alpha.research.segment.liquidity_window_sessions', 'int', '60', 5, 504,
 '[conventional] Trailing window in sessions of the segment liquidity variable (median of close times volume), the window of the stage 2 universe''s liquidity rule (todo 747). A label at row d reads rows d-window+1 through d and is unclassified until the window is full. Changing it after a result is a new table. Not a learning target.'),
('alpha.research.segment.idio_vol_window_sessions', 'int', '60', 5, 504,
 '[conventional] Trailing window in sessions of the segment idiosyncratic-volatility variable (sample sd of the S1 residual bar return) (todo 747). Same masking and point-in-time rule as the liquidity window. Changing it after a result is a new table. Not a learning target.'),
('alpha.research.segment.min_names', 'int', '30', 3, 10000,
 '[initial_estimate] Fewest eligible names (a position and a finite variable) a session needs for its tercile split; below it every name is unclassified (todo 747). Not a learning target.'),
('alpha.research.segment.min_tested_sessions', 'int', '60', 2, 10000,
 '[initial_estimate] Fewest tested sessions on which a segment holds a name for its HAC t to be reported; below it the segment reports its mean and a null t (todo 747). Set to E17''s history floor (timing.MIN_HISTORY_SESSIONS). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), seed.config_key, seed.version, seed.config_value, seed.changed_by, seed.reason
  FROM (VALUES
        ('alpha.research.segment.liquidity_window_sessions', 1, '60', 'migration_664', 'seed [conventional]'),
        ('alpha.research.segment.idio_vol_window_sessions', 1, '60', 'migration_664', 'seed [conventional]'),
        ('alpha.research.segment.min_names', 1, '30', 'migration_664', 'seed [initial_estimate]'),
        ('alpha.research.segment.min_tested_sessions', 1, '60', 'migration_664', 'seed [initial_estimate]')
       ) AS seed (config_key, version, config_value, changed_by, reason)
 WHERE NOT EXISTS (SELECT 1 FROM config_history h WHERE h.config_key = seed.config_key);

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('alpha.research.segment.liquidity_window_sessions', '60', 1),
    ('alpha.research.segment.idio_vol_window_sessions', '60', 1),
    ('alpha.research.segment.min_names', '30', 1),
    ('alpha.research.segment.min_tested_sessions', '60', 1)
ON CONFLICT (config_key) DO NOTHING;

COMMIT;

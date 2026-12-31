-- 713: the session window price (todo 442, ledger fill rule draft): one price a name and session,
-- the mean of the 5-minute closes away from the open and the close. Derived data, rebuilt from
-- ohlcv_raw by services/session_window_price_writer.py, its only writer.
-- Reverse: DROP TABLE session_window_price; DELETE the infra.bars.window_price.* keys from
-- config_state and config_schema.
BEGIN;

CREATE TABLE IF NOT EXISTS session_window_price (
    symbol        text NOT NULL REFERENCES instruments (symbol),
    session_date  date NOT NULL,
    avg_close     double precision NOT NULL,
    n_bars        integer NOT NULL,
    n_window_bars integer NOT NULL,
    daily_close   double precision NOT NULL,
    vendor        text NOT NULL,
    kind          text NOT NULL,
    split_horizon timestamptz NOT NULL,
    build_start   date NOT NULL,
    build_end     date NOT NULL,
    built_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (symbol, session_date),
    CHECK (avg_close > 0 AND avg_close < 'Infinity'::double precision),
    CHECK (daily_close > 0 AND daily_close < 'Infinity'::double precision),
    CHECK (n_bars > 0 AND n_bars <= n_window_bars)
);

COMMENT ON COLUMN session_window_price.daily_close IS 'The canonical 1d close the row was checked against; a different close now means the name was re-adjusted and its rows must be rebuilt (writer --verify).';
COMMENT ON COLUMN session_window_price.split_horizon IS 'Splits recorded by this time were applied; a build pins one value and a resume reuses it.';

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.bars.window_price.open_offset_minutes', 'int', '30', 0, 180,
 'Minutes after the session open at which the window price starts. [user_preference] Owner 2026-12-28: no fills right at the open. Changing it changes a book target. Not a learning target.'),
('infra.bars.window_price.close_offset_minutes', 'int', '30', 0, 180,
 'Minutes before the session close at which the window price ends. [user_preference] Owner 2026-12-28: no fills right at the close. Changing it changes a book target. Not a learning target.'),
('infra.bars.window_price.range_tolerance_bp', 'float', '50', 0, 500,
 'How far the window average may sit outside the canonical daily range before the name-day is not written. [initial_estimate] Not a learning target.'),
('infra.bars.window_price.close_tolerance_bp', 'float', '200', 10, 1000,
 'Gap between the last 5-minute close and the daily close that is counted, and within which two gaps count as the same ratio. [initial_estimate] Not a learning target.'),
('infra.bars.window_price.close_run_sessions', 'int', '20', 2, 120,
 'Sessions in a row off the daily close by one ratio that fail a name as off basis. A wrong split factor lasts for every session; a shorter run of one-cent gaps on a penny stock failed a correct name at 5 (QMCO, 2008). [rca_analysis] Not a learning target.'),
('infra.bars.window_price.close_min_gap', 'float', '0.02', 0, 1,
 'A gap between the last 5-minute close and the daily close of this many price units or less is a tick and is never counted off. [rca_analysis] Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, 1, s.default_value, 'migration_713',
       'Initial value of a session window price parameter (todo 442)'
  FROM config_schema s
 WHERE s.config_key LIKE 'infra.bars.window_price.%'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = s.config_key AND h.changed_by = 'migration_713');

INSERT INTO config_state (config_key, config_value, version)
SELECT s.config_key, s.default_value, 1
  FROM config_schema s
 WHERE s.config_key LIKE 'infra.bars.window_price.%'
ON CONFLICT (config_key) DO NOTHING;

COMMIT;

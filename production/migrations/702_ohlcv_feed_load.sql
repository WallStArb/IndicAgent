-- 702: ohlcv_feed_load, one row per whole vendor load of a calendar month (todo 650).
--
-- A whole-market day file answers for every name we hold only when its load finished and the name's
-- ticker was known to be ours that night. ohlcv_raw cannot say either: a load that stopped part way
-- leaves rows, and a renamed or excluded name leaves none, which reads as "did not trade". A row is
-- written only after a load of the month's whole scope exits 0:
--   file_days   the trading dates of the day files on disk when the load started;
--   unresolved  {symbol: reason} for the names whose identity was in doubt or whose ticker was not
--               in the active listing at that load; {} says every name was resolved.
-- The newest row of a (vendor, timeframe, month) is current. A name ruled on later stays unresolved
-- until its month is loaded again.
--
-- Append-only (UPDATE, DELETE and TRUNCATE raise). One writer: services/feed_load.py.
-- Reverse: DROP VIEW ohlcv_feed_load_current; DROP TABLE ohlcv_feed_load;

BEGIN;

CREATE TABLE IF NOT EXISTS ohlcv_feed_load (
    feed_load_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    vendor text NOT NULL,
    timeframe text NOT NULL CHECK (timeframe IN ('1d', '5m')),
    month date NOT NULL CHECK (month = date_trunc('month', month)::date),
    file_days date[] NOT NULL CHECK (cardinality(file_days) > 0),
    unresolved jsonb NOT NULL CHECK (jsonb_typeof(unresolved) = 'object'),
    recorded_at timestamptz NOT NULL DEFAULT clock_timestamp()
);

COMMENT ON TABLE ohlcv_feed_load IS
    'One row per whole vendor load of a calendar month that exited 0 (migration 702, todo 650): the '
    'trading dates of its day files and the names whose identity was unresolved at that load. '
    'Append-only; written by services/feed_load.py. No row means the month was not loaded whole.';

CREATE INDEX IF NOT EXISTS ix_ohlcv_feed_load_month
    ON ohlcv_feed_load (vendor, timeframe, month, recorded_at DESC);

DROP TRIGGER IF EXISTS trg_ohlcv_feed_load_append_only ON ohlcv_feed_load;
CREATE TRIGGER trg_ohlcv_feed_load_append_only
    BEFORE UPDATE OR DELETE ON ohlcv_feed_load
    FOR EACH ROW
    EXECUTE FUNCTION corporate_action_append_only();

DROP TRIGGER IF EXISTS trg_ohlcv_feed_load_no_truncate ON ohlcv_feed_load;
CREATE TRIGGER trg_ohlcv_feed_load_no_truncate
    BEFORE TRUNCATE ON ohlcv_feed_load
    FOR EACH STATEMENT
    EXECUTE FUNCTION corporate_action_append_only();

CREATE OR REPLACE VIEW ohlcv_feed_load_current AS
SELECT DISTINCT ON (vendor, timeframe, month) *
FROM ohlcv_feed_load
ORDER BY vendor, timeframe, month, recorded_at DESC;

COMMENT ON VIEW ohlcv_feed_load_current IS
    'The newest whole load of each (vendor, timeframe, month) (migration 702).';

COMMIT;

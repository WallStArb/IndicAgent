-- 694: minute_bar_cache, a rebuildable cache of Massive 1m bars for the compute-eligible names.
--
-- Source is the minute_aggs_v1 files plus corporate_action (split and reverse_split rows still in
-- force). Prices are on the current split basis: each row was divided by adjustment_factor, volume
-- multiplied by it (src/intelligence/bars/minute_adjust.py). Bars run 04:00 to 20:00 New York (the
-- overnight session is not loaded); is_regular marks the NYSE regular session. Only traded minutes (volume > 0) are stored. Derived cache:
-- scripts/ops/bars/ops_minute_cache_load.py --rebuild drops and rewrites a name's span; nothing
-- edits a row. It never touches ohlcv_raw or market_data_ohlcv.
--
-- Compressed hypertable per the compute-table rule: one-month chunks on ts, segment by symbol,
-- order by ts DESC, compress after 30 days. The primary key holds the partition column. No column
-- type change, so no decompress or VACUUM step.
-- Reverse: DROP TABLE minute_bar_cache;

BEGIN;

CREATE TABLE IF NOT EXISTS minute_bar_cache (
    symbol text NOT NULL,
    ts timestamptz NOT NULL,
    open double precision NOT NULL,
    high double precision NOT NULL,
    low double precision NOT NULL,
    close double precision NOT NULL,
    volume bigint NOT NULL,
    is_regular boolean NOT NULL,
    adjustment_factor double precision NOT NULL CHECK (adjustment_factor > 0),
    PRIMARY KEY (symbol, ts)
);

COMMENT ON TABLE minute_bar_cache IS
    'Cache of Massive 1m bars (traded minutes, 04:00 to 20:00 New York) for compute-eligible '
    'names, split-adjusted: price / adjustment_factor, volume * adjustment_factor. ts is the '
    'UTC bar start. Rebuildable from the minute files and corporate_action (migration 694).';

SELECT create_hypertable('minute_bar_cache', by_range('ts', INTERVAL '30 days'),
    create_default_indexes => FALSE);

ALTER TABLE minute_bar_cache SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'symbol',
    timescaledb.compress_orderby = 'ts DESC'
);

SELECT add_compression_policy('minute_bar_cache', compress_after => INTERVAL '30 days');

COMMIT;

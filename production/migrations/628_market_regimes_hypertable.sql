-- 628: market_regimes becomes a compressed hypertable (todo 694 item 4; owner directive 2026-11-28:
-- every compute table is TimescaleDB compressed).
--
-- One-year chunks on ts (5.35M rows over 2005 to 2026, about 20 chunks). Segment by (regime_group, tf)
-- because the only writer, services/cross_sectional_regime_model.py, replaces one (regime_group, tf)
-- history per transaction: its orphan DELETE and its ON CONFLICT upsert filter on the segment columns,
-- so they touch only that cell's batches. Order by ts DESC to match market_regimes_ts_idx, which is kept
-- (create_default_indexes => false so it is not duplicated). The primary key (regime_group, tf, ts)
-- already holds the time column. Rows are not changed: the stale and orphan rows (todo 420) are
-- cleared by the first regime refit on Massive canonical through the writer's guarded replace.
-- Compression policy at 30 days like market_data_ohlcv; every existing chunk is older, so all are
-- compressed here. No column type changes. The VACUUM after COMMIT clears the parent heap
-- migrate_data emptied.
-- Reverse: CREATE TABLE market_regimes_plain (LIKE market_regimes INCLUDING ALL); INSERT ... SELECT;
-- DROP TABLE market_regimes; rename back; recreate market_regimes_ts_idx.

BEGIN;

SELECT create_hypertable('market_regimes', by_range('ts', INTERVAL '365 days'),
    create_default_indexes => FALSE, migrate_data => TRUE);

ALTER TABLE market_regimes SET (
    timescaledb.compress,
    timescaledb.compress_segmentby = 'regime_group, tf',
    timescaledb.compress_orderby = 'ts DESC'
);

SELECT add_compression_policy('market_regimes', compress_after => INTERVAL '30 days');

SELECT count(compress_chunk(c, if_not_compressed => TRUE))
FROM show_chunks('market_regimes', older_than => INTERVAL '30 days') c;

COMMIT;

VACUUM market_regimes;

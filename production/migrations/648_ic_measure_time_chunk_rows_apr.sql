-- Migration 648: APR keys (per timeframe) for the IC measure's time-chunk mode (todo 667)
--
-- services/ic_measure.py measures a timeframe in time blocks of this many grid rows instead of
-- holding the whole dense [bars, names, width] grid (src/intelligence/measure/chunked.py; the
-- result is bit-identical for any value, asserted by tests/unit/measure/test_chunked.py and
-- tests/unit/test_ic_measure.py). 0 holds the whole grid and is allowed only at 1d; an intraday
-- tf with 0 is refused by ic_measure.time_chunk_rows_for. Operational: a memory knob that never
-- enters a value or a unit identity. Not an ML learning target.
--
-- Intraday seeds are a sizing-rule GUESS, not a measurement: rows = floor(14 GiB / (N x (W + H + 1)
-- x 8 B)) rounded down to whole sessions, N = 5192 (names ever in the 5m tier), W = 16
-- (alpha.ic.feature_block_columns), H = the tf's horizon count (1h 2, 15m 3, 5m 3), sessions of
-- 7, 26 and 78 bars. Retune from the first intraday ic_measure step's peak RSS; a too-large value
-- fails loudly out of memory and changes no result.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
SELECT 'infra.ic_measure.time_chunk_rows.' || tf, 'int', v, '0', NULL,
       '[initial_estimate] Grid rows per time block when the IC measure runs the ' || tf || ' timeframe (rounded to whole sessions, at least two). 0 holds the whole grid and is allowed only at 1d. Memory only: cells are bit-identical for any value and it never enters a unit identity. Intraday seeds are a 14 GiB sizing-rule guess (migration 648 header), retuned from the first measured peak. Not an ML learning target.'
FROM (VALUES ('1d', '0'), ('1h', '19047'), ('15m', '18070'), ('5m', '18018')) AS s(tf, v)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
SELECT 'infra.ic_measure.time_chunk_rows.' || tf, v, 1
FROM (VALUES ('1d', '0'), ('1h', '19047'), ('15m', '18070'), ('5m', '18018')) AS s(tf, v)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), 'infra.ic_measure.time_chunk_rows.' || tf, 1, v, 'migration_648', 'Initial value [initial_estimate], 14 GiB sizing rule'
FROM (VALUES ('1d', '0'), ('1h', '19047'), ('15m', '18070'), ('5m', '18018')) AS s(tf, v)
ON CONFLICT DO NOTHING;

COMMIT;

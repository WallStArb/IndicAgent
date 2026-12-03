-- Migration 648: APR keys (per timeframe) for the IC measure's time-chunk mode (todo 667)
--
-- services/ic_measure.py can measure a timeframe in time blocks of this many grid rows instead of
-- holding the whole dense [bars, names, width] grid (src/intelligence/measure/chunked.py; the
-- result is bit-identical, asserted by tests/unit/measure/test_chunked.py and
-- tests/unit/test_ic_measure.py::TestChunkedProposer). 0 keeps the whole-grid path. Operational (read through the pinned apr_hash):
-- a memory knob that never enters a value or a unit identity. Not an ML learning target.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
SELECT 'infra.ic_measure.time_chunk_rows.' || tf, 'int', '0', '0', NULL,
       '[initial_estimate] Grid rows per time block when the IC measure runs the ' || tf || ' timeframe in time chunks (rounded up to whole sessions, at least two); 0 holds the whole grid as before. Per timeframe because 1d fits and intraday does not. Memory only: the cells are bit-identical for any value and it never enters a unit identity, but it is read through the run''s apr_hash, so set it before --new-run. Not an ML learning target.'
FROM unnest(ARRAY['1d', '1h', '15m', '5m']) AS tf
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
SELECT 'infra.ic_measure.time_chunk_rows.' || tf, '0', 1
FROM unnest(ARRAY['1d', '1h', '15m', '5m']) AS tf
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), 'infra.ic_measure.time_chunk_rows.' || tf, 1, '0', 'migration_648', 'Initial value [initial_estimate]'
FROM unnest(ARRAY['1d', '1h', '15m', '5m']) AS tf
ON CONFLICT DO NOTHING;

COMMIT;

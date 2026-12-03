-- Migration 648: APR key for the IC measure's time-chunk mode (todo 667)
--
-- services/ic_measure.py can measure a timeframe in time blocks of this many grid rows instead of
-- holding the whole dense [bars, names, width] grid (src/intelligence/measure/chunked.py; the
-- result is bit-identical, asserted by tests/unit/measure/test_chunked.py and
-- tests/unit/test_ic_measure.py::TestChunkedProposer). 0 keeps the whole-grid path. Operational:
-- a memory knob that never enters a value or a unit identity. Not an ML learning target.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    ('infra.ic_measure.time_chunk_rows', 'int', '0', '0', NULL,
     '[initial_estimate] Grid rows per time block when the IC measure runs a timeframe in time chunks (rounded up to whole sessions, at least two); 0 holds the whole grid as before. Memory only: the cells are bit-identical for any value and the key never enters a unit identity. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version) VALUES
    ('infra.ic_measure.time_chunk_rows', '0', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason) VALUES
    (NOW(), 'infra.ic_measure.time_chunk_rows', 1, '0', 'migration_648', 'Initial value [initial_estimate]')
ON CONFLICT DO NOTHING;

COMMIT;

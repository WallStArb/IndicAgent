-- 666: research S0's stored-feature column block (todo 442 plan 2 T9b).
--
-- infra.research.snapshot_feature_column_block: the stored-feature columns S0 reads per streamed
-- read. A whole source (the book's timeframe or a coarser one) reads its columns this many at a
-- time, each block in symbol chunks of infra.research.snapshot_feature_chunk_symbols, all inside
-- one REPEATABLE READ READ ONLY transaction, and spills every finished column to disk, so S0's
-- peak holds one block of [n, m] float32 planes instead of all K columns. It changes no value and
-- no byte of any snapshot. Seeded at 16 from the T9b sizing (one block is 5.5 GB at the counted
-- ridge_multi shape, n 6,700 by m 12,857). [initial_estimate]; not an ML learning target. Read by
-- src/intelligence/research/snapshot.py, which refuses a build with sources while it is unset.
-- Idempotent; no table is rewritten, so no VACUUM is owed.
-- Reverse: DELETE the rows of this key from config_history, config_state and config_schema.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.research.snapshot_feature_column_block', 'int', '16', 1, NULL,
 '[initial_estimate] Stored-feature columns per streamed read in research S0 (todo 442 plan 2 T9b). Bounds S0''s peak memory to one block of [n, m] float32 planes (16 is about 5.5 GB at n 6,700 by m 12,857); changes no value in any snapshot. Read by src/intelligence/research/snapshot.py. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('infra.research.snapshot_feature_column_block', '16', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_666',
       'seed: research S0 stored-feature column block (todo 442 plan 2 T9b) [initial_estimate]'
  FROM config_state
 WHERE config_key = 'infra.research.snapshot_feature_column_block'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_666');

COMMIT;

-- Migration 659: retire the two regime-cache APR keys (todo 44 group 3).
--
-- The five bar statistics (hurst, shannon, garch_ratio, hma_slope_z, adx) are daily-source
-- columns now (kernels.bar_statistics) and FeatureCache.refresh_regime is deleted, so neither key
-- below has a reader:
--   feature.regime.cache_refresh_bars   (seed 30, migration 151)
--   feature.cache.min_bars_warmup       (seed 16, migration 153)
-- Reader check: grep -rn "cache_refresh_bars\|cache.min_bars_warmup\|min_bars_warmup" src services
-- scripts tools -> no output.
--
-- Retirement per the APR spec: delete the state and schema rows together and keep config_history
-- (migration 632 refuses a state row that is not its key's newest history row, and a key with both
-- rows or neither at commit). Idempotent: a rerun deletes nothing.
-- Rollback: re-run migration 151's and 153's INSERT blocks for the two keys.

BEGIN;

DELETE FROM config_state
 WHERE config_key IN ('feature.regime.cache_refresh_bars', 'feature.cache.min_bars_warmup');
DELETE FROM config_schema
 WHERE config_key IN ('feature.regime.cache_refresh_bars', 'feature.cache.min_bars_warmup');

COMMIT;

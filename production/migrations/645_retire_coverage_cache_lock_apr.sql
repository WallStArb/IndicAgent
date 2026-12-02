-- Migration 645: retire the coverage_cache fetcher-lock wait APR keys (todo 642).
--
-- Todo 640 made every ledger writer take the ledger advisory lock (shared per delta, exclusive per
-- rebuild), so the reconciliation audit's coverage_cache check no longer takes the fetcher lock or
-- polls for it, and neither key below has a reader:
--   infra.bar_integrity.coverage_cache_lock_wait_s   (seed 21600, migration 542)
--   infra.bar_integrity.coverage_cache_lock_poll_s   (seed 30, migration 542)
-- Reader check: grep -rn "coverage_cache_lock" services src scripts -> no output.
--
-- Retirement per the APR spec: delete the state and schema rows together and keep config_history
-- (migration 632 refuses a state row that is not its key's newest history row, and a key with both
-- rows or neither at commit). Idempotent: a rerun deletes nothing.
-- Rollback: re-run migration 542's INSERT blocks.

BEGIN;

DELETE FROM config_state
 WHERE config_key IN ('infra.bar_integrity.coverage_cache_lock_wait_s',
                      'infra.bar_integrity.coverage_cache_lock_poll_s');
DELETE FROM config_schema
 WHERE config_key IN ('infra.bar_integrity.coverage_cache_lock_wait_s',
                      'infra.bar_integrity.coverage_cache_lock_poll_s');

COMMIT;

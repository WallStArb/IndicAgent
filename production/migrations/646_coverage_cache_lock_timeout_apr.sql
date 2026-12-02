-- Migration 646: bound the coverage_cache check's wait for the exclusive ledger lock (todo 728).
--
-- Todo 642 removed the fetcher-lock poll, so the audit's coverage_cache check and
-- scripts/ops/bars/ops_coverage_rebuild.py took the exclusive ledger lock with no limit. A waiting
-- exclusive request queues every new delta writer (nightly, derivations, loads) behind it. The
-- readers now SET LOCAL lock_timeout from this key before the lock statement and fail loudly
-- (LedgerLockTimeout) when it is not granted; the check is the audit's last step, so the other
-- verdicts are already written, and it never runs unlocked.
--
-- Default 900 s. Basis, measured 2026-12-02 with the dry-run rebuild (no writer contending, whole
-- transaction including the exclusive hold, rolled back): 312 s (indicagent-61, 23:11Z) and 524 s
-- (23:12Z, overlapping that run); the exclusive hold is therefore 5 to 9 minutes. The wait must
-- cover one in-flight delta transaction (seconds to a few minutes) but stay short of the time
-- writers can be stalled behind the request; 900 s is 1.7 times the slower hold.
-- Read by services/bar_reconciliation_audit.py (_IntegrityParams) and
-- scripts/ops/bars/ops_coverage_rebuild.py. Idempotent.
-- Rollback: delete the key's state and schema rows (keep config_history).

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
    (
        'infra.bar_integrity.coverage_cache_lock_timeout_s',
        'int', '900', 1, 7200,
        '[rca_analysis] Longest the coverage_cache check (bar reconciliation audit and ops_coverage_rebuild) waits for the exclusive ledger lock before it fails loudly. A waiting exclusive request stalls every new ledger delta writer behind it; measured 2026-12-02: the rebuild holds the lock 5 to 9 minutes, so 900 s covers one in-flight delta without stalling writers for long. Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('infra.bar_integrity.coverage_cache_lock_timeout_s', '900', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, s.version, s.config_value, 'migration:646',
       'seed (bound the coverage_cache exclusive ledger lock wait, todo 728)'
  FROM config_state s
 WHERE s.config_key = 'infra.bar_integrity.coverage_cache_lock_timeout_s'
   AND NOT EXISTS (
       SELECT 1 FROM config_history h
        WHERE h.config_key = s.config_key AND h.version = s.version
          AND h.changed_by = 'migration:646'
   );

COMMIT;

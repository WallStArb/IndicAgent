-- Migration 636: retire threshold.bar_integrity.arbitration_gap_max_daily_moves (lead ruling
-- 2026-11-29, follow-up to todo 700).
--
-- Its only reader was scripts/ops/bars/ops_d191q_arbitration.py, the D-191-Q three-vendor 1d
-- arbitration, deleted with src/intelligence/bars/vendor_arbitration.py: it needs Tradier rows and
-- ohlcv_raw holds none (checked 2026-11-29), so it could only refuse. Seeded by migration 527.
--
-- Retired as migration 633 prescribes (state and schema rows deleted together, history kept),
-- plus one history row recording the retirement, as migrations 311, 404 and 634 do (the version
-- trigger needs it above every earlier version). Not a pinned APR key of the corpus run
-- (services/corpus_rerun.pinned_apr_keys, checked 2026-11-29), so no run's apr_hash moves.
--
-- Apply live only on the lead's word.
--
-- Rerun semantics: every statement keys on the state row, so a rerun matches nothing. No table is
-- rewritten, so no VACUUM clause is owed.

BEGIN;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key,
       (SELECT max(h.version) + 1 FROM config_history h WHERE h.config_key = s.config_key),
       s.config_value, 'migration_636',
       'Retired: its only reader, the D-191-Q arbitration, was deleted with the Tradier data'
FROM config_state s
WHERE s.config_key = 'threshold.bar_integrity.arbitration_gap_max_daily_moves';

DELETE FROM config_state
 WHERE config_key = 'threshold.bar_integrity.arbitration_gap_max_daily_moves';

DELETE FROM config_schema
 WHERE config_key = 'threshold.bar_integrity.arbitration_gap_max_daily_moves';

COMMIT;

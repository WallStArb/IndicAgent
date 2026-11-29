-- Migration 634: retire alpha.regime.equity_model_enabled (todo 700).
--
-- The key switched the old IC engine between the market_regimes join with pooled cross-sectional
-- IC and per-symbol IC. That engine was deleted in phase 186 and nothing reads the key. The reader
-- test counted a docstring in services/batch_support/config.cfg as its reader; todo 700 rewrote
-- that docstring, so tests/unit/test_table_and_apr_key_readers.py now reports it reader-less (a
-- historical comment in services/cross_sectional_regime_model.py names the flag, reading nothing).
--
-- Retired as migration 633 prescribes (state and schema rows deleted together, history kept),
-- plus one history row recording the retirement, as migrations 311 and 404 did (the version
-- trigger needs it above every earlier version). Not a pinned APR key of the corpus run (services/corpus_rerun.pinned_apr_keys, checked
-- 2026-11-29 on main and on run be3a2921), so no run's apr_hash moves.
--
-- Apply only after the IC measure of run be3a2921 completes, at the re-pin batch push (lead ruling
-- 2026-11-29, HANDOFF-repin-batch.md).
--
-- Rerun semantics: every statement keys on the state row, so a rerun matches nothing. No table is
-- rewritten, so no VACUUM clause is owed.

BEGIN;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key,
       (SELECT max(h.version) + 1 FROM config_history h WHERE h.config_key = s.config_key),
       s.config_value, 'migration_634',
       'Retired (todo 700): the IC engine it switched was deleted in phase 186; nothing reads it'
FROM config_state s
WHERE s.config_key = 'alpha.regime.equity_model_enabled';

DELETE FROM config_state WHERE config_key = 'alpha.regime.equity_model_enabled';

DELETE FROM config_schema WHERE config_key = 'alpha.regime.equity_model_enabled';

COMMIT;

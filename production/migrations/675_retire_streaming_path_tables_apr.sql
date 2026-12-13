-- 675: retire the tables and APR keys of the deleted streaming path (audit A1).
--
-- The streaming services (provider merger, bar aggregator, bar auditor, bar replay, DLQ writer,
-- outbox dispatcher, alerting, self-healing) are deleted in the same change, so nothing reads or
-- writes these objects. market_data_gaps (the bar auditor's table) and remediation_ledger (the
-- self-healing engine's hypertable, with the remediation_success_rates materialized view over it)
-- held 0 rows on 2026-12-13. Apply only once no unit of the deleted services is running. No CASCADE: an
-- unlisted dependent makes the migration fail.
--
-- The keys are retired by deleting their state and schema rows; config_history keeps their audit
-- trail (migrations 632 and 633). The drops are one-way; the dated fixture
-- tests/integration/fixtures/schema_baseline_2026-11-05.sql is the restore source for the objects.
--
-- Rerun semantics: every statement matches nothing the second time. No table is rewritten, so no
-- VACUUM clause is owed.

BEGIN;

DROP MATERIALIZED VIEW IF EXISTS remediation_success_rates;
DROP TABLE IF EXISTS remediation_ledger;
DROP TABLE IF EXISTS market_data_gaps;

DELETE FROM config_state WHERE config_key IN (
    'alert.lag.bar-aggregator',
    'alert.lag.bar-auditor',
    'alert.lag.dlq-drain',
    'alert.lag.provider-merger',
    'infra.bar_auditor.audit_interval_seconds',
    'infra.bar_auditor.lookback_days',
    'infra.bar_auditor.max_gap_retries',
    'infra.bar_auditor.price_sanity_batch_size',
    'infra.bar_auditor.retry_backoff_seconds',
    'infra.bar_replay.bars_per_sec',
    'infra.ibkr.no_data_confirmation_chunks',
    'threshold.bar_auditor.completeness_gate'
);

DELETE FROM config_schema WHERE config_key IN (
    'alert.lag.bar-aggregator',
    'alert.lag.bar-auditor',
    'alert.lag.dlq-drain',
    'alert.lag.provider-merger',
    'infra.bar_auditor.audit_interval_seconds',
    'infra.bar_auditor.lookback_days',
    'infra.bar_auditor.max_gap_retries',
    'infra.bar_auditor.price_sanity_batch_size',
    'infra.bar_auditor.retry_backoff_seconds',
    'infra.bar_replay.bars_per_sec',
    'infra.ibkr.no_data_confirmation_chunks',
    'threshold.bar_auditor.completeness_gate'
);

COMMIT;

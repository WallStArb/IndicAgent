-- Migration 700: retire two D7 thresholds no code reads (todo 650)
--
-- threshold.bar_reconciliation.venue_close_tolerance_rel (route_disagreement) and
-- threshold.bar_reconciliation.adjusted_ratio_step_rel (adjusted_vs_trades) belonged to checks on IBKR raw rows
-- that no writer adds to; both checks are deleted from services/bar_reconciliation_audit.py with this change. The
-- infra.ibkr.venue_fallback.* keys stay: services/listing_venue_writer.py and
-- scripts/infrastructure/backfill/_empty_history.py read them.
--
-- State and schema go in one transaction (632's deferred constraints need both removed together, as in 691).
-- config_history rows stay (633: append-only). Neither key is guarded (no config_guarded_key row). Apply only after
-- the code that stops reading the keys is live in the main checkout; the old code falls back to its defaults, which
-- equal the seeds, so either order gives the same verdicts.
-- Reverse: a new migration that inserts the config_schema rows of 407, then a config_history row per key at
-- max(version)+1, then config_state at that version. No column type change, so no VACUUM.

BEGIN;

DELETE FROM config_state WHERE config_key IN (
    'threshold.bar_reconciliation.adjusted_ratio_step_rel',
    'threshold.bar_reconciliation.venue_close_tolerance_rel'
);

DELETE FROM config_schema WHERE config_key IN (
    'threshold.bar_reconciliation.adjusted_ratio_step_rel',
    'threshold.bar_reconciliation.venue_close_tolerance_rel'
);

COMMIT;

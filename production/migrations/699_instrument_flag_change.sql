-- 699: the change record and APR keys of the instrument flags writer (todo 650).
--
-- services/instrument_flags_writer.py derives instruments.is_active, compute_eligible and compute_eligible_1d
-- from the latest universe_membership month-end. instrument_flag_change keeps the prior and the new value of every
-- row it moves, so a run is undone with `--rollback RUN_ID`. Append-only: a rollback is a new run, never an edit.
-- Applying this migration moves no flag. Reverse: DROP TABLE instrument_flag_change; the APR rows can stay.
BEGIN;

CREATE TABLE IF NOT EXISTS instrument_flag_change (
    run_id uuid NOT NULL,
    symbol text NOT NULL REFERENCES instruments(symbol) ON DELETE RESTRICT,
    changed_at timestamptz NOT NULL DEFAULT now(),
    membership_as_of date NOT NULL REFERENCES universe_membership_build(as_of),
    accepted_month date CHECK (accepted_month = membership_as_of),
    reason text NOT NULL CHECK (reason <> ''),
    old_is_active boolean NOT NULL,
    old_compute_eligible boolean NOT NULL,
    old_compute_eligible_1d boolean NOT NULL,
    new_is_active boolean NOT NULL,
    new_compute_eligible boolean NOT NULL,
    new_compute_eligible_1d boolean NOT NULL,
    PRIMARY KEY (run_id, symbol)
);

COMMENT ON TABLE instrument_flag_change IS
    'Every flag change of instruments by services/instrument_flags_writer.py (migration 699, todo 650): prior and '
    'new is_active, compute_eligible and compute_eligible_1d, the membership month-end read and the reason (the '
    'activation set, or the run a rollback undoes); accepted_month is set when --accept-month waived a stale '
    'membership month. Append-only. Single writer: instrument_flags_writer.';

DROP TRIGGER IF EXISTS trg_instrument_flag_change_insert_only ON instrument_flag_change;
CREATE TRIGGER trg_instrument_flag_change_insert_only
    BEFORE UPDATE OR DELETE ON instrument_flag_change
    FOR EACH ROW EXECUTE FUNCTION universe_membership_insert_only();

DROP TRIGGER IF EXISTS trg_instrument_flag_change_no_truncate ON instrument_flag_change;
CREATE TRIGGER trg_instrument_flag_change_no_truncate
    BEFORE TRUNCATE ON instrument_flag_change
    FOR EACH STATEMENT EXECUTE FUNCTION universe_membership_insert_only();

COMMENT ON COLUMN instruments.compute_eligible IS
    'Dimension 2 of 3 (Phase 174 D-07): COMPUTE-ELIGIBLE -- feature computation and regime models consume this '
    'symbol. Defaults false (migration 352): every new row starts ineligible. services/instrument_flags_writer.py '
    '(todo 650) is the one writer on existing rows: it grants the flag to an active name in the 5m tier at the '
    'latest membership month-end whose whole compute stack has current bars and passed, fresh verdicts, and clears '
    'it when the name leaves the tier. An inactive row always holds false (migration 352 trigger + CHECK).';

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('alpha.universe.flags_activation_set', 'str', 'tier_5m', NULL, NULL,
 'Which current members the instrument flags writer activates: tier_5m (about 3,000 active names) or members (every member, about 6,000) [user_preference] (todo 650, owner 2026-12-24: tier_5m, active about 3,000). Not a learning target.'),
('threshold.universe_flags.min_current_share', 'float', '0.95', 0.5, 1,
 'The flags writer refuses a run when a smaller share of a timeframe''s target names has current, unholed canonical bars, or present and fresh verdicts: the feed or the audit is behind, not the names [initial_estimate] (todo 650). Not a learning target.'),
('alpha.universe.flags_excluded_names', 'json', '[]', NULL, NULL,
 'Names the flags writer grants nothing until the owner rules: the 27 active names with compute_eligible_1d false (ledger 2026-11-22, owner action sheet 6.6) [user_preference] (todo 650). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('alpha.universe.flags_activation_set', 'tier_5m', 1),
       ('threshold.universe_flags.min_current_share', '0.95', 1),
       ('alpha.universe.flags_excluded_names',
        '["APG", "AU", "BJ", "BORR", "CANE", "CORZ", "CRCL", "EIS", "ELAN", "EVER", "FIGR", "H", "IOT", "KNSL", "MNA", "NIQ", "NU", "OWL", "PINS", "PNFP", "REMX", "RPRX", "SHEN", "SNOW", "SUNB", "WMS", "ZIP"]', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_699',
       'Initial values for the instrument flags writer (todo 650)'
  FROM config_state
 WHERE config_key IN ('alpha.universe.flags_activation_set', 'threshold.universe_flags.min_current_share',
                      'alpha.universe.flags_excluded_names')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_699');

COMMIT;

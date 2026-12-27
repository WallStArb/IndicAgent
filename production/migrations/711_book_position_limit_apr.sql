-- 711: the per-name position limit and execution window behind a book's net-expectation series
-- (ledger 2026-12-26b condition 2; todo 442). Apply before the counted book run: a book with an
-- eligibility predicate refuses without them. Reverse: DELETE the keys from config_state and
-- config_schema.
BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('alpha.validation.book_gross_usd', 'float', '1000000', 1, NULL,
 'Declared gross of a book in USD, against which the per-name position limit is taken [initial_estimate] (owner may veto). Not a learning target.'),
('alpha.validation.max_position_adv_fraction', 'float', '0.01', 0.000001, 1,
 'Largest position in one name as a share of its median daily dollar volume; the excess is dropped, not redistributed [initial_estimate] (owner may veto). Not a learning target.'),
('alpha.validation.execution_window', 'str', 'open', NULL, NULL,
 'Window whose quoted half-spread is charged, open or close (2026-12-19a calibration); the owner has not ruled on the fill time [initial_estimate].')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('alpha.validation.book_gross_usd', '1000000', 1),
       ('alpha.validation.max_position_adv_fraction', '0.01', 1),
       ('alpha.validation.execution_window', 'open', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_711',
       'Initial per-name position limit and execution window (ledger 2026-12-26b, todo 442)'
  FROM config_state
 WHERE config_key IN ('alpha.validation.book_gross_usd',
                      'alpha.validation.max_position_adv_fraction',
                      'alpha.validation.execution_window')
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_711');

COMMIT;

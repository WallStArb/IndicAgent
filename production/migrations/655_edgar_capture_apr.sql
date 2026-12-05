-- 655: APR keys of the EDGAR FSDS raw capture (todo 735, scripts/infrastructure/edgar/edgar_fsds_capture.py).
-- infra.edgar_capture.user_agent is seeded EMPTY on purpose: SEC fair access needs a requester name
-- with a contact address, which only the owner supplies; the tool refuses to run while it is empty.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    ('infra.edgar_capture.user_agent', 'str', '', NULL, NULL,
     '[user_preference] The User-Agent of the SEC EDGAR capture: a requester name and contact address as SEC fair access requires. Seeded empty; the capture refuses to run until the owner sets it. Not an ML learning target.'),
    ('infra.edgar_capture.request_interval_s', 'float', '2.0', '0.2', '60.0',
     '[conventional] Seconds between requests of the EDGAR capture (SEC limit: 10 requests a second). Not an ML learning target.'),
    ('infra.edgar_capture.request_timeout_s', 'float', '300.0', '10.0', '3600.0',
     '[conventional] Per-request timeout in seconds of the EDGAR capture (a quarterly zip is about 50 MB). Not an ML learning target.'),
    ('infra.edgar_capture.max_attempts', 'int', '6', '1', '20',
     '[conventional] Attempts per request of the EDGAR capture, with exponential backoff from four request intervals. Not an ML learning target.'),
    ('infra.edgar_capture.refresh_quarters', 'int', '2', '0', '8',
     '[conventional] Newest quarters the EDGAR capture re-checks with --refresh; a changed copy is kept as a new revision. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version) VALUES
    ('infra.edgar_capture.user_agent', '', 1),
    ('infra.edgar_capture.request_interval_s', '2.0', 1),
    ('infra.edgar_capture.request_timeout_s', '300.0', 1),
    ('infra.edgar_capture.max_attempts', '6', 1),
    ('infra.edgar_capture.refresh_quarters', '2', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason) VALUES
    (NOW(), 'infra.edgar_capture.user_agent', 1, '', 'migration_655', 'Initial value [user_preference], empty until the owner sets it'),
    (NOW(), 'infra.edgar_capture.request_interval_s', 1, '2.0', 'migration_655', 'Initial value [conventional]'),
    (NOW(), 'infra.edgar_capture.request_timeout_s', 1, '300.0', 'migration_655', 'Initial value [conventional]'),
    (NOW(), 'infra.edgar_capture.max_attempts', 1, '6', 'migration_655', 'Initial value [conventional]'),
    (NOW(), 'infra.edgar_capture.refresh_quarters', 1, '2', 'migration_655', 'Initial value [conventional]')
ON CONFLICT DO NOTHING;

COMMIT;

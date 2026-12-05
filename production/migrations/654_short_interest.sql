-- 654: short_interest and short_interest_publication (post-sweep queue family 1, Lane B; lead
-- indicagent-e2 ruling 2026-12-04). Not to be applied before the lead rules.
--
-- short_interest_publication is FINRA's publication calendar: for each settlement date, the due
-- and publication dates each captured schedule page listed, one row per (settlement date, page
-- that lists it), so the table only grows. The calendar in force is the latest listing's row
-- (short_interest_publication_current), confirmed when that capture was taken after the
-- publication date (FINRA can move a date until it has passed). The pages are raw files under
-- data/finra/short_interest_schedule/ (scripts/infrastructure/finra/finra_schedule_capture.py).
--
-- short_interest holds Massive's short interest records (the files under
-- data/massive/reference/short_interest/<capture>/), one row per distinct value set of a
-- (ticker, settlement date), oldest capture first. available_at is the end of the FINRA
-- publication date (midnight New York starting the next day), never the settlement date; for an
-- unconfirmed calendar entry, the end of the session feature.short_interest.unconfirmed_buffer_sessions
-- sessions later; a revision (revised = true) is available no earlier than the capture that
-- first served it. The symbol is resolved on read (short_interest_current, through the Massive
-- ticker spans), never stored, so a span correction never strands a stored row; a row no span
-- holds is kept with a NULL symbol (delisted and unmapped names are never dropped). The rule is
-- src/intelligence/short_interest.py.
--
-- Append only (INSERT only; UPDATE, DELETE and TRUNCATE raise). Single writer of both tables:
-- services/short_interest_writer.py (one transaction per run, advisory lock). Not a hypertable
-- and not compressed (about 2.3M rows), so no VACUUM clause.

BEGIN;

CREATE TABLE short_interest_publication (
    settlement_date date NOT NULL,
    capture_id text NOT NULL CHECK (capture_id ~ '^[0-9]{14}$'),
    due_date date NOT NULL,
    publication_date date NOT NULL,
    source_sha256 text NOT NULL CHECK (source_sha256 ~ '^[0-9a-f]{64}$'),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (settlement_date, capture_id),
    CHECK (settlement_date < due_date AND due_date < publication_date)
);

COMMENT ON TABLE short_interest_publication IS
    'FINRA short interest publication calendar (migration 654): due and publication dates per '
    'settlement date as each captured schedule page (capture_id, a 14-digit UTC timestamp; '
    'source_sha256 of the page) listed them; differing rows for one settlement date are '
    'changes FINRA made. Append-only. Single writer: ShortInterestWriter.';

CREATE VIEW short_interest_publication_current AS
SELECT DISTINCT ON (settlement_date)
       settlement_date, due_date, publication_date, capture_id,
       to_date(left(capture_id, 8), 'YYYYMMDD') > publication_date AS confirmed
  FROM short_interest_publication
 ORDER BY settlement_date, capture_id DESC;

COMMENT ON VIEW short_interest_publication_current IS
    'The FINRA publication calendar in force: the latest captured row per settlement date; '
    'confirmed when that capture was taken after the publication date it states.';

CREATE TABLE short_interest (
    ticker text NOT NULL CHECK (ticker <> ''),
    settlement_date date NOT NULL,
    capture_id text NOT NULL CHECK (capture_id ~ '^[0-9]{8}$'),
    file_key text NOT NULL CHECK (file_key <> ''),
    short_interest bigint NOT NULL CHECK (short_interest >= 0),
    avg_daily_volume bigint NOT NULL CHECK (avg_daily_volume >= 0),
    days_to_cover double precision NOT NULL
        CHECK (days_to_cover >= 0 AND days_to_cover < 'Infinity' AND days_to_cover <> 'NaN'),
    publication_date date NOT NULL,
    available_at timestamptz NOT NULL,
    revised boolean NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (ticker, settlement_date, capture_id),
    CHECK (publication_date > settlement_date),
    CHECK (available_at >= (publication_date + 1)::timestamp AT TIME ZONE 'America/New_York')
);

COMMENT ON TABLE short_interest IS
    'Massive short interest records (migration 654), one row per distinct value set of a '
    '(ticker, settlement_date): capture_id is the Massive capture that first served it, file_key '
    'the file (ticker@active or ticker@<last active day>). available_at is the end of the FINRA '
    'publication date (short_interest_publication_current), never the settlement date; a revised '
    'row is available no earlier than its capture. The symbol is resolved on read '
    '(short_interest_current). Append-only. Single writer: ShortInterestWriter.';

CREATE VIEW short_interest_current AS
SELECT s.ticker, s.settlement_date, s.capture_id, s.file_key, te.symbol, s.short_interest,
       s.avg_daily_volume, s.days_to_cover, s.publication_date, s.available_at, s.revised
  FROM (SELECT DISTINCT ON (ticker, settlement_date) *
          FROM short_interest
         ORDER BY ticker, settlement_date, capture_id DESC) s
  LEFT JOIN ticker_event_current te
    ON te.vendor = 'massive' AND te.ticker = s.ticker
   AND te.valid_from <= s.settlement_date
   AND (te.valid_to IS NULL OR s.settlement_date < te.valid_to);

COMMENT ON VIEW short_interest_current IS
    'The latest version per (ticker, settlement_date), with the symbol whose Massive ticker span '
    'holds the settlement date (NULL when none does). Earlier versions stay in short_interest; a '
    'point-in-time read filters short_interest on available_at, not this view.';

CREATE OR REPLACE FUNCTION short_interest_insert_only()
RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is insert only: % is not allowed', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'check_violation';
END;
$$;

COMMENT ON FUNCTION short_interest_insert_only() IS
    'Refuses UPDATE, DELETE and TRUNCATE on short_interest and short_interest_publication '
    '(migration 654).';

CREATE TRIGGER trg_short_interest_insert_only
    BEFORE UPDATE OR DELETE ON short_interest
    FOR EACH ROW EXECUTE FUNCTION short_interest_insert_only();
CREATE TRIGGER trg_short_interest_no_truncate
    BEFORE TRUNCATE ON short_interest
    FOR EACH STATEMENT EXECUTE FUNCTION short_interest_insert_only();
CREATE TRIGGER trg_short_interest_publication_insert_only
    BEFORE UPDATE OR DELETE ON short_interest_publication
    FOR EACH ROW EXECUTE FUNCTION short_interest_insert_only();
CREATE TRIGGER trg_short_interest_publication_no_truncate
    BEFORE TRUNCATE ON short_interest_publication
    FOR EACH STATEMENT EXECUTE FUNCTION short_interest_insert_only();

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    ('infra.finra_capture.request_interval_s', 'float', '4.0', '0.1', '60.0',
     '[conventional] Seconds between requests of the FINRA schedule capture (Internet Archive and finra.org pages; scripts/infrastructure/finra/finra_schedule_capture.py). Politeness, not a result parameter. Not an ML learning target.'),
    ('infra.finra_capture.request_timeout_s', 'float', '60.0', '5.0', '600.0',
     '[conventional] Per-request timeout in seconds of the FINRA schedule capture. Not an ML learning target.'),
    ('feature.short_interest.unconfirmed_buffer_sessions', 'int', '1', '0', '10',
     '[rca_analysis] Exchange sessions added to an unconfirmed FINRA publication date (no capture taken after it) before a short interest figure counts as available: FINRA moved settlement 2021-12-15 by one session after first listing it. A change moves available_at and so needs a new load rule. Not an ML learning target.'),
    ('infra.finra_capture.max_attempts', 'int', '6', '1', '20',
     '[conventional] Attempts per request of the FINRA schedule capture, with exponential backoff from four request intervals (the Internet Archive refuses bursts). Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version) VALUES
    ('infra.finra_capture.request_interval_s', '4.0', 1),
    ('infra.finra_capture.request_timeout_s', '60.0', 1),
    ('infra.finra_capture.max_attempts', '6', 1),
    ('feature.short_interest.unconfirmed_buffer_sessions', '1', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason) VALUES
    (NOW(), 'infra.finra_capture.request_interval_s', 1, '4.0', 'migration_654', 'Initial value [conventional]'),
    (NOW(), 'infra.finra_capture.request_timeout_s', 1, '60.0', 'migration_654', 'Initial value [conventional]'),
    (NOW(), 'infra.finra_capture.max_attempts', 1, '6', 'migration_654', 'Initial value [conventional]'),
    (NOW(), 'feature.short_interest.unconfirmed_buffer_sessions', 1, '1', 'migration_654', 'Initial value [rca_analysis]')
ON CONFLICT DO NOTHING;

COMMIT;

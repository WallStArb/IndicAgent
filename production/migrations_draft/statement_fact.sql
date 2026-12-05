-- DRAFT (no migration number claimed; not applied; branch wip/statement-fact): the structured
-- fundamentals tables from the fundamentals lane charter (docs/ideas/2026-12-05-fundamentals-lane-charter.md).
--
-- statement_fact holds Massive's statement lines, one row per distinct value set of a key
-- (kind, cik, period_end, timeframe, fiscal_year, fiscal_quarter), oldest capture first, so a
-- restatement is a new row, never an edit. lines is the usable numeric lines; excluded_lines is
-- the shares and EPS fields (any name holding 'shares' or 'earnings_per_share'), which the vendor
-- restates silently: they are stored (capture law 528) but never leave this table through the
-- point-in-time function. labels keeps the first version's non-numeric extras. lines_hash covers
-- everything (filing_date, lines, excluded_lines); usable_hash covers filing_date and the usable
-- lines rounded to 9 significant digits (a relative 1e-9 tolerance), and alone judges stability.
-- fiscal_year and fiscal_quarter are -1 where the vendor served none.
--
-- statement_seen records every observation: one row per (key, capture). statement_capture is the
-- capture registry, one row per (kind, capture) with its record count, so stability and the first
-- capture are computed per kind and as of a named capture: a later capture never changes a read
-- taken as of an earlier one, and a counted read records its as-of capture.
--
-- statement_fact_pit(as_of) returns the stable keys as of that capture, usable lines only, with
-- two dates and never one. filing_date is the historical basis (the reader turns it into the open
-- of the next NYSE session; exploratory use only, labelled so). available_at_forward is the end
-- of the date of the first capture that served the key's stable value set, the only honest
-- as-known date and the one a confirmation uses. The vendor-derived trailing_twelve_months rows
-- are excluded (the reader computes TTM from quarters).
--
-- When the lane starts and the file takes its number: add statement_fact, statement_seen and
-- statement_capture to tests/unit/test_single_writer_registry.py (that test only accepts tables a
-- numbered migration creates), then the writer's registry entries and the layer-map rows below.
-- Append only (UPDATE, DELETE and TRUNCATE raise). Single writer: services/statement_fact_writer.py.
-- Plain Postgres, no hypertable (about 1.5M keys), so no VACUUM clause.

BEGIN;

CREATE TABLE statement_capture (
    kind text NOT NULL CHECK (kind IN ('income', 'balance_sheet', 'cash_flow')),
    capture_id text NOT NULL CHECK (capture_id ~ '^[0-9]{8}$'),
    records integer NOT NULL CHECK (records >= 0),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, capture_id)
);

COMMENT ON TABLE statement_capture IS
    'The statement captures of each kind and their record counts (draft): the capture set a '
    'point-in-time read names. Append-only. Single writer: StatementFactWriter.';

CREATE TABLE statement_fact (
    kind text NOT NULL CHECK (kind IN ('income', 'balance_sheet', 'cash_flow')),
    cik text NOT NULL CHECK (cik <> ''),
    period_end date NOT NULL,
    timeframe text NOT NULL CHECK (timeframe <> ''),
    fiscal_year integer NOT NULL,
    fiscal_quarter integer NOT NULL,
    lines_hash text NOT NULL CHECK (lines_hash ~ '^[0-9a-f]{64}$'),
    usable_hash text NOT NULL CHECK (usable_hash ~ '^[0-9a-f]{64}$'),
    filing_date date NOT NULL,
    first_capture_id text NOT NULL CHECK (first_capture_id ~ '^[0-9]{8}$'),
    lines jsonb NOT NULL,
    excluded_lines jsonb NOT NULL,
    labels jsonb NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, cik, period_end, timeframe, fiscal_year, fiscal_quarter, lines_hash)
);

COMMENT ON TABLE statement_fact IS
    'Massive statement lines, one row per distinct value set of a key (draft); excluded_lines '
    '(shares, EPS) never leave through statement_fact_pit. Append-only. Single writer: '
    'StatementFactWriter.';

CREATE TABLE statement_seen (
    kind text NOT NULL,
    cik text NOT NULL,
    period_end date NOT NULL,
    timeframe text NOT NULL,
    fiscal_year integer NOT NULL,
    fiscal_quarter integer NOT NULL,
    capture_id text NOT NULL,
    lines_hash text NOT NULL,
    usable_hash text NOT NULL,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (kind, cik, period_end, timeframe, fiscal_year, fiscal_quarter, capture_id),
    FOREIGN KEY (kind, capture_id) REFERENCES statement_capture (kind, capture_id),
    FOREIGN KEY (kind, cik, period_end, timeframe, fiscal_year, fiscal_quarter, lines_hash)
        REFERENCES statement_fact (kind, cik, period_end, timeframe, fiscal_year, fiscal_quarter, lines_hash)
);

CREATE INDEX statement_seen_kind_capture ON statement_seen (kind, capture_id);

COMMENT ON TABLE statement_seen IS
    'One row per (key, capture): the value set the capture served (draft). Append-only. '
    'Single writer: StatementFactWriter.';

CREATE FUNCTION statement_fact_pit(as_of text)
RETURNS TABLE (
    kind text, cik text, period_end date, timeframe text, fiscal_year integer,
    fiscal_quarter integer, filing_date date, available_at_forward timestamptz,
    forward_capture_id text, captures_seen integer, lines jsonb
)
LANGUAGE sql STABLE AS $$
    WITH n AS (
        SELECT c.kind, c.capture_id,
               count(*) OVER (PARTITION BY c.kind ORDER BY c.capture_id) AS ordinal
          FROM statement_capture c WHERE c.capture_id <= as_of
    ),
    per_key AS (
        SELECT s.kind, s.cik, s.period_end, s.timeframe, s.fiscal_year, s.fiscal_quarter,
               min(s.capture_id) AS first_seen, count(*) AS seen,
               count(DISTINCT s.usable_hash) AS value_sets,
               (array_agg(s.usable_hash))[1] AS usable_hash
          FROM statement_seen s
         WHERE s.capture_id <= as_of AND s.timeframe <> 'trailing_twelve_months'
         GROUP BY 1, 2, 3, 4, 5, 6
    ),
    stable AS (
        SELECT p.* FROM per_key p
          JOIN n ON n.kind = p.kind AND n.capture_id = p.first_seen
         WHERE p.value_sets = 1 AND p.seen >= 2
           AND p.seen = (SELECT max(ordinal) FROM n WHERE n.kind = p.kind) - n.ordinal + 1
    )
    SELECT DISTINCT ON (k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year, k.fiscal_quarter)
           k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year, k.fiscal_quarter,
           f.filing_date,
           (to_date(k.first_seen, 'YYYYMMDD') + 1)::timestamp AT TIME ZONE 'America/New_York',
           k.first_seen, k.seen::integer, f.lines
      FROM stable k
      JOIN statement_fact f
        ON (f.kind, f.cik, f.period_end, f.timeframe, f.fiscal_year, f.fiscal_quarter, f.usable_hash)
         = (k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year, k.fiscal_quarter, k.usable_hash)
     ORDER BY k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year, k.fiscal_quarter,
              f.first_capture_id
$$;

COMMENT ON FUNCTION statement_fact_pit(text) IS
    'Stable keys as of capture as_of, per kind (draft): one usable value set seen in every capture '
    'of its kind since its first, at least two captures. available_at_forward is the end of the '
    'date of the first capture that served the value set; filing_date is the historical basis '
    '(exploratory). Shares and EPS are not returned. A counted read records as_of.';

CREATE OR REPLACE FUNCTION statement_insert_only()
RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION '% is insert only: % is not allowed', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'check_violation';
END;
$$;

CREATE TRIGGER trg_statement_fact_insert_only
    BEFORE UPDATE OR DELETE ON statement_fact
    FOR EACH ROW EXECUTE FUNCTION statement_insert_only();
CREATE TRIGGER trg_statement_fact_no_truncate
    BEFORE TRUNCATE ON statement_fact
    FOR EACH STATEMENT EXECUTE FUNCTION statement_insert_only();
CREATE TRIGGER trg_statement_capture_insert_only
    BEFORE UPDATE OR DELETE ON statement_capture
    FOR EACH ROW EXECUTE FUNCTION statement_insert_only();
CREATE TRIGGER trg_statement_capture_no_truncate
    BEFORE TRUNCATE ON statement_capture
    FOR EACH STATEMENT EXECUTE FUNCTION statement_insert_only();
CREATE TRIGGER trg_statement_seen_insert_only
    BEFORE UPDATE OR DELETE ON statement_seen
    FOR EACH ROW EXECUTE FUNCTION statement_insert_only();
CREATE TRIGGER trg_statement_seen_no_truncate
    BEFORE TRUNCATE ON statement_seen
    FOR EACH STATEMENT EXECUTE FUNCTION statement_insert_only();

COMMIT;

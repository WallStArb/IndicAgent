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
-- statement_fact_pit(as_of) returns the stable keys as of that capture, usable lines only, on two
-- bases (a basis column) and with two dates, never one. filing_date is the historical basis (the reader turns it into the open
-- of the next NYSE session; exploratory use only, labelled so). available_at_forward is the end
-- of the date of the first capture that served the key's stable value set, the only honest
-- as-known date and the one a confirmation uses. The vendor-derived trailing_twelve_months rows
-- are excluded (the reader computes TTM from quarters).
--
-- When the lane starts and the file takes its number: add statement_fact, statement_seen and
-- statement_capture to tests/unit/test_single_writer_registry.py (that test only accepts tables a
-- numbered migration creates), then the writer's registry entries and the layer-map rows below.
-- Config seed (below): infra.statement_fact.max_record_drop_share, the loud check on a capture
-- that serves fewer records than its predecessor.
--
-- Accepted known issues (review of 2026-12-05; lead e2's ruling is to record them here and fix
-- them when the lane starts):
-- 1. Loading an older capture after newer ones leaves statement_fact.first_capture_id wrong: the
--    insert's DO NOTHING keeps the later id. statement_fact_pit is unaffected (it reads
--    statement_seen). Load captures oldest first.
-- 2. A value of -0.0 hashes differently from 0.0 (improbable).
-- 3. Freshly loaded tables are not analyzed: on the four real captures (about 1.5M keys) one
--    statement_fact_pit call ran past 17 minutes inside the load transaction, and 49 to 83
--    seconds per call after ANALYZE (rehearsal 2026-12-05). The writer ANALYZEs the three
--    tables after its apply commit; a caller that drives build_and_write directly (the
--    rehearsal, the fixture test) must ANALYZE itself.
--
-- Append only (UPDATE, DELETE and TRUNCATE raise). Single writer: services/statement_fact_writer.py.
-- Plain Postgres, no hypertable (about 1.5M keys), so no VACUUM clause.

BEGIN;

CREATE TABLE statement_capture (
    kind text NOT NULL CHECK (kind IN ('income', 'balance_sheet', 'cash_flow')),
    capture_id text NOT NULL CHECK (capture_id ~ '^[0-9]{8}$'),
    records integer NOT NULL CHECK (records >= 0),
    fields text[] NOT NULL,
    status text NOT NULL CHECK (status IN ('ok', 'empty')),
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
    basis text, kind text, cik text, period_end date, timeframe text, fiscal_year integer,
    fiscal_quarter integer, filing_date date, available_at_forward timestamptz,
    forward_capture_id text, captures_seen integer, lines jsonb
)
LANGUAGE plpgsql STABLE AS $$
BEGIN
    IF as_of IS NULL OR as_of !~ '^[0-9]{8}$' THEN
        RAISE EXCEPTION 'as_of must be a capture id (YYYYMMDD), got %', as_of;
    END IF;
    RETURN QUERY
    WITH n AS (
        SELECT c.kind, c.capture_id,
               row_number() OVER (PARTITION BY c.kind ORDER BY c.capture_id)::int AS ordinal
          FROM statement_capture c WHERE c.capture_id <= as_of AND c.status = 'ok'
    ),
    last AS (SELECT n.kind, max(n.ordinal) AS last_ord FROM n GROUP BY n.kind),
    obs AS (
        SELECT s.kind, s.cik, s.period_end, s.timeframe, s.fiscal_year, s.fiscal_quarter,
               s.capture_id, s.usable_hash, n.ordinal
          FROM statement_seen s JOIN n ON n.kind = s.kind AND n.capture_id = s.capture_id
         WHERE s.timeframe <> 'trailing_twelve_months'
    ),
    -- historical basis: one value set in every capture since the key's first, at least two
    hist AS (
        SELECT o.kind, o.cik, o.period_end, o.timeframe, o.fiscal_year, o.fiscal_quarter,
               min(o.ordinal) AS first_ord, count(*)::int AS seen,
               (array_agg(o.usable_hash))[1] AS usable_hash
          FROM obs o GROUP BY 1, 2, 3, 4, 5, 6
        HAVING count(DISTINCT o.usable_hash) = 1 AND count(*) >= 2
    ),
    hist_ok AS (
        SELECT h.* FROM hist h JOIN last l ON l.kind = h.kind
         WHERE h.seen = l.last_ord - h.first_ord + 1
    ),
    -- forward basis: the value set of the newest capture, carried by the trailing run of
    -- consecutive captures, at least two; its first capture is the honest as-known date
    fin AS (
        SELECT o.kind, o.cik, o.period_end, o.timeframe, o.fiscal_year, o.fiscal_quarter,
               o.usable_hash
          FROM obs o JOIN last l ON l.kind = o.kind AND l.last_ord = o.ordinal
    ),
    ranked AS (
        SELECT o.kind, o.cik, o.period_end, o.timeframe, o.fiscal_year, o.fiscal_quarter,
               o.usable_hash, o.ordinal, l.last_ord,
               row_number() OVER (PARTITION BY o.kind, o.cik, o.period_end, o.timeframe,
                                  o.fiscal_year, o.fiscal_quarter ORDER BY o.ordinal DESC)::int AS rn
          FROM obs o
          JOIN fin f ON (f.kind, f.cik, f.period_end, f.timeframe, f.fiscal_year, f.fiscal_quarter,
                         f.usable_hash)
                      = (o.kind, o.cik, o.period_end, o.timeframe, o.fiscal_year, o.fiscal_quarter,
                         o.usable_hash)
          JOIN last l ON l.kind = o.kind
    ),
    fwd AS (
        SELECT r.kind, r.cik, r.period_end, r.timeframe, r.fiscal_year, r.fiscal_quarter,
               r.usable_hash, min(r.ordinal) AS first_ord, count(*)::int AS seen
          FROM ranked r WHERE r.ordinal + r.rn - 1 = r.last_ord
         GROUP BY 1, 2, 3, 4, 5, 6, 7
        HAVING count(*) >= 2
    ),
    picked AS (
        SELECT 'historical'::text AS basis, h.kind, h.cik, h.period_end, h.timeframe, h.fiscal_year,
               h.fiscal_quarter, h.usable_hash, h.first_ord, h.seen FROM hist_ok h
        UNION ALL
        SELECT 'forward'::text, w.kind, w.cik, w.period_end, w.timeframe, w.fiscal_year,
               w.fiscal_quarter, w.usable_hash, w.first_ord, w.seen FROM fwd w
    )
    SELECT DISTINCT ON (k.basis, k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year,
                        k.fiscal_quarter)
           k.basis, k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year, k.fiscal_quarter,
           f.filing_date,
           (to_date(c.capture_id, 'YYYYMMDD') + 1)::timestamp AT TIME ZONE 'America/New_York',
           c.capture_id, k.seen, f.lines
      FROM picked k
      JOIN n c ON c.kind = k.kind AND c.ordinal = k.first_ord
      JOIN statement_fact f
        ON (f.kind, f.cik, f.period_end, f.timeframe, f.fiscal_year, f.fiscal_quarter, f.usable_hash)
         = (k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year, k.fiscal_quarter, k.usable_hash)
     ORDER BY k.basis, k.kind, k.cik, k.period_end, k.timeframe, k.fiscal_year, k.fiscal_quarter,
              f.first_capture_id;
END;
$$;

COMMENT ON FUNCTION statement_fact_pit(text) IS
    'Point-in-time statement keys as of capture as_of (draft), usable lines only, with a basis '
    'column. historical: one value set in every capture of the key''s kind since its first, at '
    'least two (strict: a restated value dated at its old filing_date would be lookahead; '
    'filing_date is the exploratory availability basis). forward: the value set of the newest '
    'capture, carried by the trailing run of captures, at least two; available_at_forward is the '
    'end of the date of that run''s first capture, so a restater re-enters with an honest date. '
    'Empty captures are excluded from the ordinal. Shares and EPS are not returned. A counted '
    'read records as_of and the basis.';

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

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description) VALUES
    ('infra.statement_fact.max_record_drop_share', 'float', '0.02', '0.0', '1.0',
     '[initial_estimate] Largest share by which a statement capture may serve fewer records than the previous capture of its kind before StatementFactWriter raises (a truncated capture that still answers HTTP 200). Raised past only by an acknowledged run. Not an ML learning target.')
ON CONFLICT (config_key) DO NOTHING;
INSERT INTO config_state (config_key, config_value, version) VALUES
    ('infra.statement_fact.max_record_drop_share', '0.02', 1)
ON CONFLICT (config_key) DO NOTHING;
INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason) VALUES
    (NOW(), 'infra.statement_fact.max_record_drop_share', 1, '0.02', 'migration_draft_statement_fact', 'Initial value [initial_estimate]')
ON CONFLICT DO NOTHING;

COMMIT;

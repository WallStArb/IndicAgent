-- Migration 718: distribution_event, distributions in kind (todo 516)
--
-- A holder of the parent receives a security other than cash or more of the same share: a
-- spin-off (the main case), warrants, or another company's shares. It is not a split: the share
-- count does not change and no stored price is rescaled, so it has a table of its own and no
-- split reader can see it (lead ruling 2027-01-01, reversing the 2026-12-23 plan of a type on
-- corporate_action; five readers of that base table would have taken a row for a split).
--
-- distributed is the child's symbol, or its identifier when it has none here.
-- value_yield is q * C(T) / P(T-1) (docs/plans/2027-01-01-distribution-in-kind-value-rule.md);
-- without one, unknown_reason says why and the research reader breaks the name's series there.
-- Append-only with the supersede and void shape of corporate_action.

BEGIN;

CREATE TABLE IF NOT EXISTS distribution_event (
    distribution_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    symbol text NOT NULL REFERENCES instruments(symbol) ON DELETE RESTRICT,
    distributed text NOT NULL
        CONSTRAINT ck_distribution_event_distributed CHECK (distributed <> ''),
    event_type text NOT NULL
        CONSTRAINT ck_distribution_event_type
        CHECK (event_type IN ('spin_off', 'warrant', 'other_security', 'void')),
    ex_date date NOT NULL,
    value_yield double precision
        CONSTRAINT ck_distribution_event_yield CHECK (value_yield > 0 AND value_yield < 1),
    unknown_reason text,
    inferred_by text NOT NULL
        CONSTRAINT ck_distribution_event_inferred_by CHECK (inferred_by IN ('operator')),
    detail jsonb NOT NULL
        CONSTRAINT ck_distribution_event_detail CHECK (jsonb_typeof(detail) = 'object'),
    recorded_at timestamptz NOT NULL DEFAULT now(),
    supersedes uuid REFERENCES distribution_event(distribution_id),
    CONSTRAINT ck_distribution_event_value_or_reason CHECK (
        event_type = 'void' OR (value_yield IS NULL) <> (unknown_reason IS NULL)),
    CONSTRAINT ck_distribution_event_void_supersedes CHECK (
        event_type <> 'void' OR supersedes IS NOT NULL)
);

COMMENT ON TABLE distribution_event IS
    'Distributions in kind (spin-offs, warrants, other securities), migration 718. Not a split: '
    'no split reader may use it, and no stored bar is rescaled from it. value_yield is the '
    'distributed value over the parent''s prior close; NULL has an unknown_reason and is never '
    'zero. Permanent: corrections are new rows with supersedes; a void row retracts.';

CREATE INDEX IF NOT EXISTS idx_distribution_event_symbol_date
    ON distribution_event (symbol, ex_date);

CREATE UNIQUE INDEX IF NOT EXISTS uq_distribution_event_supersedes
    ON distribution_event (supersedes) WHERE supersedes IS NOT NULL;

-- One original row per event: a load run twice cannot count a distribution twice, since the values
-- of the rows on one day add. A correction supersedes, and keeps the event it corrects; a wrong
-- date or child is a void row and a new original.
CREATE UNIQUE INDEX IF NOT EXISTS uq_distribution_event_event
    ON distribution_event (symbol, ex_date, distributed) WHERE supersedes IS NULL;

CREATE OR REPLACE FUNCTION distribution_event_same_event()
RETURNS TRIGGER AS $$
BEGIN
    IF NEW.supersedes IS NOT NULL AND NOT EXISTS (
        SELECT 1 FROM distribution_event d
         WHERE d.distribution_id = NEW.supersedes AND d.symbol = NEW.symbol
           AND d.ex_date = NEW.ex_date AND d.distributed = NEW.distributed) THEN
        RAISE EXCEPTION 'a superseding distribution_event row keeps symbol, ex_date and distributed'
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_distribution_event_same_event ON distribution_event;
CREATE TRIGGER trg_distribution_event_same_event
    BEFORE INSERT ON distribution_event
    FOR EACH ROW EXECUTE FUNCTION distribution_event_same_event();

CREATE OR REPLACE FUNCTION distribution_event_append_only()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION '% is append-only: % is not allowed', TG_TABLE_NAME, TG_OP
        USING ERRCODE = 'check_violation';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_distribution_event_append_only ON distribution_event;
CREATE TRIGGER trg_distribution_event_append_only
    BEFORE UPDATE OR DELETE ON distribution_event
    FOR EACH ROW EXECUTE FUNCTION distribution_event_append_only();

DROP TRIGGER IF EXISTS trg_distribution_event_no_truncate ON distribution_event;
CREATE TRIGGER trg_distribution_event_no_truncate
    BEFORE TRUNCATE ON distribution_event
    FOR EACH STATEMENT EXECUTE FUNCTION distribution_event_append_only();

CREATE OR REPLACE VIEW distribution_event_current AS
SELECT d.*
FROM distribution_event d
WHERE d.event_type <> 'void'
  AND NOT EXISTS (
    SELECT 1 FROM distribution_event newer WHERE newer.supersedes = d.distribution_id
);

COMMENT ON VIEW distribution_event_current IS
    'distribution_event rows that no later row supersedes, void rows excluded (migration 718).';

GRANT INSERT, SELECT ON distribution_event TO bar_derivation_writer;
GRANT SELECT ON distribution_event_current TO bar_derivation_writer;
REVOKE UPDATE, DELETE, TRUNCATE ON distribution_event FROM PUBLIC;

COMMIT;

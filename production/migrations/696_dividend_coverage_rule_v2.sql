-- 696: gap reasons and rule id of the second Massive dividend coverage rule.
--
-- Rule massive-dividend-coverage-v2 (docs/plans/2026-12-24-dividend-data-fix.md,
-- src/intelligence/bars/massive_dividends_v2.py) marks days unknown for causes the first rule
-- did not have. The source label stays 'massive'; rule_id tells the two rules' claims apart and
-- needs no constraint change (migration 608 requires it to be non-empty). No row changes here:
-- deleting the wrong-owner and halved rows and loading v2 is the plan's step 5.
--
-- Plain table, no hypertable, no compressed column change, so no VACUUM clause.
--
-- Rollback (only while no gap row carries a new reason; with v2 rows, restore the saved v1 rows
-- first):
--   BEGIN;
--   ALTER TABLE dividend_event_coverage_gap
--       DROP CONSTRAINT dividend_event_coverage_gap_reasons_check,
--       ADD CONSTRAINT dividend_event_coverage_gap_reasons_check CHECK (
--           cardinality(reasons) > 0
--           AND reasons <@ ARRAY['cadence_gap', 'span_gap', 'dropped_ex_date']::text[]);
--   COMMIT;
--   (and the two comments as in migration 608)

BEGIN;

ALTER TABLE dividend_event_coverage_gap
    DROP CONSTRAINT dividend_event_coverage_gap_reasons_check,
    ADD CONSTRAINT dividend_event_coverage_gap_reasons_check CHECK (
        cardinality(reasons) > 0
        AND reasons <@ ARRAY[
            'cadence_gap', 'span_gap', 'dropped_ex_date', 'declared_after_ex_date',
            'ambiguous_owner', 'overdue_window', 'unproven_group', 'statement_veto'
        ]::text[]
    );

COMMENT ON TABLE dividend_event_coverage_gap IS
    'Holes inside a source''s dividend_event_coverage span (migrations 608, 696): a date in '
    '[gap_from, gap_to] is unknown for that source even though it lies inside the span. Holes '
    'are disjoint; overlapping causes merge into one row listing every reason. Both rules: '
    'span_gap (days between two ticker spans of the name), dropped_ex_date (an ex-date the '
    'writer could not store: non-USD, no positive amount, conflicting amounts, no prior close). '
    'Rule massive-dividend-coverage-v1 only: cadence_gap (two consecutive ex-dates further apart '
    'than the rule allows). Rule massive-dividend-coverage-v2 only: declared_after_ex_date; '
    'ambiguous_owner (a record filed under a reused ticker that may be this name''s); '
    'overdue_window (1.25 to 2.25 past payment intervals after the last event); unproven_group '
    '(no event, in a security type, era and state that did not pass validation); statement_veto '
    '(from the filing date of a cash flow statement showing common dividends in a year with no '
    'listed event). Only massive writes gaps. Single writer: services/dividend_event_writer.py, '
    'which replaces a symbol''s gaps with its coverage row.';

COMMENT ON COLUMN dividend_event_coverage.rule_id IS
    'massive only: the coverage rule that built the claim: massive-dividend-coverage-v1 '
    '(massive_dividends.RULE_ID) or massive-dividend-coverage-v2 (massive_dividends_v2.RULE_ID).';

COMMIT;

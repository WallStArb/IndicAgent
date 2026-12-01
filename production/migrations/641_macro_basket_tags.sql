-- 641: the macro basket becomes ITR data (todo 475, design logs/lead/design-475.md, approved by lead 2026-12-01).
--
-- The daily macro builders read six reference instruments by role (equity, long_rate, short_rate, inflation_linked,
-- high_yield, investment_grade). Until now the six tickers were constants in kernels/macro.py. Membership is now one
-- human row of instrument_tags per role, tag macro_basket_<role>, read once at the builder edge as of the run horizon
-- (features/macro_basket.py: refuses a missing role, a role with two members, an instrument in two roles, or a member
-- without enough 1d history). Seeded with exactly the six instruments the constants named, so the stored values do not
-- move. valid_from is 2000-01-01 UTC, not now(): the reader is point in time, and a run horizon before the migration
-- date would otherwise see no member. Definitional tags (measurement_type 'definitional') are never measured by
-- TagCalibrator. The basket enters every unit's input digest, so a changed member re-keys the units that read it.
-- Idempotent. Lands before --new-run with the code (a unit key moves with the code key). No table is rewritten, so no
-- VACUUM is owed.
-- Reverse: DELETE FROM instrument_tags WHERE tag LIKE 'macro_basket_%'; DELETE FROM tag_vocabulary WHERE tag LIKE
-- 'macro_basket_%'; and restore the constants (the code change reverts with this migration).

BEGIN;

INSERT INTO tag_vocabulary (tag, category, description, measurement_type)
VALUES
    ('macro_basket_equity', 'signal_role', 'Macro basket role: the equity market reference whose daily returns the cross-asset and beta builders read (todo 475). Exactly one active member.', 'definitional'),
    ('macro_basket_long_rate', 'signal_role', 'Macro basket role: the long-duration Treasury reference (rate beta, flight to quality, stock-bond correlation). Exactly one active member.', 'definitional'),
    ('macro_basket_short_rate', 'signal_role', 'Macro basket role: the short-duration Treasury reference (yield slope). Exactly one active member.', 'definitional'),
    ('macro_basket_inflation_linked', 'signal_role', 'Macro basket role: the inflation-linked Treasury reference (inflation-linked versus nominal long rate). Exactly one active member.', 'definitional'),
    ('macro_basket_high_yield', 'signal_role', 'Macro basket role: the high-yield credit reference (credit spread proxy). Exactly one active member.', 'definitional'),
    ('macro_basket_investment_grade', 'signal_role', 'Macro basket role: the investment-grade credit reference (credit spread proxy). Exactly one active member.', 'definitional')
ON CONFLICT (tag) DO NOTHING;

INSERT INTO instrument_tags (symbol, tag, weight, source, valid_from)
SELECT v.symbol, v.tag, 1.0, 'human', TIMESTAMPTZ '2000-01-01 00:00:00+00'
FROM (VALUES
    ('SPY', 'macro_basket_equity'),
    ('TLT', 'macro_basket_long_rate'),
    ('SHY', 'macro_basket_short_rate'),
    ('TIP', 'macro_basket_inflation_linked'),
    ('HYG', 'macro_basket_high_yield'),
    ('LQD', 'macro_basket_investment_grade')
) AS v(symbol, tag)
WHERE EXISTS (SELECT 1 FROM instruments i WHERE i.symbol = v.symbol)
ON CONFLICT (symbol, tag) DO NOTHING;

COMMIT;

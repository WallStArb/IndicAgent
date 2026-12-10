-- 669: leveraged and inverse ETF tags for the pair legs (todo 766 part 2; idea doc docs/ideas/leveraged-etf-pair-decay.md).
--
-- Two definitional exposure tags in the instrument tag registry, set as human rows, never measured or expired by
-- TagCalibrator:
--   leveraged  the fund's daily target multiple of its index has an absolute value above 1 (prospectus fact).
--   inverse    the fund's daily target multiple is negative.
-- An inverse 3x fund carries both rows. A fund at 1.5x (UVXY) carries leveraged only; a fund at -0.5x (SVXY) carries
-- inverse only. The claim is about the fund as it stands in its current prospectus; funds changed their multiple over
-- time (UVXY 2x to 1.5x and SVXY -1x to -0.5x, both effective 2018-02-27), recorded in evidence.factor_history.
-- Each row's evidence JSON holds the stated source, the signed leverage_factor (current), the partner (the base
-- symbol of the mirror fund the idea doc pairs it with; null where none) and, where it changed, factor_history.
--
-- A fund is not one instrument: after a vendor FIGI change the pit-anchor map starts a successor instrument named
-- SYM~<key> and the bare symbol ends (todo 766 part 1). The rows attach to every instrument of the fund, resolved by
-- split_part(symbol, '~', 1) = the fund's ticker. The one exception is the bare symbol where it is a different
-- security (SDS and TZA: 2003 to 2005 common stocks, symbol reuse), flagged include_bare = false in the data below.
-- A successor instrument created after this migration is not tagged by it; a later migration or a tag-registry write
-- adds the row (reading is by tag, so no code names a ticker).
--
-- Facts below are the prospectus multiples as the author recalls them, not fetched from the prospectuses; the owner
-- or the independent review confirms each row against the fund documents before this applies.
-- valid_from is 2000-01-01 UTC, as in 641: the claim is structural and a read as of an earlier date must see it.
-- Pure INSERT, no DDL, idempotent (ON CONFLICT DO NOTHING; an existing human or empirical row is never overwritten).
-- No table is rewritten, so no VACUUM is owed. Reverse: DELETE FROM instrument_tags WHERE tag IN ('leveraged',
-- 'inverse'); DELETE FROM tag_vocabulary WHERE tag IN ('leveraged', 'inverse');

BEGIN;

INSERT INTO tag_vocabulary (tag, category, description, measurement_type)
VALUES
    ('leveraged', 'exposure', 'Daily-reset fund whose target multiple of its index has an absolute value above 1 (a prospectus fact, not a measured beta). The signed multiple, the partner fund and the source are in the row evidence. A permanent human claim; never measured or auto-expired. Pair strategies read it with inverse (todo 766).', 'definitional'),
    ('inverse', 'exposure', 'Daily-reset fund whose target multiple of its index is negative (a prospectus fact, not a measured beta). The signed multiple, the partner fund and the source are in the row evidence. A permanent human claim; never measured or auto-expired. An inverse leveraged fund carries both inverse and leveraged (todo 766).', 'definitional')
ON CONFLICT (tag) DO NOTHING;

WITH fund(ticker, include_bare, factor, partner, history, source) AS (
    VALUES
    ('TQQQ', true,  3.0, 'SQQQ', NULL, 'ProShares UltraPro QQQ prospectus: 3x daily Nasdaq-100'),
    ('SQQQ', true, -3.0, 'TQQQ', NULL, 'ProShares UltraPro Short QQQ prospectus: -3x daily Nasdaq-100'),
    ('UPRO', true,  3.0, 'SPXU', NULL, 'ProShares UltraPro S&P500 prospectus: 3x daily S&P 500'),
    ('SPXU', true, -3.0, 'UPRO', NULL, 'ProShares UltraPro Short S&P500 prospectus: -3x daily S&P 500'),
    ('SPXS', true, -3.0, 'UPRO', NULL, 'Direxion Daily S&P 500 Bear 3X prospectus: -3x daily S&P 500'),
    ('SDS',  false, -2.0, 'SSO', NULL, 'ProShares UltraShort S&P500 prospectus: -2x daily S&P 500 (the bare SDS symbol is a 2003 to 2005 stock)'),
    ('SSO',  true,  2.0, 'SDS', NULL, 'ProShares Ultra S&P500 prospectus: 2x daily S&P 500'),
    ('SOXL', true,  3.0, 'SOXS', NULL, 'Direxion Daily Semiconductor Bull 3X prospectus: 3x daily semiconductor index'),
    ('SOXS', true, -3.0, 'SOXL', NULL, 'Direxion Daily Semiconductor Bear 3X prospectus: -3x daily semiconductor index'),
    ('FAS',  true,  3.0, 'FAZ', NULL, 'Direxion Daily Financial Bull 3X prospectus: 3x daily financial services index'),
    ('FAZ',  true, -3.0, 'FAS', NULL, 'Direxion Daily Financial Bear 3X prospectus: -3x daily financial services index'),
    ('TNA',  true,  3.0, 'TZA', NULL, 'Direxion Daily Small Cap Bull 3X prospectus: 3x daily Russell 2000'),
    ('TZA',  false, -3.0, 'TNA', NULL, 'Direxion Daily Small Cap Bear 3X prospectus: -3x daily Russell 2000 (the bare TZA symbol is a 2003 to 2005 stock)'),
    ('LABU', true,  3.0, 'LABD', NULL, 'Direxion Daily S&P Biotech Bull 3X prospectus: 3x daily biotech index'),
    ('LABD', true, -3.0, 'LABU', NULL, 'Direxion Daily S&P Biotech Bear 3X prospectus: -3x daily biotech index'),
    ('TMF',  true,  3.0, 'TMV', NULL, 'Direxion Daily 20+ Year Treasury Bull 3X prospectus: 3x daily long Treasury index'),
    ('TMV',  true, -3.0, 'TMF', NULL, 'Direxion Daily 20+ Year Treasury Bear 3X prospectus: -3x daily long Treasury index'),
    ('UVXY', true,  1.5, 'SVXY', '[{"to": "2018-02-26", "factor": 2.0}, {"from": "2018-02-27", "factor": 1.5}]', 'ProShares Ultra VIX Short-Term Futures prospectus: 1.5x daily short-term VIX futures index (2x before 2018-02-27); not an exact mirror of SVXY'),
    ('SVXY', true, -0.5, 'UVXY', '[{"to": "2018-02-26", "factor": -1.0}, {"from": "2018-02-27", "factor": -0.5}]', 'ProShares Short VIX Short-Term Futures prospectus: -0.5x daily short-term VIX futures index (-1x before 2018-02-27); not an exact mirror of UVXY')
),
members AS (
    SELECT i.symbol, f.ticker, f.factor, f.partner, f.history, f.source
    FROM fund f
    JOIN instruments i
      ON split_part(i.symbol, '~', 1) = f.ticker
     AND (f.include_bare OR i.symbol <> f.ticker)
),
claims AS (
    SELECT m.symbol, 'leveraged' AS tag, m.ticker, m.factor, m.partner, m.history, m.source FROM members m WHERE abs(m.factor) > 1
    UNION ALL
    SELECT m.symbol, 'inverse', m.ticker, m.factor, m.partner, m.history, m.source FROM members m WHERE m.factor < 0
)
INSERT INTO instrument_tags (symbol, tag, weight, source, valid_from, evidence)
SELECT c.symbol, c.tag, 1.0, 'human', TIMESTAMPTZ '2000-01-01 00:00:00+00',
       jsonb_strip_nulls(jsonb_build_object(
           'reason', 'todo 766 part 2, leveraged ETF pair legs',
           'fund_ticker', c.ticker,
           'leverage_factor', c.factor,
           'partner', c.partner,
           'factor_history', c.history::jsonb,
           'source', c.source))
FROM claims c
ON CONFLICT (symbol, tag) DO NOTHING;

COMMIT;

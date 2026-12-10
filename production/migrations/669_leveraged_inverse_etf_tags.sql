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
-- Verification (2026-12-10): the evidence field verified is true only where a primary source was read: the ProShares and
-- Direxion pages and the SEC 8-K for UVXY and SVXY (peer fact-check, 2026-12-09), and the SEC 497K summary prospectuses
-- of FAS, FAZ, TNA, SPXS, SOXS, TZA (2024 filing), LABD and TMV (read 2026-12-10; multiple and index as the filing
-- words them; inception dates not read, so valid_from stays the first bar). Every row ships verified true.
-- Reverse splits found in filings (ratio, after the close of the date; no split changes a multiple): SOXS 1:5 2017-04-28,
-- 1:10 2019-06-27, 1:10 2022-03-25, 1:10 2024-04-12, 1:20 2026-03-04, 1:10 2026-07-14; TZA 1:4 2013-04-01, 1:4
-- 2015-09-09, 1:5 2019-06-27, 1:8 2021-03-01, 1:10 2026-07-14; FAZ 1:4 2013-04-01, 1:4 2015-09-09, 1:5 2019-06-27, 1:8
-- 2021-03-01; SPXS 1:5 2013-08-19, 1:5 2017-04-28. Not found in a filing, so not claimed: SPXS, FAZ and LABD 1:10 on
-- 2025-09-26 and TMF 1:20 about 2023-12-04 (secondary only); FAS, TMV and LABD splits were not searched in full.
-- Coverage: the 19 funds of the todo 766 pair set only, not every leveraged or inverse fund (about 348 other ProShares
-- and Direxion tickers, SPXL, QLD, SH, QID and others, stay untagged; a follow-on in todo 766).
-- valid_from is per instrument: its own first 1d bar in market_data_ohlcv_tradeable (read 2026-12-09), or the verified
-- launch date where that is earlier and the instrument is the first one of its ticker; evidence.date_source says which.
-- Pure INSERT, no DDL, idempotent (ON CONFLICT DO NOTHING; an existing human or empirical row is never overwritten).
-- No table is rewritten, so no VACUUM is owed. Reverse: DELETE FROM instrument_tags WHERE tag IN ('leveraged',
-- 'inverse'); DELETE FROM tag_vocabulary WHERE tag IN ('leveraged', 'inverse');

BEGIN;

INSERT INTO tag_vocabulary (tag, category, description, measurement_type)
VALUES
    ('leveraged', 'exposure', 'Daily-reset fund whose target multiple of its index has an absolute value above 1 (a prospectus fact, not a measured beta). A fund at an absolute multiple of 1 or below, such as SVXY at -0.5, does not carry it; that is deliberate, not an omission. The signed multiple, the partner fund and the source are in the row evidence. A permanent human claim; never measured or auto-expired. Coverage is the todo 766 pair set only (19 funds), not every leveraged or inverse fund: about 348 other ProShares and Direxion tickers (SPXL, QLD, SH, QID and others) stay untagged. Pair strategies read it with inverse (todo 766).', 'definitional'),
    ('inverse', 'exposure', 'Daily-reset fund whose target multiple of its index is negative (a prospectus fact, not a measured beta), whatever its absolute size: SVXY at -0.5 carries inverse only, which is deliberate, not an omission. The signed multiple, the partner fund and the source are in the row evidence. A permanent human claim; never measured or auto-expired. An inverse leveraged fund carries both inverse and leveraged. Coverage is the todo 766 pair set only (19 funds), not every leveraged or inverse fund: about 348 other ProShares and Direxion tickers (SPXL, QLD, SH, QID and others) stay untagged (todo 766).', 'definitional')
ON CONFLICT (tag) DO NOTHING;

WITH fund(ticker, include_bare, factor, partner, history, index_name, launch_date, verified, source) AS (
    VALUES
    ('TQQQ', true, 3.0, 'SQQQ', NULL, 'Nasdaq-100', '2010-02-09', true, 'peer fact-check of the ProShares primary source (page not re-read in this pass, no URL recorded)'),
    ('SQQQ', true, -3.0, 'TQQQ', NULL, 'Nasdaq-100', '2010-02-09', true, 'peer fact-check of the ProShares primary source (page not re-read in this pass, no URL recorded)'),
    ('UPRO', true, 3.0, 'SPXU', NULL, 'S&P 500', '2009-06-23', true, 'peer fact-check of the ProShares primary source (page not re-read in this pass, no URL recorded)'),
    ('SPXU', true, -3.0, 'UPRO', NULL, 'S&P 500', '2009-06-23', true, 'peer fact-check of the ProShares primary source (page not re-read in this pass, no URL recorded)'),
    ('SPXS', true, -3.0, 'UPRO', NULL, 'S&P 500', NULL, true, 'SEC 497K filed 2026-02-27 https://www.sec.gov/Archives/edgar/data/1424958/000119312526078569/d82120d497k.htm; daily objective read in the summary prospectus'),
    ('SDS', false, -2.0, 'SSO', NULL, 'S&P 500', '2006-07-11', true, 'peer fact-check of the ProShares primary source (page not re-read in this pass, no URL recorded); the bare SDS symbol is a 2003 to 2005 stock'),
    ('SSO', true, 2.0, 'SDS', NULL, 'S&P 500', '2006-06-19', true, 'peer fact-check of the ProShares primary source (page not re-read in this pass, no URL recorded)'),
    ('SOXL', true, 3.0, 'SOXS', NULL, 'NYSE Semiconductor index (PHLX Semiconductor before 2021-08-25)', NULL, true, 'peer fact-check of the Direxion primary source (page not re-read in this pass, no URL recorded)'),
    ('SOXS', true, -3.0, 'SOXL', NULL, 'NYSE Semiconductor (PHLX Semiconductor before 2021-08-25)', NULL, true, 'SEC 497K filed 2026 https://www.sec.gov/Archives/edgar/data/1424958/000119312526078538/d48414d497k.htm; daily objective read in the summary prospectus'),
    ('FAS', true, 3.0, 'FAZ', NULL, 'Financial Select Sector', NULL, true, 'SEC 497K filed 2026-02-27 https://www.sec.gov/Archives/edgar/data/1424958/000119312526078524/d36113d497k.htm; daily objective read in the summary prospectus'),
    ('FAZ', true, -3.0, 'FAS', NULL, 'Financials Select Sector', NULL, true, 'SEC 497K filed 2026-02-27 https://www.sec.gov/Archives/edgar/data/1424958/000119312526078502/d18585d497k.htm; daily objective read in the summary prospectus'),
    ('TNA', true, 3.0, 'TZA', NULL, 'Russell 2000', NULL, true, 'SEC 497K filed 2026-02-27 https://www.sec.gov/Archives/edgar/data/1424958/000119312526078554/d69000d497k.htm; daily objective read in the summary prospectus'),
    ('TZA', false, -3.0, 'TNA', NULL, 'Russell 2000', NULL, true, 'SEC 497K filed 2024 https://www.sec.gov/Archives/edgar/data/1424958/000119312524050349/d71661d497k.htm; daily objective read in the summary prospectus; the bare TZA symbol is a 2003 to 2005 stock'),
    ('LABU', true, 3.0, 'LABD', NULL, 'S&P Biotechnology Select Industry', '2015-05-28', true, 'peer fact-check of the Direxion primary source (page not re-read in this pass, no URL recorded)'),
    ('LABD', true, -3.0, 'LABU', NULL, 'S&P Biotechnology Select Industry', NULL, true, 'SEC 497K filed 2026 https://www.sec.gov/Archives/edgar/data/1424958/000119312526078614/d671720d497k.htm; daily objective read in the summary prospectus'),
    ('TMF', true, 3.0, 'TMV', NULL, 'ICE U.S. Treasury 20+ Year (NYSE 20 Year Plus before 2016-05-02; the multiple is unchanged)', NULL, true, 'peer fact-check of the Direxion primary source (page not re-read in this pass, no URL recorded)'),
    ('TMV', true, -3.0, 'TMF', NULL, 'ICE U.S. Treasury 20+ Year Bond (NYSE 20 Year Plus until 2016-05-02; the multiple is unchanged)', NULL, true, 'SEC 497K filed 2026 https://www.sec.gov/Archives/edgar/data/1424958/000119312526078626/d287224d497k.htm; daily objective read in the summary prospectus'),
    ('UVXY', true, 1.5, 'SVXY', '[{"to": "2018-02-26", "factor": 2.0}, {"from": "2018-02-27", "factor": 1.5}]', 'S&P 500 VIX Short-Term Futures', '2011-10-03', true, 'SEC 8-K https://sec.gov/Archives/edgar/data/1415311/000119312518059052/d503117d8k.htm; 2x to 1.5x at the close of 2018-02-27; not an exact mirror of SVXY'),
    ('SVXY', true, -0.5, 'UVXY', '[{"to": "2018-02-26", "factor": -1.0}, {"from": "2018-02-27", "factor": -0.5}]', 'S&P 500 VIX Short-Term Futures', '2011-10-03', true, 'SEC 8-K https://sec.gov/Archives/edgar/data/1415311/000119312518059052/d503117d8k.htm; -1x to -0.5x at the close of 2018-02-27; not an exact mirror of UVXY')
),
start(symbol, first_bar, valid_from, date_source) AS (
    VALUES
    ('FAS', DATE '2009-06-30', DATE '2009-06-30', 'first_bar_1d'),
    ('FAZ', DATE '2009-06-30', DATE '2009-06-30', 'first_bar_1d'),
    ('FAZ~00JLM3X5', DATE '2021-03-31', DATE '2021-03-31', 'first_bar_1d'),
    ('LABD', DATE '2015-05-29', DATE '2015-05-29', 'first_bar_1d'),
    ('LABD~099SHGJ5', DATE '2020-08-31', DATE '2020-08-31', 'first_bar_1d'),
    ('LABD~0JZCP1B1', DATE '2018-03-29', DATE '2018-03-29', 'first_bar_1d'),
    ('LABU', DATE '2016-03-31', DATE '2015-05-28', 'verified_launch_date'),
    ('SDS~00PTJG39', DATE '2022-01-31', DATE '2022-01-31', 'first_bar_1d'),
    ('SDS~0JVLBSN8', DATE '2009-06-30', DATE '2009-06-30', 'first_bar_1d'),
    ('SDS~1174610', DATE '2006-07-31', DATE '2006-07-11', 'verified_launch_date'),
    ('SOXL', DATE '2010-03-31', DATE '2010-03-31', 'first_bar_1d'),
    ('SOXS', DATE '2010-04-15', DATE '2010-04-15', 'first_bar_1d'),
    ('SOXS~00QFMLC3', DATE '2022-03-31', DATE '2022-03-31', 'first_bar_1d'),
    ('SPXS', DATE '2012-06-29', DATE '2012-06-29', 'first_bar_1d'),
    ('SPXS~00JLK7V0', DATE '2021-01-29', DATE '2021-01-29', 'first_bar_1d'),
    ('SPXU', DATE '2009-06-30', DATE '2009-06-23', 'verified_launch_date'),
    ('SPXU~00N2ZYJ6', DATE '2021-01-29', DATE '2021-01-29', 'first_bar_1d'),
    ('SQQQ', DATE '2010-02-26', DATE '2010-02-09', 'verified_launch_date'),
    ('SQQQ~00QBB5Z4', DATE '2022-01-31', DATE '2022-01-31', 'first_bar_1d'),
    ('SSO', DATE '2006-06-30', DATE '2006-06-19', 'verified_launch_date'),
    ('SVXY', DATE '2011-10-31', DATE '2011-10-03', 'verified_launch_date'),
    ('SVXY~024TG624', DATE '2018-09-28', DATE '2018-09-28', 'first_bar_1d'),
    ('TMF', DATE '2009-06-30', DATE '2009-06-30', 'first_bar_1d'),
    ('TMV', DATE '2009-06-30', DATE '2009-06-30', 'first_bar_1d'),
    ('TMV~00DW07R9', DATE '2020-04-30', DATE '2020-04-30', 'first_bar_1d'),
    ('TNA', DATE '2009-06-30', DATE '2009-06-30', 'first_bar_1d'),
    ('TQQQ', DATE '2010-02-26', DATE '2010-02-09', 'verified_launch_date'),
    ('TZA~00JLF4M3', DATE '2021-03-31', DATE '2021-03-31', 'first_bar_1d'),
    ('TZA~0B4RCM54', DATE '2009-06-30', DATE '2009-06-30', 'first_bar_1d'),
    ('UPRO', DATE '2009-06-30', DATE '2009-06-23', 'verified_launch_date'),
    ('UVXY', DATE '2012-02-23', DATE '2011-10-03', 'verified_launch_date'),
    ('UVXY~024QY1Y6', DATE '2021-05-28', DATE '2021-05-28', 'first_bar_1d')
),
members AS (
    SELECT i.symbol, f.ticker, f.factor, f.partner, f.history, f.index_name, f.launch_date, f.verified, f.source,
           s.first_bar, s.valid_from, s.date_source
    FROM fund f
    JOIN instruments i
      ON split_part(i.symbol, '~', 1) = f.ticker
     AND (f.include_bare OR i.symbol <> f.ticker)
    JOIN start s ON s.symbol = i.symbol
),
claims AS (
    SELECT m.*, 'leveraged' AS tag FROM members m WHERE abs(m.factor) > 1
    UNION ALL
    SELECT m.*, 'inverse' FROM members m WHERE m.factor < 0
)
INSERT INTO instrument_tags (symbol, tag, weight, source, valid_from, evidence)
SELECT c.symbol, c.tag, 1.0, 'human', c.valid_from::timestamptz,
       jsonb_strip_nulls(jsonb_build_object(
           'reason', 'todo 766 part 2, leveraged ETF pair legs',
           'fund_ticker', c.ticker,
           'leverage_factor', c.factor,
           'partner', c.partner,
           'index', c.index_name,
           'launch_date', c.launch_date,
           'first_bar', c.first_bar,
           'date_source', c.date_source,
           'verified', c.verified,
           'factor_history', c.history::jsonb,
           'source', c.source))
FROM claims c
ON CONFLICT (symbol, tag) DO NOTHING;

COMMIT;

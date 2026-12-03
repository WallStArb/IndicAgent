-- Q2 validation, daily residual prereg 11.5 (rule) and 11.6 (result), run 2026-12-03 by indicagent-61. Read-only on
-- shared tables; session temp tables only. Output: docs/research/2026-12-03-q2-dividend-known-zero.txt
SET statement_timeout = '600s';
CREATE TEMP TABLE ny AS
WITH yc AS (
  SELECT symbol, min(covered_from) cf, max(covered_to) ct FROM dividend_event_coverage WHERE source = 'yahoo' GROUP BY 1
), spans AS (
  SELECT t.symbol, t.valid_from vf, coalesce(t.valid_to, date '2026-11-09') vt
  FROM ticker_event_current t JOIN yc USING (symbol) WHERE t.vendor = 'massive'
), yrs AS (SELECT generate_series(2004, 2025) y)
SELECT DISTINCT s.symbol, y.y
FROM spans s CROSS JOIN yrs y JOIN yc ON yc.symbol = s.symbol
WHERE s.vf <= make_date(y.y, 1, 1) AND s.vt >= make_date(y.y, 12, 31)
  AND yc.cf <= make_date(y.y, 1, 1) AND yc.ct >= make_date(y.y, 12, 31);
CREATE TEMP TABLE ev AS
SELECT symbol, extract(year FROM ex_date)::int y, source, count(*) n, max(amount / nullif(prev_close, 0)) maxy
FROM dividend_events WHERE source IN ('yahoo', 'massive') AND symbol IN (SELECT DISTINCT symbol FROM ny) GROUP BY 1, 2, 3;
SELECT 'name_years', count(*), count(DISTINCT symbol) FROM ny;
WITH m AS (
  SELECT ny.symbol, ny.y, coalesce(yv.n, 0) yn, yv.maxy
  FROM ny
  LEFT JOIN ev mv ON mv.symbol = ny.symbol AND mv.y = ny.y AND mv.source = 'massive'
  LEFT JOIN ev yv ON yv.symbol = ny.symbol AND yv.y = ny.y AND yv.source = 'yahoo'
  WHERE mv.symbol IS NULL
)
SELECT 'massive_no_event', count(*), count(*) FILTER (WHERE yn = 0) agree,
       round(count(*) FILTER (WHERE yn = 0)::numeric / nullif(count(*), 0), 5) share,
       count(*) FILTER (WHERE yn >= 2) recurring, count(*) FILTER (WHERE maxy > 0.10) split_shaped,
       count(DISTINCT symbol) names
FROM m;
\echo disagreeing
WITH m AS (
  SELECT ny.symbol, ny.y, coalesce(yv.n, 0) yn, round(yv.maxy::numeric, 4) maxy
  FROM ny
  LEFT JOIN ev mv ON mv.symbol = ny.symbol AND mv.y = ny.y AND mv.source = 'massive'
  LEFT JOIN ev yv ON yv.symbol = ny.symbol AND yv.y = ny.y AND yv.source = 'yahoo'
  WHERE mv.symbol IS NULL AND coalesce(yv.n, 0) > 0
)
SELECT symbol, y, yn, maxy FROM m ORDER BY yn DESC, maxy DESC NULLS LAST LIMIT 60;

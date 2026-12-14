-- 682: canonical_bar_lineage repeats the volume floor of
-- corporate_actions.rescale_volume. A reverse split's back-adjustment rounded a small share
-- count to 0, so market_data_ohlcv_tradeable dropped a day that traded. The view is 588's with
-- that one expression changed. Apply together with the re-derive of the affected names: between
-- the two, their rows still stored at 0 read lineage_missing.

-- Rollback: re-run migration 588's CREATE OR REPLACE VIEW and its COMMENT.
-- A view only: no bar row is written; no compressed hypertable is touched (no VACUUM owed).

BEGIN;

CREATE OR REPLACE VIEW canonical_bar_lineage AS
SELECT m.symbol,
       m.timeframe,
       m."timestamp",
       d.rule_version,
       o.request_ids,
       d.batch_id,
       d.computed_at AS derived_at
FROM market_data_ohlcv m
-- The raw series behind each canonical (vendor, kind); any other pair matches nothing.
LEFT JOIN (VALUES ('tradier', 'consolidated', 'tradier', 'consolidated'),
                  ('ibkr', 'named', 'ibkr', 'smart_trades'),
                  ('ibkr', 'fallback', 'ibkr', 'smart_trades'),
                  ('alpaca', 'sip_rth', 'alpaca', 'sip_rth'),
                  ('massive', 'sip_flat_adj', 'massive', 'sip_flat'))
    AS src(vendor, kind, raw_vendor, raw_kind)
  ON src.vendor = m.vendor AND src.kind = m.kind
CROSS JOIN LATERAL (
    SELECT COALESCE(split_factor_product(c.factor ORDER BY c.effective_date), 1::float8) AS scale
    FROM corporate_action_current c
    WHERE c.symbol = m.symbol
      AND c.action_type IN ('split', 'reverse_split')
      AND (m."timestamp" AT TIME ZONE 'UTC')::date <= c.effective_date
      AND CASE
          -- d2-v6: the unadjusted Massive series is divided by every market split
          -- (corporate_actions.is_market_split: all but an incumbent route correction).
          WHEN src.raw_vendor = 'massive'
          THEN NOT (c.inferred_by = 'calendar_audit' AND c.detail ? 'rows_file')
          -- d2-v5: an incumbent series by the calendar_audit splits naming it.
          ELSE c.inferred_by = 'calendar_audit'
               AND c.detail->'unadjusted_routes'
                   @> jsonb_build_array(jsonb_build_object('vendor', src.raw_vendor,
                                                           'kind', src.raw_kind))
      END
) s
LEFT JOIN (
    SELECT r.symbol, r."timestamp" AS session_ts, r.vendor, r.kind,
           r.open, r.high, r.low, r.close, r.volume,
           ARRAY[r.request_id] AS request_ids
    FROM ohlcv_raw r
    JOIN ohlcv_request q ON q.request_id = r.request_id
    WHERE r.timeframe = '1d'
      AND ((r.vendor = 'tradier' AND r.kind = 'consolidated')
           OR (r.vendor = 'ibkr' AND r.kind = 'smart_trades'))
      AND q.caller NOT LIKE 'test-%'
    UNION ALL
    SELECT r.symbol,
           ((r."timestamp" AT TIME ZONE 'America/New_York')::date)::timestamp AT TIME ZONE 'UTC',
           r.vendor, r.kind, r.open, r.high, r.low, r.close, r.volume,
           ARRAY[r.request_id]
    FROM ohlcv_raw r
    JOIN ohlcv_load l ON l.load_id = r.load_id
    WHERE r.timeframe = '1d'
      AND ((r.vendor = 'alpaca' AND r.kind = 'sip_rth')
           OR (r.vendor = 'massive' AND r.kind = 'sip_flat'))
      AND l.caller NOT LIKE 'test-%'
) o ON o.symbol = m.symbol
   AND o.session_ts = m."timestamp"
   AND o.vendor = src.raw_vendor
   AND o.kind = src.raw_kind
   AND o.open / s.scale IS NOT DISTINCT FROM m.open
   AND o.high / s.scale IS NOT DISTINCT FROM m.high
   AND o.low / s.scale IS NOT DISTINCT FROM m.low
   AND o.close / s.scale IS NOT DISTINCT FROM m.close
   -- corporate_actions.rescale_volume: a positive raw count never becomes 0.
   AND CASE WHEN o.volume > 0
            THEN GREATEST(floor(o.volume * s.scale + 0.5), 1)
            ELSE floor(o.volume * s.scale + 0.5)
       END::bigint IS NOT DISTINCT FROM m.volume
LEFT JOIN LATERAL (
    SELECT c.rule_version, c.batch_id, c.computed_at
    FROM bar_content_digest c
    WHERE c.symbol = m.symbol
      AND c.timeframe = '1d'
      AND c.range_start <= m."timestamp"
      AND m."timestamp" < c.range_end
    ORDER BY c.range_start DESC, c.computed_at DESC
    LIMIT 1
) d ON true
WHERE m.timeframe = '1d';

COMMENT ON VIEW canonical_bar_lineage IS 'Lineage derived on read (migration 682; 588, 568, 537, 491, 447 before): per canonical 1d bar the request of the raw row with its key and the vendor and kind of its source (tradier consolidated and ibkr named/fallback: the raw row''s ohlcv_request with a non-test caller; alpaca sip_rth and massive sip_flat: the raw row''s ohlcv_load with a non-test caller, on the New York session date) with equal OHLCV after dividing by the split product (a positive raw volume never scales below 1; migration 682) over the bar''s span: for massive sip_flat_adj every market split (all current split rows except a calendar_audit row from a todo 592 operator rows file; d2-v6, todo 600), for every other pair the calendar_audit splits whose unadjusted_routes name the bar''s raw series (d2-v5, todo 587); 1 when none applies; and the rule_version and batch of the bar''s month digest. NULL request_ids = lineage_missing. No writer can exist.';

GRANT SELECT ON canonical_bar_lineage TO bar_derivation_writer;

COMMIT;

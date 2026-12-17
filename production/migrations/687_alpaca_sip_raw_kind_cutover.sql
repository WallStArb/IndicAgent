-- 687: kinds sip_raw and sip_adj, the kind cutover table and split ex_date (todo 770, design
-- logs/lead/770-alpaca-raw-kind-design-1217.md). Inert until a sip_raw row and a cutover record
-- exist and a split row carries ex_date.
--   1. CVR bar_kind: sip_raw (Alpaca SIP asked adjustment=raw, as traded) and sip_adj (its
--      canonical, split-adjusted kind). Kinds have no CHECK constraint; CVR is the registration.
--   2. corporate_action.ex_date: first new-scale session. NULL on every existing row.
--   3. bar_kind_cutover: append-only per (symbol, timeframe). From from_session on, the series
--      selects sip_raw and never sip_rth. A revert is a superseding row (from_session NULL).
--   4. canonical_bar_lineage: 682's view plus the (alpaca, sip_adj) arm, divided by market splits
--      as the Massive arm is, and the current cutover as a last column. The view is 1d only, so
--      the ex_date rule (5m selection only) has no part in it.
--
--   5. APR infra.bars.split_event_route_window_sessions: how far before an ex_date a sip_rth route
--      row of equal factor still counts as the same split event.
--
-- No compressed hypertable is altered (no VACUUM owed). Rollback: re-run migration 682, then
-- drop bar_kind_cutover, recreate corporate_action_current without ex_date, drop the column and
-- delete the two CVR rows.

BEGIN;

INSERT INTO controlled_vocabulary (namespace, code, label, description, sort_order) VALUES
    ('bar_kind', 'sip_raw', 'sip_raw',
     'Alpaca SIP aggregate over the regular trading hours window, as traded (unadjusted)', 16),
    ('bar_kind', 'sip_adj', 'sip_adj',
     'canonical Alpaca bar: the as-traded bar rescaled to the split-adjusted basis', 17)
ON CONFLICT (namespace, code) DO NOTHING;

ALTER TABLE corporate_action ADD COLUMN IF NOT EXISTS ex_date date;
ALTER TABLE corporate_action DROP CONSTRAINT IF EXISTS ck_corporate_action_ex_date;
ALTER TABLE corporate_action ADD CONSTRAINT ck_corporate_action_ex_date
    CHECK (ex_date IS NULL OR ex_date > effective_date);

CREATE OR REPLACE VIEW corporate_action_current AS
SELECT action_id, symbol, action_type, effective_date, factor, inferred_by,
       evidence_request_ids, detail, recorded_at, supersedes, batch_id, ex_date
FROM corporate_action ca
WHERE action_type <> 'void'
  AND NOT EXISTS (SELECT 1 FROM corporate_action newer WHERE newer.supersedes = ca.action_id);

CREATE TABLE IF NOT EXISTS bar_kind_cutover (
    cutover_id   uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    symbol       text        NOT NULL REFERENCES instruments (symbol) ON DELETE RESTRICT,
    timeframe    text        NOT NULL,
    from_session date,
    recorded_at  timestamptz NOT NULL DEFAULT now(),
    supersedes   uuid        REFERENCES bar_kind_cutover (cutover_id),
    evidence     jsonb       NOT NULL DEFAULT '{}'::jsonb,
    CONSTRAINT ck_bar_kind_cutover_evidence CHECK (evidence <> '{}'::jsonb),
    CONSTRAINT ck_bar_kind_cutover_revert_supersedes
        CHECK (from_session IS NOT NULL OR supersedes IS NOT NULL)
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_bar_kind_cutover_supersedes
    ON bar_kind_cutover (supersedes) WHERE supersedes IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_bar_kind_cutover_series ON bar_kind_cutover (symbol, timeframe);

DROP TRIGGER IF EXISTS trg_bar_kind_cutover_append_only ON bar_kind_cutover;
CREATE TRIGGER trg_bar_kind_cutover_append_only
    BEFORE UPDATE OR DELETE ON bar_kind_cutover
    FOR EACH ROW EXECUTE FUNCTION corporate_action_append_only();
DROP TRIGGER IF EXISTS trg_bar_kind_cutover_no_truncate ON bar_kind_cutover;
CREATE TRIGGER trg_bar_kind_cutover_no_truncate
    BEFORE TRUNCATE ON bar_kind_cutover
    FOR EACH STATEMENT EXECUTE FUNCTION corporate_action_append_only();

GRANT SELECT, INSERT ON bar_kind_cutover TO bar_derivation_writer;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
('infra.bars.split_event_route_window_sessions', 'int', '10', 1, 250,
 'NYSE sessions before a split ex_date within which a live alpaca/sip_rth route row of equal factor is the same split event, so selection refuses to apply both [initial_estimate] (todo 770; SITM''s route row is 4 sessions before its ex_date). Not a learning target.')
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('infra.bars.split_event_route_window_sessions', '10', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, 1, config_value, 'migration_687',
       'Initial value for the split event route window (todo 770)'
  FROM config_state
 WHERE config_key = 'infra.bars.split_event_route_window_sessions'
   AND NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = config_state.config_key
                     AND h.changed_by = 'migration_687');

CREATE OR REPLACE VIEW canonical_bar_lineage AS
SELECT m.symbol,
       m.timeframe,
       m."timestamp",
       d.rule_version,
       o.request_ids,
       d.batch_id,
       d.computed_at AS derived_at,
       -- The series' current kind cutover (NULL: none, or reverted). As of now; selection
       -- reads the same table at its horizon. A scalar subquery, so it can drop no bar.
       (SELECT b.from_session
        FROM bar_kind_cutover b
        WHERE b.symbol = m.symbol
          AND b.timeframe = m.timeframe
          AND NOT EXISTS (SELECT 1 FROM bar_kind_cutover n WHERE n.supersedes = b.cutover_id)
        ORDER BY b.recorded_at DESC
        LIMIT 1) AS kind_cutover_from
FROM market_data_ohlcv m
-- The raw series behind each canonical (vendor, kind); any other pair matches nothing.
LEFT JOIN (VALUES ('tradier', 'consolidated', 'tradier', 'consolidated'),
                  ('ibkr', 'named', 'ibkr', 'smart_trades'),
                  ('ibkr', 'fallback', 'ibkr', 'smart_trades'),
                  ('alpaca', 'sip_rth', 'alpaca', 'sip_rth'),
                  ('massive', 'sip_flat_adj', 'massive', 'sip_flat'),
                  ('alpaca', 'sip_adj', 'alpaca', 'sip_raw'))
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
               OR (src.raw_vendor = 'alpaca' AND src.raw_kind = 'sip_raw')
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
      AND ((r.vendor = 'alpaca' AND r.kind IN ('sip_rth', 'sip_raw'))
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

COMMENT ON VIEW canonical_bar_lineage IS 'Lineage derived on read (migration 687; 682, 588, 568, 537, 491, 447 before): per canonical 1d bar the request of the raw row with its key and the vendor and kind of its source, with equal OHLCV after dividing by the split product (a positive raw volume never scales below 1): for massive sip_flat_adj and alpaca sip_adj every market split (all current split rows except a calendar_audit row from a todo 592 operator rows file), for every other pair the calendar_audit splits whose unadjusted_routes name the raw series; 1 when none applies; the rule_version and batch of the bar''s month digest; and kind_cutover_from, the series'' current bar_kind_cutover. NULL request_ids = lineage_missing. No writer can exist.';

GRANT SELECT ON canonical_bar_lineage TO bar_derivation_writer;

COMMIT;

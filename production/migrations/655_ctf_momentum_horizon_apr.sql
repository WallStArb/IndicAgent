-- Migration 655: APR seed for the restart horizon of the ctf_momentum Wilder RSI (todo 601, group B2).
--
-- ctf_momentum was a Wilder RSI whose recursion ran from the start of the higher-timeframe series,
-- so its value depended on where that series begins and the research member path refused it
-- (todo 674). The recursion now restarts at every bar from the bar `horizon` back (SMA seed over
-- the first RSI-period changes of that window, then the usual smoothing), so the value at a bar
-- depends on no bar before it minus the horizon and the column declares that reach.
-- Default 252 [conventional]: one trading year of daily HTF bars; the dropped history carries
-- (1 - 1/14) ** (252 - 14) of the seed's weight, about 2.2e-8 relative. The definition moves every
-- stored ctf_momentum value from bar 252 of its HTF series on, in the last bits (a rebuild of the
-- column); earlier bars are bit-identical. Read via FeatureFactoryConfig.ctf_momentum_horizon.
-- Idempotent. Rollback: delete the key's state and schema rows (keep config_history).

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
    (
        'feature.ctf.momentum_horizon',
        'int', '252', 30, 2000,
        '[conventional] Bars, in higher-timeframe bars, the ctf_momentum Wilder RSI recursion restarts back at every bar (todo 601): the value at a bar depends on no bar before it minus this horizon, which is the reach the column declares. Must exceed feature.period.rsi.mid. Truncation versus the unbounded recursion is (1 - 1/period) ** (horizon - period), about 2.2e-8 relative at the default. Changing it changes stored ctf_momentum values (a rebuild of the column). Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES ('feature.ctf.momentum_horizon', '252', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, s.version, s.config_value, 'migration:655',
       'seed: restart horizon of the ctf_momentum Wilder RSI (todo 601 group B2)'
  FROM config_state s
 WHERE s.config_key = 'feature.ctf.momentum_horizon'
   AND NOT EXISTS (
       SELECT 1 FROM config_history h
        WHERE h.config_key = s.config_key AND h.version = s.version
          AND h.changed_by = 'migration:655'
   );

COMMIT;

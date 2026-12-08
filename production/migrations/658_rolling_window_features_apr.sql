-- Migration 658: APR seeds for the rolling windows of the columns that accumulated from the series
-- start (todo 44 group 2).
--
-- ret_autocorr_1, ret_autocorr_5, abs_ret_autocorr_1 were expanding-window autocorrelations,
-- variance_ratio_fast and variance_ratio_slow full-sample Lo-MacKinlay estimators, and
-- vwap_dev_sigma a running VWAP with a running deviation std, so each value depended on where the
-- series starts and the research member path refused them (path dependent, B1g). Each is now a
-- fixed window of the last N bars and declares that reach. The definition moves every stored
-- value of these columns (a rebuild of the columns).
-- Defaults [initial_estimate]: 63 (one quarter of daily bars) for the autocorrelation pairs,
-- 252 (one year of daily bars) for the variance ratio window, 20 for the VWAP and its deviation
-- sigma. They are in bars of the column's own timeframe, as every other feature window.
-- Idempotent. Rollback: delete the keys' state and schema rows (keep config_history).

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
    (
        'feature.ret_autocorr.window',
        'int', '63', 10, 2000,
        '[initial_estimate] Pairs of log returns in the rolling lag-k autocorrelation window of ret_autocorr_1, ret_autocorr_5 and abs_ret_autocorr_1 (todo 44 group 2). The value at a bar depends on the last lag + window bars and no earlier one. Changing it changes the stored values of those columns (a rebuild of the columns). Not an ML learning target.'
    ),
    (
        'feature.variance_ratio.window',
        'int', '252', 30, 5000,
        '[initial_estimate] One-period log returns in the fixed window of the Lo-MacKinlay variance ratio (variance_ratio_fast and variance_ratio_slow, todo 44 group 2). Must exceed feature.variance_ratio.slow. The value at a bar depends on the last window bars and no earlier one. Changing it changes the stored values of those columns (a rebuild of the columns). Not an ML learning target.'
    ),
    (
        'feature.vwap_dev.window',
        'int', '20', 5, 500,
        '[initial_estimate] Bars in the rolling VWAP and in the deviation-sigma window of vwap_dev_sigma and its velocity (todo 44 group 2). The value at a bar depends on the last 2 * window - 2 bars and no earlier one. Changing it changes the stored values of those columns (a rebuild of the columns). Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('feature.ret_autocorr.window', '63', 1),
    ('feature.variance_ratio.window', '252', 1),
    ('feature.vwap_dev.window', '20', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, s.version, s.config_value, 'migration:658',
       'seed: rolling window of a column that accumulated from the series start (todo 44 group 2)'
  FROM config_state s
 WHERE s.config_key IN (
           'feature.ret_autocorr.window', 'feature.variance_ratio.window', 'feature.vwap_dev.window'
       )
   AND NOT EXISTS (
       SELECT 1 FROM config_history h
        WHERE h.config_key = s.config_key AND h.version = s.version
          AND h.changed_by = 'migration:658'
   );

COMMIT;

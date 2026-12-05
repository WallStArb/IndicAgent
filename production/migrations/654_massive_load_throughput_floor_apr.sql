-- Migration 654 (number provisional: held until B3 lands, lead e2): the Massive loader's throughput
-- floor as APR keys (todo 741).
--
-- On 2026-12-04 the 5m tier load's canonical write ran at about 270 bars/s on a per-bar DELETE and was
-- found hours after launch. scripts/ops/bars/ops_massive_load.py (branch wip/loader-throughput-floor,
-- 4b972300d) prints a rate and projected finish every 25 files of an apply year and stops the year
-- (exit 4, later years not started) when the rate stays under min_bars_per_s once floor_grace_s has
-- passed. It reads both through ConfigService.get(key, default=...) with these defaults.
--
-- min_bars_per_s 1000: basis, the measured 2025 year ran 6,541 bars/s (36,006,292 bars in 5,505 s) and
-- the fixed loader's 2026-11 month 9,100 bars/s; 1,000 is under a sixth of the slowest measured year,
-- and the broken path (270 bars/s) is far under it.
-- floor_grace_s 900: the file loop starts with span judging (about 50 s a year) and the first files
-- read before the first write batch; 900 s lets the rate settle before the floor can fire.
-- Idempotent. Rollback: delete the two keys' state and schema rows (keep config_history).

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
    (
        'infra.massive_load.min_bars_per_s',
        'float', '1000', 1, 100000,
        '[initial_estimate] Floor on the Massive loader''s bars per second in an apply year: the year stops (exit 4, later years not started) when the rate stays under it after floor_grace_s. Basis: the measured 2025 year ran 6,541 bars/s, 2026-11 about 9,100; the per-bar DELETE incident ran 270. Not an ML learning target.'
    ),
    (
        'infra.massive_load.floor_grace_s',
        'float', '900', 0, 86400,
        '[initial_estimate] Seconds of an apply year before min_bars_per_s can stop it, so span judging and the first reads (about 50 s plus the first write batch) do not trip the floor. Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.massive_load.min_bars_per_s', '1000', 1),
    ('infra.massive_load.floor_grace_s', '900', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, s.version, s.config_value, 'migration:654',
       'seed (the Massive loader throughput floor, todo 741)'
  FROM config_state s
 WHERE s.config_key IN ('infra.massive_load.min_bars_per_s', 'infra.massive_load.floor_grace_s')
   AND NOT EXISTS (
       SELECT 1 FROM config_history h
        WHERE h.config_key = s.config_key AND h.version = s.version
          AND h.changed_by = 'migration:654'
   );

COMMIT;

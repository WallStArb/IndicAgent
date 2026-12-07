-- Migration 663: a wall-time budget for the nightly --changed-only grid derivation (todo 753).
--
-- indicagent-bar-derivation-grid.service was killed at TimeoutStartSec=6h on 2026-12-06 and
-- 2026-12-07 with 1,132 and 267 symbols left, and each next run restarted from the top. The pass
-- now stops at a chunk boundary once its wall time reaches the budget, records the last symbol
-- in its bar_derivation_batch detail (resume_after), exits 0, and the next run resumes after that
-- symbol. A pass that stops at the budget the backlog-runs count of times in a row fails loudly.
--
-- Budget default 14400 s (4 h): two hours short of the unit's 6 h cap, so a stop is always a
-- clean chunk boundary, never a kill (slowest measured chunk 132 s); the passes that finished
-- took 1 h 52 min and 2 h 30 min (2026-12-04, 12-05). Backlog default 3 runs.
-- Read by services/bar_derivation.py (_execute_grid). Idempotent.
-- Rollback: delete the two keys' state and schema rows (keep config_history); the code falls
-- back to the same defaults.

BEGIN;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
VALUES
    (
        'infra.bar_derivation.grid_budget_s',
        'int', '14400', 600, 86400,
        '[rca_analysis] Wall-time budget of a --changed-only grid derivation pass over the discovered symbols; it stops at a chunk boundary past the budget and the next run resumes after the last symbol (todo 753). Kept below the unit''s 6 h TimeoutStartSec so a stop is never a kill; measured full passes 1 h 52 min and 2 h 30 min, killed passes 2026-12-06 and 12-07. Not an ML learning target.'
    ),
    (
        'infra.bar_derivation.grid_budget_backlog_runs',
        'int', '3', 1, 30,
        '[initial_estimate] Consecutive budget-stopped grid passes after which the run fails loudly with the remaining symbol count: the backlog is not shrinking (todo 753). Not an ML learning target.'
    )
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_state (config_key, config_value, version)
VALUES
    ('infra.bar_derivation.grid_budget_s', '14400', 1),
    ('infra.bar_derivation.grid_budget_backlog_runs', '3', 1)
ON CONFLICT (config_key) DO NOTHING;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), s.config_key, s.version, s.config_value, 'migration:663',
       'seed (grid derivation wall-time budget and resume, todo 753)'
  FROM config_state s
 WHERE s.config_key IN ('infra.bar_derivation.grid_budget_s',
                        'infra.bar_derivation.grid_budget_backlog_runs')
   AND NOT EXISTS (
       SELECT 1 FROM config_history h
        WHERE h.config_key = s.config_key AND h.version = s.version
          AND h.changed_by = 'migration:663'
   );

COMMIT;

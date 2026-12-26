-- 709: the corpus rerun quiesces the Massive nightly too. It loads raw bars and records identity
-- holds at 12:00Z, and was not in infra.corpus_rerun.blocking_timers, so it could run between a
-- run's pin gate and its IC measure. Apply only with no corpus run live or resumable: the pinned
-- APR values must still equal APR. Reverse: a new migration that removes the entry.
BEGIN;

WITH changed AS (
    UPDATE config_state
       SET config_value = (config_value::jsonb || '["indicagent-massive-nightly.timer"]'::jsonb)::text,
           version = version + 1,
           updated_at = NOW()
     WHERE config_key = 'infra.corpus_rerun.blocking_timers'
       AND NOT config_value::jsonb ? 'indicagent-massive-nightly.timer'
 RETURNING config_key, version, config_value
)
INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), config_key, version, config_value, 'migration_709',
       'Add the Massive nightly raw load to the timers a corpus run quiesces'
  FROM changed;

COMMIT;

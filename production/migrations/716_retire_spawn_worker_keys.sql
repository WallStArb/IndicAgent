-- Migration 716: retire the capacity gate of the deleted headless-worker launcher (owner 2026-12-31, `spawn yes`)
--
-- Only scripts/ops/spawn_worker.sh read infra.spawn_worker.* (migration 625); it is deleted with this change.
--
-- State and schema go in one transaction (632's deferred constraints need both removed together, as in 700).
-- config_history rows stay (633: append-only). Neither key is guarded (no config_guarded_key row).
-- Reverse: a new migration that inserts the config_schema rows of 625, then a config_history row per key at
-- max(version)+1, then config_state at that version. No column type change, so no VACUUM.

BEGIN;

DELETE FROM config_state WHERE config_key IN (
    'infra.spawn_worker.max_workers',
    'infra.spawn_worker.mem_margin_gib'
);

DELETE FROM config_schema WHERE config_key IN (
    'infra.spawn_worker.max_workers',
    'infra.spawn_worker.mem_margin_gib'
);

COMMIT;

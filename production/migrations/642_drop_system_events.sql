-- Migration 642: drop system_events (todo 711 item 3).
--
-- The table was created by migration 037 as the durable audit log of roll events (the roll monitor,
-- futures, tabled). It holds 0 rows, no module reads or writes it (the `system_events` name in
-- src/core/stream_keys.py is a Redis key helper, not this table), and no view, trigger or function
-- depends on it. Nothing is lost: derived data is cache, and an empty table carries no signal. Its two
-- indexes go with it. Not a hypertable and not compressed, so no VACUUM clause is owed.
--
-- The other tables the layer map marks "no writer" are kept, by ruling (todo 711 item 3): see the
-- todo for the reason per table. Rerun semantics: IF EXISTS.

BEGIN;

DROP TABLE IF EXISTS system_events;

COMMIT;

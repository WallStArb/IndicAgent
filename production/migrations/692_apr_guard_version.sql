-- Migration 692: config_guarded_key.guard_version, so the guard audit judges history rows by version, not by timestamp (todo 818, item 2)
--
-- Gap: tools/check_apr_guard.py judged a guarded key's history rows by a timestamp window (rows written from the earliest
-- config_guarded_key.created_at). The writer picks a row's timestamp and created_at is editable, so a row written with an old
-- timestamp was filed as legacy and never judged. Versions rise by one per key (633: append-only), so the audit can judge by version.
--
-- Change: config_guarded_key.guard_version holds the key's newest config_history version at the moment the guard took it (0 for none).
-- Backfill: the highest version with a timestamp before the key's created_at. A BEFORE INSERT trigger fills it for a later guard row
-- (migration 690's dividend keys, a reversal of 691) from the key's newest history version at that insert, so those inserts need no
-- column. The audit judges every row above guard_version and discloses the rows at or below it as legacy; while this migration is
-- not applied the audit keeps the timestamp window (it reads information_schema for the column).
--
-- Not a boundary: a superuser can edit guard_version like created_at; the audit's own limits are in its docstring.
-- Does not guard the two threshold.dividend_event keys: migration 690 does (owner-reserved apply). No column type change, so no VACUUM.
-- Reverse: DROP TRIGGER trg_config_guarded_key_guard_version ON config_guarded_key; DROP FUNCTION fn_config_guarded_key_guard_version();
-- ALTER TABLE config_guarded_key DROP COLUMN guard_version.

BEGIN;

ALTER TABLE config_guarded_key ADD COLUMN IF NOT EXISTS guard_version integer;

UPDATE config_guarded_key k
   SET guard_version = coalesce(
       (SELECT max(h.version) FROM config_history h WHERE h.config_key = k.config_key AND h.timestamp < k.created_at), 0)
 WHERE k.guard_version IS NULL;

CREATE OR REPLACE FUNCTION fn_config_guarded_key_guard_version() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF NEW.guard_version IS NULL THEN
        NEW.guard_version := coalesce(
            (SELECT max(h.version) FROM public.config_history h WHERE h.config_key = NEW.config_key), 0);
    END IF;
    RETURN NEW;
END $$;

DROP TRIGGER IF EXISTS trg_config_guarded_key_guard_version ON config_guarded_key;
CREATE TRIGGER trg_config_guarded_key_guard_version
    BEFORE INSERT ON config_guarded_key
    FOR EACH ROW EXECUTE FUNCTION fn_config_guarded_key_guard_version();

ALTER TABLE config_guarded_key ALTER COLUMN guard_version SET NOT NULL;
COMMENT ON COLUMN config_guarded_key.guard_version IS 'The key''s newest config_history version when the guard took it; tools/check_apr_guard.py judges every row above it (todo 818).';

COMMIT;

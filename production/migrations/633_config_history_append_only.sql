-- 633: config_history becomes the append-only APR record (todo 699).
--
-- Measured 2026-11-28 on the live database: 74 (config_key, version) pairs held more than one row.
--   * 69 identical duplicates (same value, changed_by and reason, seconds to minutes apart; 63 pairs
--     of 2 rows, 6 of 3): a seed migration re-applied (migrations 132, 196, 214, 223, 260, 261, 266,
--     267, 268, 324, 350, 376). Their config_state INSERT carried ON CONFLICT DO NOTHING, their
--     config_history INSERT (timestamp NOW(), primary key (timestamp, config_key, version)) had no
--     guard. The later copies are deleted; the first row stays.
--   * 4 later notes at an unchanged value (migrations 265, 274, 311, 404 recorded a description fix
--     or a retirement at the version they found): two events, so both rows stay and the later one
--     is renumbered.
--   * 1 conflict: alpha.regime.groups v12 holds three values (gsd-executor-172-07, then migrations
--     331 and 331_amend, which took the version from the stale state row). Kept and renumbered.
--   * Separately, infra.ic.max_unrouted_symbols has a version 1 written after its version 13
--     (claude-session-428fc597, 2026-09-17): renumbered the same way.
-- Renumbering: within each key, rows in timestamp order (then version) take
-- max(own version, previous row's new version + 1), so versions rise with time and a strictly rising
-- key is untouched. A renumbered row's reason ends with "[renumbered from vN, todo 699]"; timestamp,
-- value and changed_by never change. config_state follows its key's newest history row (the
-- migration 632 guard checks it at commit). config_outbox is transport and keeps its versions.
--
-- Guard
--   * trg_config_history_version_rises (BEFORE INSERT): a new row's version is above every version
--     of its key, so a version names one value and a retired key re-seeded continues its numbering.
--     It takes a transaction-scoped advisory lock on the key first, so two concurrent writers of a
--     key with no config_state row to lock cannot both pass with the same version.
--   * trg_config_history_append_only (BEFORE UPDATE OR DELETE, per row) and
--     trg_config_history_no_truncate (BEFORE TRUNCATE): refused, unless the transaction sets
--     SET LOCAL indicagent.config_history_rewrite = '<todo id>'. Why a bypass at all: a correction
--     of the record itself, like this migration's renumbering, has to rewrite rows, and it must be
--     a recorded, reviewed migration naming its todo. Nothing else needs it: a key is retired by
--     deleting its state and schema rows and keeping its history (migration 632), the integration
--     tests only insert, and the baseline restore only inserts. SET LOCAL ends
--     with the transaction, so the bypass cannot outlive the migration that sets it (a plain SET
--     would last the session: correction migrations use SET LOCAL). Any non-empty value enables
--     it. The guard stops mistakes, not a determined superuser: TRUNCATE, drop_chunks or DROP of a
--     single chunk bypasses it (row triggers are cloned onto chunks, the TRUNCATE trigger is not).
--   The baseline regenerator's appended history INSERTs run after pg_dump's --disable-triggers
--   block; they pass because they are written in (timestamp, key, version) order.
--   Reads are untouched. TimescaleDB compression and decompression of config_history chunks move
--   rows without firing these triggers (checked on indicagent_test before this landed).
--
-- Reverse: DROP the three triggers and two functions. (Migration 632's own Reverse note, a DELETE of
-- its backfill rows, now needs the bypass.) The deleted duplicates are identical to the
-- rows kept; the renumbering is recorded in each row's reason.

BEGIN;

SET LOCAL indicagent.config_history_rewrite = '699';

DELETE FROM config_history h
 USING config_history e
 WHERE e.config_key = h.config_key
   AND e.version = h.version
   AND e.config_value = h.config_value
   AND e.changed_by IS NOT DISTINCT FROM h.changed_by
   AND e.reason IS NOT DISTINCT FROM h.reason
   AND e.timestamp < h.timestamp;

CREATE TEMP TABLE renumber_699 ON COMMIT DROP AS
SELECT config_key, timestamp, version AS old_version, new_version
  FROM (SELECT config_key, timestamp, version,
               rn + max(version - rn) OVER (PARTITION BY config_key ORDER BY timestamp, version
                                            ROWS UNBOUNDED PRECEDING) AS new_version
          FROM (SELECT config_key, timestamp, version,
                       row_number() OVER (PARTITION BY config_key ORDER BY timestamp, version) AS rn
                  FROM config_history) numbered) renumbered
 WHERE new_version <> version;

-- A compressed chunk refuses an UPDATE of version, so a renumbered row is moved: copied with its
-- new version, deleted, inserted back (timestamp, value and changed_by as they were).
CREATE TEMP TABLE moved_699 ON COMMIT DROP AS
SELECT h.timestamp, h.config_key, r.new_version AS version, h.config_value, h.changed_by,
       coalesce(h.reason || ' ', '') || '[renumbered from v' || r.old_version || ', todo 699]'
           AS reason
  FROM config_history h
  JOIN renumber_699 r
    ON h.config_key = r.config_key AND h.timestamp = r.timestamp AND h.version = r.old_version;

DELETE FROM config_history h
 USING renumber_699 r
 WHERE h.config_key = r.config_key AND h.timestamp = r.timestamp AND h.version = r.old_version;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT timestamp, config_key, version, config_value, changed_by, reason FROM moved_699;

UPDATE config_state s
   SET version = newest.version
  FROM (SELECT config_key, max(version) AS version FROM config_history
         WHERE config_key IN (SELECT config_key FROM renumber_699)
         GROUP BY config_key) newest
 WHERE s.config_key = newest.config_key AND s.version <> newest.version;

CREATE OR REPLACE FUNCTION fn_config_history_version_rises() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    newest integer;
BEGIN
    -- One writer of a key at a time until commit, so two first writes (no config_state row to lock)
    -- cannot both read the same newest version; the SELECT below then sees the other's commit.
    PERFORM pg_advisory_xact_lock('config_history'::regclass::oid::integer, hashtext(NEW.config_key));
    SELECT max(version) INTO newest FROM config_history WHERE config_key = NEW.config_key;
    IF NEW.version <= newest THEN
        RAISE EXCEPTION 'config_history %: version % is not above the key''s newest version % '
            '(a version names one value; write the next one)', NEW.config_key, NEW.version, newest
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION fn_config_history_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF coalesce(current_setting('indicagent.config_history_rewrite', true), '') = '' THEN
        RAISE EXCEPTION 'config_history is the append-only APR record: % refused (a correction '
            'migration sets SET LOCAL indicagent.config_history_rewrite = ''<todo id>'')', TG_OP
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$$;

DROP TRIGGER IF EXISTS trg_config_history_version_rises ON config_history;
CREATE TRIGGER trg_config_history_version_rises
    BEFORE INSERT ON config_history
    FOR EACH ROW EXECUTE FUNCTION fn_config_history_version_rises();

DROP TRIGGER IF EXISTS trg_config_history_append_only ON config_history;
CREATE TRIGGER trg_config_history_append_only
    BEFORE UPDATE OR DELETE ON config_history
    FOR EACH ROW EXECUTE FUNCTION fn_config_history_append_only();

DROP TRIGGER IF EXISTS trg_config_history_no_truncate ON config_history;
CREATE TRIGGER trg_config_history_no_truncate
    BEFORE TRUNCATE ON config_history
    FOR EACH STATEMENT EXECUTE FUNCTION fn_config_history_append_only();

COMMIT;

-- 632: APR integrity (todo 696, registry audit 2026-11-28): fixes, then a guard in the database.
--
-- Fixes
--   * alpha.regime.groups.signal_tag_filter had a config_schema row and no config_state row. It is a
--     field inside the alpha.regime.groups JSON (migration 331), not a key: the schema row is deleted
--     (only while no state row exists; its history, if any, is kept).
--   * config_history loses its 1-year retention policy (migration 096): every APR write is a record
--     and the guard below requires each current value's history row. The table is about 3 MB;
--     compression stays.
--   * Every config_state row whose value is not the latest history entry of its key gets one
--     (changed_by 'history_backfill_696'): 187 rows on 2026-11-28 (dry run), most of them keys with no history
--     at all (seeds and UPDATEs older than the rule that every write is recorded). A version names
--     one value, so where the state's version is already taken by another value or is behind the
--     history (alpha.regime.groups, alpha.regime.equity_model_enabled and
--     feature.session_vp.rolling_window on 2026-11-28), the state moves to the next free version
--     first; the value never changes. The timestamp is this migration's, not the original write's.
--
-- Guard (binds writes after this migration; an existing row is judged only when it or its schema
-- row is written)
--   * fn_config_value_problem(key, value) returns why a value is invalid for its key, or NULL: a
--     config_schema row exists; the value parses as its value_type (int as optional '-' and decimal digits, finite float,
--     bool as true, false, 1 or 0, json; str and string take any text); a number lies within
--     min_value and max_value when set; the value is one of allowed_values (case-insensitive) when
--     set. tests/integration/test_config_state_guard.py fixes the accepted texts; the agreement with
--     validate_value and decode_value in src/config/config_schema.py is tested with the re-pin batch
--     that carries todo 697's encode_value (the trigger is stricter on raw text: '+5', ' 5' and
--     '1_000' are refused as int, and the writer stores them canonically).
--   * trg_config_state_validate_insert and trg_config_state_validate_update (the latter only when
--     the key or value changes) refuse a write with a problem.
--   * trg_config_state_history_required, deferred to commit: a written row's (key, version, value)
--     has a config_history row and its version is the newest history version of the key, so a value
--     cannot change, or go back to an old version, without a recorded write. Values compare as text.
--   * trg_config_schema_consistent (on config_schema) and trg_config_state_removed (on a deleted
--     or renamed config_state row), deferred to commit: each touched key, old and new, has both a
--     schema and a state row or neither, and the state value has no problem under the schema. Any
--     write to a key's schema row, a description edit included, re-judges its current value.
--   ConfigService.set (history first, then state, one transaction) and the seed pattern of migrations
--   626, 627 and 629 satisfy all of them. alpha.rates_regime.inverted_threshold (0.33 against max 0)
--   is left for todo 481, which decides whether the value or the bound is wrong.
--
-- Not touched: the value and the 'string' value_type spelling of alpha.validation.oos_start (pinned by
-- the corpus apr_hash and write-once); its history row is written at its current version.
-- No column type changes, so no VACUUM is owed.
-- Reverse: DROP the five triggers and five functions; DELETE FROM config_history WHERE changed_by =
-- 'history_backfill_696' (the three bumped versions stay); add_retention_policy('config_history',
-- INTERVAL '1 year') if wanted.

BEGIN;

SELECT remove_retention_policy('config_history', if_exists => TRUE);

DELETE FROM config_schema WHERE config_key = 'alpha.regime.groups.signal_tag_filter'
   AND NOT EXISTS (SELECT 1 FROM config_state
                   WHERE config_key = 'alpha.regime.groups.signal_tag_filter');

-- Rows whose value is not the latest recorded write of their key, and the version each takes.
CREATE TEMP TABLE backfill_696 ON COMMIT DROP AS
WITH latest AS (
    SELECT config_key, max(version) AS max_version FROM config_history GROUP BY config_key
)
SELECT s.config_key, s.config_value, s.version AS old_version,
       CASE WHEN EXISTS (SELECT 1 FROM config_history h
                         WHERE h.config_key = s.config_key AND h.version = s.version)
                 OR s.version < coalesce(l.max_version, 0)
            THEN greatest(s.version, l.max_version) + 1
            ELSE s.version END AS new_version
  FROM config_state s
  LEFT JOIN latest l USING (config_key)
 WHERE NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = s.config_key
                     AND h.version = s.version
                     AND h.config_value = s.config_value)
    OR s.version < coalesce(l.max_version, 0);

UPDATE config_state s SET version = b.new_version
  FROM backfill_696 b
 WHERE s.config_key = b.config_key AND b.new_version <> b.old_version;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT now(), config_key, new_version, config_value, 'history_backfill_696',
       'Current value had no history row as the latest write of its key (a seed or UPDATE older than '
       'the rule that every write is recorded; todo 696); version ' || old_version
       || CASE WHEN new_version <> old_version THEN ' moved to ' || new_version
               || ' because that version was taken by another value or behind the history'
               ELSE '' END
       || '. Timestamp is the backfill''s, not the original write''s.'
  FROM backfill_696;

CREATE OR REPLACE FUNCTION fn_config_value_problem(p_key text, p_value text) RETURNS text
LANGUAGE plpgsql STABLE AS $$
DECLARE
    sc config_schema%ROWTYPE;
    number double precision;
BEGIN
    SELECT * INTO sc FROM config_schema WHERE config_key = p_key;
    IF NOT FOUND THEN
        RETURN 'no config_schema row (seed the schema first)';
    END IF;
    CASE lower(sc.value_type)
        WHEN 'int' THEN
            IF p_value !~ '^-?[0-9]+$' THEN
                RETURN format('%s is not an int', p_value);
            END IF;
        WHEN 'float' THEN
            IF NOT pg_input_is_valid(p_value, 'float8') THEN
                RETURN format('%s is not a float', p_value);
            END IF;
            IF p_value::float8 IN ('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8) THEN
                RETURN format('%s is not a finite float', p_value);
            END IF;
        WHEN 'bool' THEN
            IF lower(p_value) NOT IN ('true', 'false', '1', '0') THEN
                RETURN format('%s is not true, false, 1 or 0', p_value);
            END IF;
        WHEN 'json' THEN
            IF NOT pg_input_is_valid(p_value, 'jsonb') THEN
                RETURN 'value is not valid JSON';
            END IF;
        WHEN 'str', 'string' THEN
            NULL;
        ELSE
            RETURN format('unknown value_type %s', sc.value_type);
    END CASE;
    IF lower(sc.value_type) IN ('int', 'float') THEN
        number := p_value::double precision;
        IF (sc.min_value IS NOT NULL AND number < sc.min_value)
           OR (sc.max_value IS NOT NULL AND number > sc.max_value) THEN
            RETURN format('%s is outside [%s, %s]', p_value, sc.min_value, sc.max_value);
        END IF;
    END IF;
    IF sc.allowed_values IS NOT NULL
       AND NOT (lower(p_value) = ANY (SELECT lower(v) FROM unnest(sc.allowed_values) v)) THEN
        RETURN format('%s is not one of %s', p_value, sc.allowed_values);
    END IF;
    RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION fn_config_state_validate() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    problem text := fn_config_value_problem(NEW.config_key, NEW.config_value);
BEGIN
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'config_state %: %', NEW.config_key, problem
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN NEW;
END;
$$;

-- Both deferred checks judge the rows as they stand at commit (re-read here), not as each event left
-- them: two recorded writes to one key in one transaction are one valid end state.
CREATE OR REPLACE FUNCTION fn_config_state_history_required() RETURNS trigger
LANGUAGE plpgsql AS $$
DECLARE
    cur config_state%ROWTYPE;
BEGIN
    SELECT * INTO cur FROM config_state WHERE config_key = NEW.config_key;
    IF NOT FOUND THEN
        RETURN NULL;  -- deleted later in the transaction
    END IF;
    IF NOT EXISTS (SELECT 1 FROM config_history h
                   WHERE h.config_key = cur.config_key
                     AND h.version = cur.version
                     AND h.config_value = cur.config_value)
       OR cur.version < (SELECT max(version) FROM config_history WHERE config_key = cur.config_key)
    THEN
        RAISE EXCEPTION 'config_state % version %: not the newest config_history row of the key '
            '(every APR write is recorded with changed_by and reason, at a new version)',
            cur.config_key, cur.version USING ERRCODE = 'check_violation';
    END IF;
    RETURN NULL;
END;
$$;

-- One key's schema and state agree: both or neither exist, and the state value has no problem
-- under the schema.
CREATE OR REPLACE FUNCTION fn_config_key_consistent(p_key text) RETURNS void
LANGUAGE plpgsql AS $$
DECLARE
    state_value text;
    has_state boolean;
    problem text;
BEGIN
    SELECT config_value INTO state_value FROM config_state WHERE config_key = p_key;
    has_state := FOUND;
    IF NOT EXISTS (SELECT 1 FROM config_schema WHERE config_key = p_key) THEN
        IF has_state THEN
            RAISE EXCEPTION 'config %: a config_state row without its config_schema row (retire '
                'a key by deleting its state and schema rows; its history stays)', p_key USING ERRCODE = 'check_violation';
        END IF;
        RETURN;
    END IF;
    IF NOT has_state THEN
        RAISE EXCEPTION 'config %: a config_schema row without its config_state row (seed schema, '
            'state and history together; retire a key by deleting state and schema, keeping history)', p_key
            USING ERRCODE = 'check_violation';
    END IF;
    problem := fn_config_value_problem(p_key, state_value);
    IF problem IS NOT NULL THEN
        RAISE EXCEPTION 'config %: the current value breaks the schema: %', p_key, problem
            USING ERRCODE = 'check_violation';
    END IF;
END;
$$;

-- Every key a schema or state event touched, old and new (a rename leaves the old key behind).
CREATE OR REPLACE FUNCTION fn_config_keys_consistent() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP <> 'DELETE' THEN
        PERFORM fn_config_key_consistent(NEW.config_key);
    END IF;
    IF TG_OP = 'DELETE' OR (TG_OP = 'UPDATE' AND OLD.config_key IS DISTINCT FROM NEW.config_key) THEN
        PERFORM fn_config_key_consistent(OLD.config_key);
    END IF;
    RETURN NULL;
END;
$$;

DROP TRIGGER IF EXISTS trg_config_state_validate_insert ON config_state;
CREATE TRIGGER trg_config_state_validate_insert
    BEFORE INSERT ON config_state
    FOR EACH ROW EXECUTE FUNCTION fn_config_state_validate();

DROP TRIGGER IF EXISTS trg_config_state_validate_update ON config_state;
CREATE TRIGGER trg_config_state_validate_update
    BEFORE UPDATE ON config_state
    FOR EACH ROW
    WHEN (OLD.config_value IS DISTINCT FROM NEW.config_value
          OR OLD.config_key IS DISTINCT FROM NEW.config_key)
    EXECUTE FUNCTION fn_config_state_validate();

DROP TRIGGER IF EXISTS trg_config_state_history_required ON config_state;
CREATE CONSTRAINT TRIGGER trg_config_state_history_required
    AFTER INSERT OR UPDATE OF config_key, config_value, version ON config_state
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fn_config_state_history_required();

DROP TRIGGER IF EXISTS trg_config_schema_consistent ON config_schema;
CREATE CONSTRAINT TRIGGER trg_config_schema_consistent
    AFTER INSERT OR UPDATE OR DELETE ON config_schema
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fn_config_keys_consistent();

-- A deleted or renamed state row must not leave its schema row behind.
DROP TRIGGER IF EXISTS trg_config_state_removed ON config_state;
CREATE CONSTRAINT TRIGGER trg_config_state_removed
    AFTER DELETE OR UPDATE OF config_key ON config_state
    DEFERRABLE INITIALLY DEFERRED
    FOR EACH ROW EXECUTE FUNCTION fn_config_keys_consistent();

COMMIT;

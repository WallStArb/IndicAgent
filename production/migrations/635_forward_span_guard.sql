-- 635: the forward-span read guard's record and table list (todo 536, lead ruling 2026-11-29).
--
-- tools/forward_span_guard.py is a Claude Code PreToolUse hook on Bash, a tripwire against careless
-- reads: a command naming a signal-side table is refused unless its reads are bounded below
-- alpha.validation.oos_start, or the command carries `-- forward_look: <reason>`; such a command
-- runs and leaves one row here. The guard is this table's sole writer.
--
-- forward_span_look: append-only (the migration 633 pattern). UPDATE, DELETE and TRUNCATE are
-- refused unless a correction migration sets SET LOCAL indicagent.forward_span_look_rewrite =
-- '<todo id>'. source 'pgaudit' is reserved for todo 654's audit-log parser (the backstop for
-- script files and terminals, which the hook cannot see).
--
-- alpha.validation.forward_span_guard.tables: JSON object, table -> its data-time column, or
-- {"column": ..., "end_exclusive": true} for a window-end column whose rows at exactly oos_start
-- are in-sample (a bound may then equal oos_start), or null when the table has none (every read
-- of it then needs a forward_look reason). Derived from what
-- holds signal or outcome content that can reach past oos_start (2026-11-29): feature_vectors
-- (bar_ts), market_regimes (ts), feature_ic_scores (training_window_end, ic_measure's output),
-- concept_evaluation (window_end, an exclusive end: all 590 rows sit at oos_start), macro_features (ts, dormant), shadow_registry (v2.x live
-- evaluation outcomes, no time column). The guard adds every view over a listed table from
-- pg_depend. research_run and research_run_series are left out: measured 2026-11-29, every row
-- ends on or before 2025-12-23 and their only writer (S6) refuses a span past oos_start, so a
-- forward-span value can enter them only as the counted confirmation itself, and reading that
-- recorded result spends nothing further. Bars are not listed: a bar read is not a look. Not
-- pinned by any corpus run (apr_hash covers pinned_apr_keys only).
--
-- Reverse: DROP TABLE forward_span_look and its function; delete the key's state and schema rows
-- (its history stays, migration 632).

BEGIN;

CREATE TABLE IF NOT EXISTS forward_span_look (
    look_id     bigserial PRIMARY KEY,
    recorded_at timestamptz NOT NULL DEFAULT now(),
    source      text NOT NULL DEFAULT 'hook' CHECK (source IN ('hook', 'pgaudit')),
    session_id  text NOT NULL,
    cwd         text NOT NULL,
    command     text NOT NULL,
    reason      text NOT NULL CHECK (length(btrim(reason)) >= 10),
    oos_start   timestamptz NOT NULL
);

COMMENT ON TABLE forward_span_look IS
    'Each allowed forward-span look (todo 536): a command that read a signal-side table past '
    'alpha.validation.oos_start with a declared forward_look reason. Append-only; sole writer '
    'tools/forward_span_guard.py (source hook), later the todo 654 pgaudit parser (source pgaudit).';

CREATE OR REPLACE FUNCTION fn_forward_span_look_append_only() RETURNS trigger
LANGUAGE plpgsql AS $$
BEGIN
    IF coalesce(current_setting('indicagent.forward_span_look_rewrite', true), '') = '' THEN
        RAISE EXCEPTION 'forward_span_look is an append-only record: % refused (a correction '
            'migration sets SET LOCAL indicagent.forward_span_look_rewrite = ''<todo id>'')', TG_OP
            USING ERRCODE = 'check_violation';
    END IF;
    RETURN CASE WHEN TG_OP = 'DELETE' THEN OLD ELSE NEW END;
END;
$$;

DROP TRIGGER IF EXISTS trg_forward_span_look_append_only ON forward_span_look;
CREATE TRIGGER trg_forward_span_look_append_only
    BEFORE UPDATE OR DELETE ON forward_span_look
    FOR EACH ROW EXECUTE FUNCTION fn_forward_span_look_append_only();

DROP TRIGGER IF EXISTS trg_forward_span_look_no_truncate ON forward_span_look;
CREATE TRIGGER trg_forward_span_look_no_truncate
    BEFORE TRUNCATE ON forward_span_look
    FOR EACH STATEMENT EXECUTE FUNCTION fn_forward_span_look_append_only();

-- One seed value for the three rows (separate statements: the 632 guard reads the schema row
-- when the state row is inserted, which a sibling data-modifying CTE would not yet show it).
CREATE TEMP TABLE seed_635 ON COMMIT DROP AS SELECT
    '{"feature_vectors":"bar_ts","market_regimes":"ts","feature_ic_scores":"training_window_end","concept_evaluation":{"column":"window_end","end_exclusive":true},"macro_features":"ts","shadow_registry":null}'::text AS v;

INSERT INTO config_schema (config_key, value_type, default_value, min_value, max_value, description)
SELECT 'alpha.validation.forward_span_guard.tables', 'json', v, NULL, NULL,
       '[rca_analysis] Signal-side tables the forward-span guard (todo 536) checks: table -> '
       'data-time column, or null when every read needs a forward_look reason. Views over a '
       'listed table are derived by the guard from pg_depend. A new table holding signal or '
       'outcome content joins this list in the migration that creates it. Not an ML learning target.'
  FROM seed_635;

INSERT INTO config_history (timestamp, config_key, version, config_value, changed_by, reason)
SELECT NOW(), 'alpha.validation.forward_span_guard.tables', 1, v, 'migration_635', 'seed (todo 536)'
  FROM seed_635;

INSERT INTO config_state (config_key, config_value, version)
SELECT 'alpha.validation.forward_span_guard.tables', v, 1 FROM seed_635;

COMMIT;

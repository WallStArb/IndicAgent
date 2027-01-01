-- 717: widen the declared start of the one session_window_price build from 2003-09-01 to 1990-01-01
-- (todo 442, lead ruling 2027-01-01). Rows and build record change together; no price changes.
--
-- Why: S0 refuses a build whose build_start is after the panel's first fetched session, which is
-- the warmup prefix (1999-05-17 for the 442 book), and the build was started at the data's start.
-- Why it is sound: a build from 1990-01-01 writes the same rows. The writer writes a row only for a
-- session with a canonical 1d bar and raw 5-minute bars, and this refuses unless neither exists
-- before 2003-09-01. Checked before applying: build_symbol from 1990-01-01, rolled back, gave rows
-- identical in every column except build_start and built_at on 22 early, late, delisted and split
-- names (built_at excluded from the comparison).
-- After it: a named rebuild must pass --start 1990-01-01 (same horizon); with the old start it is
-- refused, and a full run with the old start opens a second build.
-- Apply with psql -v ON_ERROR_STOP=1, only when the guard and the writer have both exited (between
-- two attempts of a failing build every guard below passes), and read the final NOTICE.
-- The update rewrites the table (about 3.3 GB of dead rows plus WAL): apply with no build running.
-- A database with no build (a fresh install) is left alone.
-- Reverse: the same two updates back to 2003-09-01.
BEGIN;

DO $$
DECLARE
    old_start constant date := '2003-09-01';
    new_start constant date := '1990-01-01';
    b record;
    rows_before bigint;
    rows_changed bigint;
BEGIN
    IF NOT EXISTS (SELECT 1 FROM session_window_price_build)
       AND NOT EXISTS (SELECT 1 FROM session_window_price) THEN
        RAISE NOTICE '717: no window price build, nothing to change';
        RETURN;
    END IF;
    -- the writer's own lock (services/session_window_price_writer._LOCK_KEY)
    IF NOT pg_try_advisory_xact_lock(6540442) THEN
        RAISE EXCEPTION '717: a window price build holds the writer lock';
    END IF;
    LOCK TABLE session_window_price, session_window_price_build IN EXCLUSIVE MODE;

    IF (SELECT count(*) FROM session_window_price_build) <> 1 THEN
        RAISE EXCEPTION '717: expected exactly one build record';
    END IF;
    SELECT * INTO b FROM session_window_price_build;
    IF b.completed_at IS NULL THEN
        RAISE EXCEPTION '717: the build is not completed';
    END IF;
    IF b.build_start <> old_start THEN
        RAISE EXCEPTION '717: build_start is %, not %', b.build_start, old_start;
    END IF;
    SELECT count(*) INTO rows_before FROM session_window_price;
    IF EXISTS (
        SELECT 1 FROM session_window_price
        WHERE (split_horizon, build_start, build_end)
              IS DISTINCT FROM (b.split_horizon, b.build_start, b.build_end)
    ) THEN
        RAISE EXCEPTION '717: rows from another build';
    END IF;
    IF EXISTS (
        SELECT 1 FROM market_data_ohlcv WHERE timeframe = '1d' AND "timestamp" < old_start
    ) THEN
        RAISE EXCEPTION '717: canonical 1d bars exist before %', old_start;
    END IF;
    IF EXISTS (SELECT 1 FROM ohlcv_raw WHERE timeframe = '5m' AND "timestamp" < old_start) THEN
        RAISE EXCEPTION '717: raw 5m bars exist before %', old_start;
    END IF;

    UPDATE session_window_price SET build_start = new_start;
    GET DIAGNOSTICS rows_changed = ROW_COUNT;
    UPDATE session_window_price_build SET build_start = new_start;

    IF rows_changed <> rows_before
       OR (SELECT count(*) FROM session_window_price WHERE build_start = new_start) <> rows_before
       OR (SELECT count(*) FROM session_window_price_build WHERE build_start = new_start) <> 1 THEN
        RAISE EXCEPTION '717: row count moved (% before, % changed)', rows_before, rows_changed;
    END IF;
    RAISE NOTICE '717: % rows and 1 build record now start %', rows_changed, new_start;
END $$;

COMMIT;

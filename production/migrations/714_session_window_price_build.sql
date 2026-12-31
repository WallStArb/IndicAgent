-- 714: the completion record of a session_window_price build (todo 442; 059cd5 review, lead
-- 2026-12-31). A half-built or stale table must not pass S0: the writer opens a record at the
-- start of a full build and closes it at the end, tied to the names it covered, the code and the
-- parameters. Written only by services/session_window_price_writer.py.
-- Reverse: DROP TABLE session_window_price_build.
BEGIN;

CREATE TABLE IF NOT EXISTS session_window_price_build (
    split_horizon timestamptz NOT NULL,
    build_start   date NOT NULL,
    build_end     date NOT NULL,
    code_key      text NOT NULL,
    params        jsonb NOT NULL,
    names         text[] NOT NULL,
    off_basis     text[] NOT NULL DEFAULT '{}',
    started_at    timestamptz NOT NULL DEFAULT now(),
    completed_at  timestamptz,
    PRIMARY KEY (split_horizon, build_start, build_end)
);

COMMENT ON COLUMN session_window_price_build.completed_at IS 'NULL while a build is running or was killed; S0 refuses it.';

COMMIT;

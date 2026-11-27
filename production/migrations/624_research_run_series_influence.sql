-- 624: the influence series of an attempt scored on the persistence-widened statistic (todo 669).
--
-- A member scored with `timing_statistic: e17_persistent` takes its standard error from its influence
-- series (research/timing.py `timing_influence`), not from its D_s. StepM selects on the statistic the
-- member is certified on (lead ruling 2026-11-27), so the ledger stores that series beside the D_s:
-- `influence` over the scored sessions `influence_sessions` (a scored session is not always a tested
-- one, so the dates are their own column), with the overlap and persistence lags its test used: they
-- belong to the stored series, so a failed attempt's row is as testable as a completed one. float8[] like d_s: binary float64, so the stored values are
-- the computed ones bit for bit. All four NULL on every existing row and on every e17 attempt, all four
-- set on a persistent one (the check); the ledger
-- refuses a persistent attempt without them. Written only by the ledger, in the terminal row's
-- transaction, under the existing append-only guard. Adding four nullable columns without a default
-- rewrites no row (plain table, not a hypertable), so no VACUUM clause is owed. Idempotent.

BEGIN;

ALTER TABLE research_run_series
    ADD COLUMN IF NOT EXISTS influence_sessions date[],
    ADD COLUMN IF NOT EXISTS influence double precision[],
    ADD COLUMN IF NOT EXISTS influence_overlap_lags integer,
    ADD COLUMN IF NOT EXISTS influence_persistence_lags integer;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'research_run_series_influence_check'
    ) THEN
        ALTER TABLE research_run_series ADD CONSTRAINT research_run_series_influence_check CHECK (
            (influence IS NULL AND influence_sessions IS NULL
             AND influence_overlap_lags IS NULL AND influence_persistence_lags IS NULL)
            OR (influence IS NOT NULL AND influence_sessions IS NOT NULL
                AND influence_overlap_lags IS NOT NULL AND influence_persistence_lags IS NOT NULL
                AND cardinality(influence) > 1 AND cardinality(influence) = cardinality(influence_sessions)
                AND influence_overlap_lags >= 0 AND influence_persistence_lags >= 0)
        );
    END IF;
END $$;

COMMENT ON COLUMN research_run_series.influence IS
    'Influence series of an e17_persistent attempt over influence_sessions (todo 669); NULL otherwise';

COMMIT;

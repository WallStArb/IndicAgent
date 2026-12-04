-- Migration 652: delete the 590 pre-rebuild feature_ic evaluations (todo 571, the concept-layer
-- reset the owner approved on 2026-10-30: "yes reset it after the rebuild").
--
-- The 288 active feature concepts rest on these rows: feature_ic evaluations dated 2026-09-24,
-- measured on the old feature corpus before the data gate, the rebuild and the 2026-12-03 reset of
-- the counted looks (ledger 2026-12-03b). Feature status is data quality since phase 186 plan 09
-- (D-30, unified design section 11): services/feature_lifecycle.py writes one data_quality
-- evaluation per governed feature per window and moves a concept between active and shadow_only.
-- After this migration, the lifecycle run on the rebuilt corpus (todo 571, at its slot) is the only
-- evidence any feature status rests on.
--
-- Statuses are not touched here: record_transition (ConceptRegistryService) is the sole status
-- writer, and no code path promotes candidate to active except a per-concept operator override, so
-- a demotion to candidate would strand every feature. No compute, measure or recorder path reads a
-- feature's status (the recorder reads concept rows by domain only).
--
-- Guard: concept_evaluation has no trigger or rule (checked 2026-12-04), so no guard is disabled.
-- The DO block refuses unless the rows are exactly the 590 feature_ic rows of 2026-09-24 and no
-- other feature_ic row exists; a rerun after the delete is a no-op. Back up first (todo 571 step 1).
-- No table is rewritten, so no VACUUM clause is owed (concept_evaluation is not a hypertable).
-- Rollback: pg_restore the concept_evaluation backup written before this migration.

BEGIN;

DO $$
DECLARE
    n_target bigint;
    n_feature_ic bigint;
BEGIN
    SELECT count(*) INTO n_target FROM concept_evaluation
     WHERE evidence_kind = 'feature_ic' AND evaluated_at >= '2026-09-24' AND evaluated_at < '2026-09-25';
    SELECT count(*) INTO n_feature_ic FROM concept_evaluation WHERE evidence_kind = 'feature_ic';
    IF n_feature_ic = 0 THEN
        RAISE NOTICE 'migration 652: no feature_ic evaluation left; nothing to delete';
    ELSIF n_target <> 590 OR n_feature_ic <> 590 THEN
        RAISE EXCEPTION 'migration 652 refuses: % feature_ic rows dated 2026-09-24 and % feature_ic rows in all, expected 590 and 590',
            n_target, n_feature_ic;
    END IF;
END $$;

DELETE FROM concept_evaluation
 WHERE evidence_kind = 'feature_ic' AND evaluated_at >= '2026-09-24' AND evaluated_at < '2026-09-25';

COMMIT;

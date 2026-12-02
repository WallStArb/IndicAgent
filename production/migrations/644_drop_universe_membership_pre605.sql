-- Migration 644: drop the stage 2 pre-reset record copies (todo 711 item 3, lead ruling 2026-12-01).
--
-- Migration 605 kept the old stage 2 build as universe_membership_pre605 (858,454 rows) and
-- universe_membership_build_pre605 (278 month-ends) before the placement-amendment reset. They are
-- insert-only records, no code reads them, and a verified pg_dump of both sits at
-- data/backups/stage2-membership-pre605-20261121/ (counts.txt reads 858454|278|0|0).
--
-- The rollback window closes when the first counted 1d sweep record ends: after that every counted
-- result rests on the new membership and returning to the old one has no consumer. Apply only then.
--
-- The migration aborts unless the copies hold exactly the dumped counts, so it never drops a copy
-- that differs from the verified dump. Two empty copies pass too: that is the integration template
-- (migration 605's replay stub creates them empty), and dropping an empty copy loses nothing. Both tables are plain tables (not hypertables, not
-- compressed), so no VACUUM clause is owed. Their insert-only and no-truncate triggers go with
-- them; the shared function universe_membership_insert_only() stays (the live tables use it).
-- Rerun semantics: when both copies are already gone the check is skipped and IF EXISTS no-ops.
--
-- Numbered after 640 to 642 (held on the re-pin batch branches); apply in order with them.

BEGIN;

DO $$
BEGIN
    IF to_regclass('universe_membership_pre605') IS NULL
       AND to_regclass('universe_membership_build_pre605') IS NULL THEN
        RETURN;
    END IF;
    IF (SELECT count(*) FROM universe_membership_pre605) <> 858454
       OR (SELECT count(*) FROM universe_membership_build_pre605) <> 278 THEN
        IF NOT EXISTS (SELECT 1 FROM universe_membership_pre605)
           AND NOT EXISTS (SELECT 1 FROM universe_membership_build_pre605) THEN
            RETURN;
        END IF;
        RAISE EXCEPTION 'the pre605 copies no longer hold the 858454 rows over 278 month-ends of the '
            'verified dump (data/backups/stage2-membership-pre605-20261121): nothing is dropped';
    END IF;
END
$$;

DROP TABLE IF EXISTS universe_membership_pre605;
DROP TABLE IF EXISTS universe_membership_build_pre605;

COMMIT;

-- Migration 650: drop the stage 2 pre-reset record copies (todo 711 item 3, lead ruling 2026-12-01).
--
-- Migration 605 kept the old stage 2 build as universe_membership_pre605 (858,454 rows) and
-- universe_membership_build_pre605 (278 month-ends) before the placement-amendment reset. They are
-- insert-only records, no code reads them, and a verified pg_dump of both sits at
-- data/backups/stage2-membership-pre605-20261121/ (counts.txt reads 858454|278|0|0). After this
-- migration the dump is the only copy of the old build: it is also on ubuntu2 at
-- /home/bg/backups/indicagent/stage2-membership-pre605-20261121/ (sha256 verified 2026-12-01).
-- RESTORE HAZARD: the dump holds the source tables universe_membership and universe_membership_build,
-- not the _pre605 copies, so restore it into a scratch database only; a pg_restore --clean into
-- indicagent would drop the live membership.
--
-- The rollback window closes when the first counted 1d sweep record ends: after that every counted
-- result rests on the new membership and returning to the old one has no consumer. Apply only then.
--
-- The migration locks both copies (ACCESS EXCLUSIVE, so no insert slips in before the drop), then
-- aborts unless they hold exactly the dumped counts, so it never drops a copy that differs from the
-- verified dump. Both tables are plain tables (not hypertables, not compressed), so no VACUUM clause
-- is owed. Their insert-only and no-truncate triggers go with them; the shared function
-- universe_membership_insert_only() stays (the live tables use it). Rerun semantics: when both
-- copies are already gone (also the integration template, which never holds them) the block does
-- nothing and IF EXISTS no-ops.
--
-- Numbered after 640 to 642, 648 and 649 (landed together in the batch 723 window); apply after them, in order.

BEGIN;

DO $$
BEGIN
    IF to_regclass('universe_membership_pre605') IS NULL
       AND to_regclass('universe_membership_build_pre605') IS NULL THEN
        RETURN;
    END IF;
    LOCK TABLE universe_membership_pre605, universe_membership_build_pre605 IN ACCESS EXCLUSIVE MODE;
    IF (SELECT count(*) FROM universe_membership_pre605) <> 858454
       OR (SELECT count(*) FROM universe_membership_build_pre605) <> 278 THEN
        RAISE EXCEPTION 'the pre605 copies no longer hold the 858454 rows over 278 month-ends of the '
            'verified dump (data/backups/stage2-membership-pre605-20261121): nothing is dropped';
    END IF;
END
$$;

DROP TABLE IF EXISTS universe_membership_pre605;
DROP TABLE IF EXISTS universe_membership_build_pre605;

COMMIT;

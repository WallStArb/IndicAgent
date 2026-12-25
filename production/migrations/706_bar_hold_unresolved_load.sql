-- 706: the unresolved_load hold reason (todo 650, lead ruling 2026-12-25).
--
-- The 1d derivation holds a name whose sessions after the archive end were loaded by a recorded
-- load that left its identity unresolved. The row lets the month-end guard of
-- services/universe_membership_writer.py excuse the underived bars, only on days such a load
-- covers, listing and counting the names; a day in no recorded load still refuses. The derivation
-- releases the hold once a later load vouches for the days. An unrecorded split is never held this
-- way.
--
-- Apply after 703 (703 re-run afterwards would drop this reason). Idempotent: the constraint is
-- dropped and re-added.

BEGIN;

ALTER TABLE bar_hold DROP CONSTRAINT bar_hold_reason_check;
ALTER TABLE bar_hold
    ADD CONSTRAINT bar_hold_reason_check
    CHECK (reason IN ('unclassified_rescale', 'slot_coverage_gap', 'identity_doubt',
                      'unresolved_load', 'release'));

COMMIT;

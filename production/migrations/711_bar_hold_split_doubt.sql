-- 711: the split_doubt hold reason (todo 650, lead ruling 2026-12-27).
--
-- The 1d derivation keeps a name with sessions after the archive end off canonical while the splits
-- list and the recorded split rows disagree (unrecorded, misdated or duplicated). The row makes
-- that a recorded, reason-coded hold: ledger 2026-12-26a accepts a missing session only with a raw
-- bar absent or an open hold, and the month-end guard excuses a held name, listing it. The
-- derivation releases the hold once the doubt is gone. A missing splits capture is no hold.
--
-- Apply after 706 (706 re-run afterwards would drop this reason). Idempotent: the constraint is
-- dropped and re-added.

BEGIN;

ALTER TABLE bar_hold DROP CONSTRAINT bar_hold_reason_check;
ALTER TABLE bar_hold
    ADD CONSTRAINT bar_hold_reason_check
    CHECK (reason IN ('unclassified_rescale', 'slot_coverage_gap', 'identity_doubt',
                      'unresolved_load', 'split_doubt', 'release'));

COMMIT;

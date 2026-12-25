-- 703: the identity_doubt hold reason (todo 650).
--
-- ops_massive_identity_check flags a name whose open Massive ticker may now belong to another
-- security. The loader leaves it out from that night on, but its raw rows of earlier nights are
-- already stored, so the daily stage would still derive canonical bars from them. The loader now
-- holds every flagged name on 1d and 5m before it loads anything: the daily and grid stages skip
-- it, and
-- the month-end guard of services/universe_membership_writer.py refuses while a candidate is held for
-- this reason (every other reason excuses an underived bar there). The hold ends only by a release
-- row, after a ruling (ops_split_detect --release-hold).
--
-- No factor and no affected span; the check's reason is the detail. The append-only trigger, the
-- release row rule, bar_hold_current and the one writer (services/bar_hold.py) are untouched.
--
-- Idempotent: the constraint is dropped and re-added.

BEGIN;

ALTER TABLE bar_hold DROP CONSTRAINT bar_hold_reason_check;
ALTER TABLE bar_hold
    ADD CONSTRAINT bar_hold_reason_check
    CHECK (reason IN ('unclassified_rescale', 'slot_coverage_gap', 'identity_doubt', 'release'));

COMMENT ON TABLE bar_hold IS
    'Held names (migration 461, plan 185-51; reason slot_coverage_gap by 552, todo 565; reason '
    'identity_doubt by 703, todo 650): a name is held for a timeframe while bar_hold_current has a '
    'row for it, and its canonical bars stay as they are. Reason unclassified_rescale: a constant '
    'vendor rescale whose factor is no recognised split ratio (never a corporate_action row). '
    'Reason slot_coverage_gap: a 5m name whose worst-year slot_coverage share sits below the '
    'threshold because Alpaca SIP has no bar for a slot in which no trade printed; the failing '
    'share, threshold and verdict time are the detail. Reason identity_doubt: a name whose '
    'open Massive ticker may now belong to another security; it blocks the month-end build. The '
    'daily stage skips held names (the grid stage those in identity doubt), D7 reports them. One writer: services/bar_hold.py under '
    'bar_derivation_writer. Append-only; a release is a new row whose releases names the hold.';

COMMIT;

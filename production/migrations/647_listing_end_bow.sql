-- Migration 647: listing_end row for BOW (ledger 2026-12-03a; the migration is the sole writer of
-- listing_end). American Family Mutual's all-cash acquisition of Bowhead Specialty Holdings
-- ($34.00 a share) closed 2026-11-30 and the stock was delisted from the NYSE. BOW's last bar is
-- 2026-11-27 in the canonical tables; the Alpaca raw bars (sip_rth 1d and 5m, the 5m last bar
-- 2026-11-27 21:00Z) end there too and the Massive raw sip_flat 1d bars end 2026-11-18. Alpaca answered no_data for BOW on the 2026-12-03 04:48Z nightly. Yahoo's
-- daily series ends the same way: 2026-11-27 close 34.05 on 2,707,920 shares, 2026-11-30 a flat
-- 34.05 on volume 0 (a carry-forward, the day the deal closed), and no row for 12-01 or 12-02.
-- Migration 643 held BOW's session_coverage on the reading "one vendor-absent no-trade session";
-- the name never traded again, so by 2026-12-03 its freshness_1d (3 sessions behind against a
-- maximum of 2) failed the corpus pilot check (d2_landed, 07:32Z). Recorded as a listing end, the
-- 1d verdicts judge BOW to 2026-11-27, so session_coverage, freshness_1d and proven_start_1d pass
-- without a new hold; the 643 holds stay as history. Reason `acquired`, as for WBD and CCO. The
-- Form 25 accession is not recorded. Idempotent; no table is rewritten, so no VACUUM clause is owed.
-- Takes effect in a verdict only after `ops_member_verdicts_1d.py --symbols BOW --apply`.
-- Rollback: a later listing_end row superseding this one (the table is append-only).

BEGIN;

INSERT INTO listing_end (symbol, last_session, reason, evidence)
SELECT 'BOW', DATE '2026-11-27', 'acquired',
       '{"source": "vendor tape, ohlcv_request and Yahoo daily bars", "note": "American Family Mutual acquisition of Bowhead Specialty Holdings ($34.00 cash a share) closed 2026-11-30 and the stock was delisted from the NYSE; the BOW series ends: last alpaca 1d and 5m bar 2026-11-27, last massive 1d bar 2026-11-18, alpaca no_data for BOW on the 2026-12-03 nightly; Yahoo daily bars show 2026-11-27 close 34.05 on 2,707,920 shares, a flat 34.05 on volume 0 on 2026-11-30 and no row after; reported closed on 2026-11-30 by American Family and Insurance Journal (2026-12-01); the Form 25 accession is not recorded; ledger 2026-12-03a"}'::jsonb
WHERE NOT EXISTS (SELECT 1 FROM listing_end le WHERE le.symbol = 'BOW');

COMMIT;

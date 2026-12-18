# Vendor adjustment basis study: IBKR SMART vs Tradier 1d (stub)

Status: stub 2026-12-18. Complete 2026-10-07 (plan 185-37): rule pre-registered `a2d9ca6e1`, results `038a5774c`, applied `43196882c` (per 185-37-SUMMARY). The full prior text is in git history: `git log --follow -- docs/research/vendor-adjustment-basis-study.md`; last full commit `cb6e4c68f`. Siblings: `docs/research/stale-tradier-heads-policy.md` (follow-on, plan 185-49) and `docs/research/1d-primary-swap-evidence.md` (the swap to IBKR primary from D = 2026-10-07; the study decides only bars before D). The IBKR source has since been removed (`.claude/rules/market-data.md`).

## Decision rule (pre-registered)

1. A run is at least `threshold.bar_integrity.vendor_ratio_run_min_sessions` sessions where the IBKR/Tradier close ratio leaves `threshold.bar_integrity.fallback_basis_tolerance_bp` (APR at run time: 10 bp, 5 sessions).
2. At each boundary the continuous vendor is the one whose own close-to-close move is below its 99th percentile over the surrounding 250 sessions (125 each side) while the other's is not; a corporate action in the boundary window casts no vote.
3. Tradier stays primary unless Tradier is the discontinuous side with no explaining corporate action and IBKR is continuous; then an exception row sets primary ibkr over the run (valid_from the first session, valid_to the day after the last).
4. Spin-offs: if Tradier adjusts history and IBKR does not, Tradier is already right and no row is written. Undecided runs get no row and are listed by name.

## Results

- 1,037 names with both vendors; 459 with a basis run; 2,173 runs: 100 decided ibkr, 29 decided tradier, 2,044 undecided on 375 names (1,978 of them drifts with both vendors in range, 64 with a shock at a boundary). The D7 detector decided 65; the rule decided 66 it left open.
- Decided runs are not drift: the ratio is a constant factor (2.0, 0.5, 3.0, 4.0, 16, 0.04) that returns to exactly 1 on one date, mostly Tradier history on a stale split basis (25 runs ending 2011-05-20, 8 ending 2015-09-10, 6 country ETFs ending 2016-11-04).
- Name-dates where both vendors' raw closes differ by more than 1%: 216,056 on 821 names; 97.2% inside basis runs, 2.6% isolated, 0.3% other.
- Range-end deviation (it only withholds rows): 45 runs on 45 names were withheld because Tradier holds earlier dates on the same stale basis (67,209 head dates), and 2 WBD runs because IBKR printed a flat price on zero volume. Both led to todo 508.
- Known cases: IBM and LEN (Tradier adjusts for the spin-off, IBKR does not; Tradier right, no row), BDX (both adjust, by factors differing 1.8%; undecided), RJF (Tradier continuous), REX (IBKR continuous, already IBKR), ETHA (no current-scale IBKR answer).

## Applied

30 IBKR exception rows on 25 names (BIL, BNO, BWX, CHTR, COPX, DNTH, GDXJ, HYG, IWC, NVDA, SIL, THC, UNG, URA, VCIT, VCSH, VIXM, VIXY, XBI, XHE, XLB, XPH, XSD, XTN, YUM), 2026-10-07 18:57 to 19:15 UTC. Re-derivation: 18,922 changed, 49 new, 6 removed (UNG Tradier-only dates), 18,928 revision rows. D7 `vendor_basis_run` failures fell from 46 to 31.

Rollback: the table trigger allows an UPDATE to close only an open row, and a row bounded by the rule is closed from insertion, so these 30 rows are permanent; reversing one needs a migration. The old bar values are in `ohlcv_revision`.

## Undecided runs

28 names withheld for the head seam, EWT (IBKR move 0.033085 against its 0.032910 percentile), KDP (2018-07-10, both vendors out of range), PATK (decided tradier, canonical IBKR), and FTV, IP and STE (decided tradier, canonical IBKR under 185-38 rows). All went to todo 508 and then `docs/research/stale-tradier-heads-policy.md`.

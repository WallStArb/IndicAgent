# Stale-basis Tradier heads and the 185-38 rows contradicted by continuity (stub)

Status: stub 2026-12-18. Applied 2026-10-08 (todo 508, plans 185-49 and 185-50): 38 head rows written and re-derived, FTV, IP and STE rows closed and re-derived, the rest handed to todo 512. The full prior text is in git history: `git log --follow -- docs/research/stale-tradier-heads-policy.md`; last full commit `3ebe04685`. Follows `docs/research/vendor-adjustment-basis-study.md`; evidence for the swap is `docs/research/1d-primary-swap-evidence.md`. Tradier funding and the IBKR source are gone (`.claude/rules/market-data.md`). Todo 512 (`.planning/todos/pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md`) cites the "Name sets" and "H2 checked exactly" sections below.

## Decision rule (2026-10-08, fixed before any apply)

A head row is one 1d symbol row, primary ibkr, no fallback, valid_from the name's first observation, valid_to the day after the run's last session, when all hold: H1 the run is decided ibkr by the 185-37 rule and was withheld only for the head seam; H2 the head is on the run's stale basis (median LEGACY/Tradier ratio within the fallback tolerance of the run's start ratio, or with no LEGACY dates Tradier's own move into the run is below its 99th percentile); H3 no 5% ratio step inside the run where IBKR alone is out of range; H4 the bar-level preview removes only head dates and Tradier-only dates inside the run and changes nothing outside the range. Closure: close an open 185-38 row at its first day plus one when continuity says Tradier is the continuous side. Wrong-basis data becomes holes; raw observations stay.

## Name sets

- Head rows (38 final: the 37 names below plus OUT; EWS failed the exact H2 check): AAON, ABT, ADP, BAX, BDX, BF.B, CAH, CHD, COP, CVBF, DRI, DUK, EBAY, EQT, EWI, EWJ, EWM, EWU, FIS, FLO, GL, IBB, IRM, KIE, KMB, MAS, MS, NI, NSC, PPL, ROST, SPG, TT, VTR, VZ, WMB, XRT, plus OUT (row 2011-05-27 to 2014-11-18, excluding 115 Tradier dates before its 2014-03-28 listing).
- Closed 185-38 rows (3): FTV, IP, STE. IBKR rows written: none. Undecided, handed to todo 512 (14): BNY, CF, CPAY, MGM, WELL (IBKR steps inside the run), DOV, EWT, ELE, LION, W, KDP, PATK, NEXN, EWS.

## H2 checked exactly (2026-10-08, before the first apply)

37 of the 38 candidates pass; NSC's 8-session run gives 1.02 bp. EWS fails: its three LEGACY head dates give a median 2.002083 against 2.000000, 10.42 bp against the 10 bp tolerance (Tradier's stale closes are rounded to the cent). By the rule EWS gets no row and joins the todo 512 list.

## Applied

- Rows 2026-10-08 20:14:58 to 20:15:26 UTC: 38 head rows inserted, 3 closed, 0 refused. Daily re-derivation of the 38 names: 2 new (EWM, EWU), 50,056 changed (tradier to ibkr_named), 54,565 removed (head dates and Tradier-only run dates); a dry run afterwards shows 0/0/0.
- D7 after: `vendor_basis_run` failures 35 to 13 (CF, CPAY, DOV, ELE, EWS, EWT, KDP, LION, MGM, NEXN, PATK, W, WELL). EWJ, EWM and EWU newly fail `session_coverage` on 6 in-run holes each.
- FTV, IP and STE were stopped by the revision waiver, which could not see a close. Plan 185-50 added migration 460 (`bar_source_policy.closed_at`, stamped by the append-only trigger; the three closes backfilled at 2026-10-08 20:15:26.826 UTC). The apply then ran new/changed/removed FTV 0/2,579/14, IP 0/2,618/2,414, STE 0/3,866/1,166; `policy_conformance` failures 3 to 0 and `canonical_recompute` 4 to 1 (CTVA, todo 515).
- Consequence: IP keeps about half its sessions and STE about three quarters (`session_coverage` now fails on FTV 0.9942, IP 0.5203, STE 0.7681). Whether IP and STE are worth keeping at that coverage is a todo 512 question; FTV keeps one when-issued IBKR bar (2016-06-13) because the append-only table cannot shorten a row below one day.

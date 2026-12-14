---
objective: O1
status: pending
priority: P0
filed: 2026-12-14
source: read-only scan while filing the D-suffix holes (todo 782), senior dev 0f15f1
claimable: false
---

# Canonical 1d carries vendor-listed splits that were never recorded

## What

346 splits in the Massive splits reference (288 universe names, 69 ever tier_5m) have no
`corporate_action` record within 45 days, and the last close before and first close on or after the
execution date differ by the split ratio (within 25 percent). 193 of them (177 names, 63 tier) have
a universe member year in or after the split year. Examples: ETFC 1:10 reverse split 2010-06-02
(close 1.42 then 11.82), CALM 2-for-1 2004-04-26 (14.31 then 6.96). `src/intelligence/research/`
reads canonical with no split step of its own, and `split_continuity` passes for ETFC.

This is the split-shaped class the data gate blocks on: the price step is the tape witness and the
Massive reference is the vendor.

## Not done

Not adjudicated per name, no Yahoo witness, no trace of which names a counted record reads, and no
finding of why the A3 sweep and todo 646 missed them.

## Next

1. Lead ruling before the 1d read or any promotion: which recorded looks read an affected name.
2. Find why the sweeps missed them.
3. Record the splits through the split-row path, re-derive canonical 1d, rescan to zero.

The scan is `ops` scratch work, not yet in the repo: list and script are
`logs/lead/unadjusted-splits-1214.tsv` and `logs/lead/unadjusted-splits-scan-1214.py` (untracked).

## Lead ruling 2026-12-14 (owner veto reserved)

Fix before `select_books` is read; the 0.1% exposure does not make a split-shaped break a disclosure. Scope: the splits
that touch a member session (119 candidates, 109 names) and the member-year D-suffix runs (todo 782); other classes are
disclosed with counts. One re-record, folded with the 439 bound and slot K, so the key moves once; slot K checklist
Part 0 item 1 (select first) no longer applies to the pre-fix record. Order: 771 recheck, 746 capture and K replays on
old data first; then split writes, re-derivation, feature rebuild, record, `select_books`. Before the new pin, a check
fails on a vendor split on a member-year name with no `corporate_action` record and a visible level step. How the
1,896 recorded looks are counted against the re-record is the owner's ruling.

## Built 2026-12-14 (wip/781-split-records, not landed)

Finder, writer path, `split_records` precondition, APR migration 680. Dry run on pre-write data, member sessions:
97 rows to write (68 confirmed at a recognised ratio, 29 witnessed by the Yahoo split calendar), 13 listed
spin-offs (12 new), 18 unwitnessed and disposed, 5 held for todo 782 (ETFC 2010-06-02, CTIC 2007-04-16 and
2011-05-16, FNSR 2009-09-28, ROSG 2011-07-07). The check fails on 102 until the rows are written and canonical is
re-derived, then on the 5. 95 unrecorded member splits execute after `alpha.validation.oos_start`; their
in-sample 1d is all Massive, so they make no seam there.

## MCOM and the two missed classes (2026-12-14)

Dry run at migration 680's nine values: 150 rows (was 114). Two causes of the 36:

- A split on the day of a rename is filed under the old ticker, whose span ends that day (MCOM as HLBZ,
  2023-03-31). `attribute` now falls back to the session before when nobody holds either label (8 new rows).
- A large split-day move pushed the step past `visible_tol`, so the split read `no_step` and passed the check
  silently (MCOM, 1-for-50 on a 37 percent fall). A split in `split_gap_witnessed.csv` is visible when the step
  sits nearer the factor than no change (28 names witnessed on Yahoo).

Open: 34 member splits have the same shape with no Yahoo witness (delisted or suffixed names; IRON 2022-12-30
conflicts, Yahoo 1:30 against Massive 1:10). Also unattributed and not covered: a split filed under the new
ticker before the ticker_event rename date (SPGM, SPIP, SPTI 2019-09-23).

## Second-witness rule and level-step triage (2026-12-14, lead ruling)

A vendor split with no Yahoo witness is visible when the step sits nearer the factor than no change and the residual
is within `reverse_residual_ratio`. SPGM, SPIP, SPTI and DFDV, filed under the ticker taken later, are read through
their witnessed rows (attribution `restated`). Dry run: 173 rows. Not written: 15 member splits past the bound.

Lead rulings: a Yahoo-witnessed split whose ticker's own spans bracket the execution date is attributed
(`identity_hole`) and gated whatever the bar gap: CWEB, ERY, YINN, AVTX, GOVX, SPRB written, 179 rows. NCT x2 and
SONN are disposed `identity_hole_unwitnessed` (no tape witness across a 62-day hole). QTTB 2024-03 reads
`route_conflict` in the calendar audit (canonical is the massive route), so it lands as an operator row with the
commit step: `ops_split_calendar_audit.py --apply-rows config/corporate_actions/split_rescale_rows_2026_12_14_qttb.csv
--commit` (dry run writes 1 of 1). Level steps 2003 to
2022 are unscanned, not a pin precondition.

Level-step scan (2023 to 2026, before `oos_start`, 1,984 steps; 2003 to 2022 untriaged): 1,270 with no Yahoo split,
614 with no Yahoo data, 87 already in the rows, 13 Yahoo splits not in them. Of the 13: MDU, CXT, SPHR, VYX are spin-offs; CANG has no
vendor record; PYPY, PLRZ, IBIO, OKUR are not member-read; QTTB 2024-03 is member-read with the vendor date one
session early (Yahoo 03-26), for the calendar audit path; SPRB, AVTX, GOVX are identity holes.

Past the bound (lead ruling at go): RGC 2025-06-16 and TNXP 2024-06-10 are Yahoo-witnessed and written (181 rows);
the other 13 are disposed `member_split_unwitnessed_past_bound` and disclosed, DRYS 2017-06-22 among them
(residual 0.4066 against 0.4055, confirmed by company filings, no Yahoo history).

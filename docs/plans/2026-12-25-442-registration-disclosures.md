# 442: what the registration entry and the result must state

Status: draft for the lead, 2026-12-25, written before the counted run. It files nothing and charges no look. The entry
itself needs the owner's confirmation (todo 442). Items marked "re-measure" carry numbers taken before option A or
before the dividend load was corrected.

## Owner rulings to quote

| Item | Quote, relayed by the chief |
|---|---|
| Judged on the 1d attempts only (12-22, before 23:58Z) | "yes, waive the all-timeframe condition for 442" |
| One declared rerun (12-22, before 23:34Z) | "yes, allow one declared rerun when a run recorded no result"; counts as an extra test. **Not yet in the ledger; required before the run** |
| 2026 stays unseen (before 00:07Z 12-23) | "yes keep it unseen if jimnsimons and renaisance would" |
| Price change alone where no dividend is on record (12-24 about 17:02 EST) | "id do A" |

## Ridge floor: refits that fall back to lambda 100 (re-measure)

Split columns raise the column count in the `min_obs_fraction` floor. Availability only, at `d89af426a`
(`logs/lead/442-fitfloor-7ad43e.json`); none of the 194 scored refits is skipped.

- All five inner blocks below the floor, lambda 100 (25): 2009-11-03, 2009-12-03, 2010-01-05, 2010-02-04, 2010-03-08,
  2010-04-07, 2010-05-06, 2010-06-07, 2010-07-07, 2010-08-05, 2010-09-03, 2010-10-05, 2010-11-03, 2010-12-03,
  2011-01-04, 2011-02-03, 2011-03-07, 2011-04-05, 2011-05-05, 2011-06-06, 2011-07-06, 2011-08-04, 2011-09-02,
  2011-10-04, 2011-11-02.
- Some inner blocks below the floor (7, blocks of five): 2011-12-02 (4), 2012-01-04 (4), 2012-02-03 (4), 2012-03-06 (3),
  2012-04-04 (3), 2012-05-04 (3), 2012-06-05 (2).

## Universe

- Survivor-conditioned total return; survivorship is measured and disclosed, never a gate.
- 13 names are in no universe month: ACA, ACVA, BZH, CCO, CRH, FTAI, KVUE, LXP, MSGS, PSKY, QRVO, ROKU, WBD. Todo 848
  counts 1,212 name-months 2016 to 2026-10 (146 in 2025, about 0.2% of the cross-section); ledger 25d counts 1,776
  snapshot months, a different base. The 1d run `9e302e3b` omits the same names.
- Early 1d history (ledger 25d): 39 names lack sessions before their first identity span (238 name-years; GE, HON, HPQ
  and AIG from 2008 among them) and 270 more miss 63 or more sessions (502 name-years). Not missing at random; member
  counts undercount.
- Years 2003 to 2006 and 2009 are under the 2,950 member floor.

## Dividends (option A)

- Tilt against dead names of 0.5% to 1.9% a year, written beside the result (ledger 25a; the bound is not re-run).
- 198 informative members against 199 certified: `dividend_yield` is blanked.
- Known defects (ledger 25c, which replaces 25a's list): 195 stored rows on eight old holders may belong to another
  company (146 applied to members); undecided-owner rows stay (4,673 applied to members, todo 846); `TNL` 13, `GCI` 4,
  `TCF~814184` 8 pre-existing rows; 13 inserted events not applied; other wrong rows at or below 0.10 are unchecked;
  153 wrong inserts were withdrawn (23 and 130).
- Taken as price losses (ledger 25a): 174 late-declared events at or below 0.10 on 116 member names; 2,395 unstored gap
  rows on 276 member names; above 0.10 a later declaration splits the name (two events before 2025-12-24).

## Shares to re-measure on the option A panel (no fit, no look)

Old-rule values at `d89af426a` (`logs/lead/442-noexit-counts-1224.json`): no exit inside the hold 0.255% of member cells,
0.071% of live cells; 5,550 of 12,857 names never dividend-covered; 2,214 names split, 28% of cells in split names. Count
the no-exit cells by cause (delisting, segment break); they score zero.

## Method and reading limits

- Gross attempt: no costs, no horizon rule. Net expectation at promotion uses simple returns of held positions, reported
  beside the log figure (log residual sums flatter a tilt to rising volatility; size unmeasured).
- Certificate limits (preregistration section on what it does not cover): cells at 600 names against 2,000 to 3,900 real
  ones; real cross-correlation and missingness covered only in kind. Add whatever Part C records.
- Targets use the stored daily open, which matched the official opening print on 62% of name-sessions in a 33-session
  2026 scan (mean gap 5.5 bp; ledger 25e).
- Model-shaped book (ledger 23b): the freeze record names each model and its cutoff; the forward span starts after the
  latest one; promotion uses a shrunk gross figure whose method is not yet declared.
- Data gate: isolated and undecided bar breaks are disclosed by class count. **Counts to take from the gate's pass
  record; not collected here.**
- Segment tables: ledger 25f, including its as-built defect.

## `informed_by`

The 1,896 counted 1d attempts on the same member recipes and their read (ledger 16a; no member, sign or setting was
chosen from it, per the preregistration, which predates it); ledger 25e (required for members that use the opening
print or overnight legs, such as `overnight_gap`).

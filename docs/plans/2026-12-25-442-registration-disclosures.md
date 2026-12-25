# 442 registration entry: what changed since the 12-24 draft

Status: draft for the lead, 2026-12-25, before the counted run. It files nothing and charges no look.

The entry text is `logs/lead/442-registration-entry-DRAFT-1224.md`. It already carries the ridge-floor refit dates, the
duplicate members, the exit and split shares, the tail zeros, the persistence-lag ceiling and contingency, the
simple-return basis, the waiver and the pass, charging and read rules. It was written before option A (ledger 25a), so
the items below replace or add to it.

## Stale in the draft

| Draft says | Now |
|---|---|
| Spec hashes `3ea10ee9` and `c9eca782`, also in `--last-session-attempt` | Book `8fa6d196c84c`, family `88629601f09c` (ledger 25d); take the full book hash from the rehearsal record |
| Head `d748d7092`, its bind rule and pin `65e35ba3` | Fix head `716ff1c15`, rule commit `578452d18`, persistent StepM `4a9c3d44b4af` (ledger 25b, 25d) |
| Coverage-denominator disclosure | Drop: `d748d7092` is not used and `dividend_yield` is blanked |
| 199 members | 199 certified, 198 informative (ledger 25a) |
| 5,550 names outside the panel for want of dividend coverage | Option A takes the price return instead, so re-measure; the lead rules whether "survivor-conditioned" still describes why |
| Refit dates and fold counts, exit causes, split counts, all at `d89af426a` | Re-measure on the option A panel: without coverage re-entry splits the refit list may change entirely. Also give the price-only share of member cells |
| Segment disclosure (747) and a regime table are reported | Segments: ledger 25f, with its as-built defect. The runner writes no regime table and no size segment on a book; say so as a deviation from preregistration section 8 |

## Missing from the draft

- **Dividend tilt** of 0.5% to 1.9% a year against dead names, beside the result (ledger 25a). The 1.9% is not a ceiling,
  and the owner sees the bound before the run.
- **Dividend defects** (ledger 25c, which replaces 25a's list): 195 stored rows on eight old holders may belong to
  another company (146 applied to members); undecided-owner rows stay (4,673 applied to members, todo 846); 13 inserted
  events are not applied; `TNL` 13, `GCI` 4 and `TCF~814184` 8 earlier rows; 153 wrong inserts withdrawn; other wrong
  rows at or below 0.10 are unchecked. Undecided events kept: `RUK`, `RPI`, `BIOP`, `MFIC`, `TWMC`, `IKNX` (25c);
  `BN~00C9KL89` and `CAMT` (846).
- **Taken as price losses** (ledger 25a; counted before the 25c load, re-measure): 174 late-declared events at or below
  0.10 on 116 member names and 2,395 unstored gap rows on 276. Above 0.10 a later declaration splits the name.
- **13 names in no universe month** (848): ACA, ACVA, BZH, CCO, CRH, FTAI, KVUE, LXP, MSGS, PSKY, QRVO, ROKU, WBD.
  1,090 name-months from 2016 to 2025 (146 in 2025, about 0.2% of the cross-section). Ledger 25d counts 1,776 snapshot
  months, a different base. Run `9e302e3b` omits them too.
- **Early 1d history** (ledger 25d): 39 names lack sessions before their first identity span (238 name-years) and 270
  more miss 63 or more sessions (502 name-years); not missing at random.
- **Thin years:** 2003 to 2006 and 2009 are under the 2,950 member floor.
- **Certificate scope:** cells at 600 names against 2,000 to 3,900 in 2004 to 2016 and 5,576 members at end-2025.
- **Rehearsal** (ledger 24e, 25d): the full-width static-size verdict was not rehearsed, and the narrow step read real
  raw returns.
- **Stored open:** matched the official opening print on 62% of name-sessions of a 33-session 2026 scan (mean gap 5.5 bp;
  ledger 25e).
- **Data gate:** isolated and undecided bar breaks by class count. To take from the gate's pass record.
- **Owner quotes:** the launch-gate loosenings (ledger 24a, 24c, 25d), "id do A" (25a) and "yes and no" on the 195 rows
  (25c). The one-declared-rerun ruling ("yes, allow one declared rerun when a run recorded no result") is not yet in the
  ledger and must be before the run.
- **`informed_by`:** ledger 25e (members that use the opening print or overnight legs, such as `overnight_gap`), and the
  voided-era feature IC looks of preregistration section 12.

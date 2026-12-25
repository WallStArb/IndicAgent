# Dividend data review, 2026-12-24

Status: the validation thresholds below were written 2026-12-24 before any query that tests the fix, and are fixed. Owner, typed in the lead window the same day: "We also need to fix/correct our dividend data if you are planning to use it as a feature".

Decided since: no purchased source, and option A for 442 only (owner 2026-12-24, quoted in todo 846). So 442 needs neither the zero-coverage rule nor the feature rebuild. The thresholds stand for any other use of the data. The full review text is in git: `git show 0e3f932c5:docs/plans/2026-12-24-dividend-data-fix.md`.

## What is wrong, measured

Universe: 12,857 names; 976,346 member-months from 2004 to 2025-12-23.

- Who is missing is the main defect. Dividends are known for 100% of member-months of live names and 47% of names marked inactive, because Yahoo was only asked about names active now. 375,615 member-months (38.5%) are unknown: 25.9% on names with no listed dividend, 5.5% before the first, 4.4% in gaps, 2.6% after the last.
- "Inactive" does not mean dead: of the 5,682 names with no coverage row, 1,596 were members in September or October 2026.
- Lost on rename: Massive files old dividends under the current ticker, and we look the ticker up as of the ex-date. COH, ACE, MHFI and SLW read as having none. The company link recovers 2,484 records on up to 190 names.
- Given to the wrong company: ten names and 197 events, supported by Yahoo (`CB~20171`, `SR~93456`, `GEN~00Q4FY01`, SAFE, FNF, CAL, WTW, JCI, T, old JEF). Yahoo has the fault too (RBC).
- Halved: a regular and a special payment of one size on one day are stored once (84 dates, 51 names).
- The feature adds up events the panel refuses: up to 611 events on 441 names above the 10% yield rule.
- Coverage looks ahead: a gap, a stopped payer and the payment interval are all judged with later records.
- Vendors agree on shared dates: 80 of 30,478 differ by more than 10% and 2 cents. V4 allows no unexplained split-ratio case, so it fails today.
- Massive carries cash only, so spin-offs stay in prices as losses (todo 516).

## What remains

Proposed order: after the 442 read. Whether the mapped events load earlier is open (todo 846).

| Step | What | State |
|---|---|---|
| 1, 2 | Mapping by company and rule v2, in a module only the writer uses | on main, behind `--massive-rule v2` |
| 4 | Score V1 to V5 from files on the odd half and the fresh sample, once. Stop here if they fail | scorers on `wip/dividend-scoring`; even-half ceiling 93.5% known, under V5's 95% |
| 5 | Save the old rows, delete the wrong-owner and halved ones, load events, coverage and gaps. **Owner yes required for the delete** | needs migration 696 |
| 6 | Feature factory: add dividend facts to the unit digest; give the kernel the panel's 10% rule; full 1d rebuild | `wip/166a8e-dividend-step6` (migration 697); 3.0 h plus about 2 h of checks (last run's times) |
| 7 | V6, V7, dry S0, smoke, memory | |

- Step 5 must delete: the writer keeps the first value stored for a name, date and source.
- Step 6 cannot be skipped: the rebuild's input digest covers bars but not dividends, so a reload alone keeps the old feature with no error. Do not let the rebuild run `ic_measure`, a counted read.
- An edit to `bars/massive_dividends.py`, `bars/massive_symbol_map.py`, `research/dividends.py`, `research/snapshot.py` or `research/runner.py` moves the StepM pin; leave the first two alone until the read.
- After step 6 the Arm 1 replay should no longer match for `dividend_yield`, so a proof on the old corpus runs first.
- Undo: restore the saved rows. If a test fails, its cells stay unknown and the survivor-conditioned label stays.

## Rule v2 as it now stands

The table of thresholds below is unchanged. The rule changed after the development half was read, and one test was affected; both are stated here.

Same rule for live and dead names, from 2003-09-10, inside the company's own ticker spans:
1. Events come from Massive, mapped by company; Yahoo where it covers the name; the new source where it covers the name.
2. A session is a known zero when the new source tracks the name and lists nothing. Without that source, a zero is claimed only in a group (type, era, and "no event yet" or
   "after an event") that passes V1 and V2.
3. Unknown: dropped dates, late-declared events, days between spans, and the overdue window (1.25 to 2.25 past-only intervals after the last event).
4. Veto: a cash flow statement showing common dividends in a year with no listed event makes the name unknown from that statement's filing date on.

"No event yet" cannot be split into "never paid" and "not started". Names that never have a Massive dividend agree with Yahoo in 2,509 of 2,509 name-years, but nobody at date t knows
which names those are. Using that result would look ahead.

Development half, mapping repaired (1,375 events added, wrong owners removed), Yahoo as witness, groups with 200 or more name-years:

| Common stocks | Name-years | Agree, no veto | Agree, veto by filing date | Agree, veto with hindsight | Two or more missed (hindsight) | Pass |
|---|---|---|---|---|---|---|
| No event yet, 2003-2006 | 358 | 0.925 | 0.925 | 0.964 | 2.9% | no |
| No event yet, 2007-2012 | 736 | 0.936 | 0.936 | 0.981 | 1.6% | no |
| No event yet, 2013-2025 | 2,070 | 0.977 | 0.985 | 0.992 | 0.77% (bar 0.5%) | no |
| After an event, 2013-2025 | 318 | 0.906 | 0.930 | 0.992 | 0.0% | only with hindsight |

- ETFs have fewer than 200 name-years in every group, so none can pass. They agree in 0 of 77 name-years in 2003-2006 and in 57% after an event in 2013-2025.
- **The hindsight veto looks ahead.** It removes a name at t because of a statement filed later, and changes 376 of 3,868 name-years against the filing-date version. I first planned to exempt it from V3;
  that would have weakened V3 after a read, so it is withdrawn. Filing dates held are often those of a later restating filing, so the filing-date version is somewhat pessimistic.
- Even the hindsight result covers only names with statements. In this half, 42,496 unknown common-stock member-months in 2013-2025 have none, against 55,746 that do, and Yahoo can witness almost none of them.
- V2 is scored before the veto, since both use the same statements.

## Not checked

Alpaca corporate actions as a second source (no capture held; its history for dead names needs a probe). IBKR facts cover 930 names, 707 with events, and were not used as a witness. Price drops were not used per name: the
November note puts that test's power at 13% on a typical dividend. SEC data held is Massive's statement extract, usable from about fiscal 2010. The bootstrap bound was computed for V1 only. The odd half was not scored for V1 or V2, but the mapping, gap-cause and capture counts above cover all names.
Scripts are in session scratch and not kept; the plan's build must re-create them as tests.

## Validation, written before any query that tests the fix (text unchanged since 11:07 EST)

Written 2026-12-24 before the statement comparison, the truncation replay and any Yahoo comparison on names Massive
is silent about were run. What the author had already seen: the 2026-12-03 result (0.921, 460 recurring payers, 8
split-shaped, first 60 rows); 1,529 Yahoo-covered names of which 1,107 have a Yahoo event; 444 member names with Yahoo
but no Massive claim; the November rule note (0.099% silent misses inside claims). These numbers sit close to V1, so V1
is decided on names not seen.

Half split: the last hex digit of md5(symbol). Even is the development half (this review measures statements on it).
Odd is the held-out half and is read once, after the rule is frozen.

Rule under test, `massive-dividend-coverage-v2`, the same for live and dead names:
- Inside a name's Massive ticker spans, from 2003-09-10, a session with no event is a known zero. That includes names with no event
  at all, the time before the first dividend and the time after the last one.
- Unknown: a dropped ex-date; an event declared after its ex-date; days between ticker spans; and the overdue window, from 1.25 to 2.25
  payment intervals after the last event, with the interval taken from past events only (median of the last 8 gaps, at least 2).
- A stratum (type CS, ETF, ADRC by era 2003-2006, 2007-2012, 2013-2025) that fails V1 or V2 is not claimed as zero: it stays unknown.

| Test | Population | Pass |
|---|---|---|
| V1 live witness | Rule-zero name-years, one full calendar year; Yahoo as witness. Primary: a fresh Yahoo pull for 600 member names that Massive is silent on, inactive in our table but still trading (200 per type, or all if fewer, order md5(symbol + "v1")). Secondary: the odd half of Yahoo-covered names | Per stratum, at least 200 name-years: agreement at least 0.99, one-sided 95% lower bound (bootstrap by name) at least 0.98; name-years missing two or more payments at most 0.5%; missed yield at most 5 bp a name-year |
| V2 dead witness | Odd half, dead and live names, rule-zero fiscal years with a cash flow statement | Share with positive common dividends in the statement: dead minus live at most 1.0 point, 95% upper bound at most 2.0 points |
| V3 no lookahead | Rule rebuilt with records cut at 2008-12-31, 2012-12-31, 2016-12-30, 2020-12-31, 2024-12-31 | Zero sessions at or before the cut change state |
| V4 amounts | Odd half, ex-dates both vendors list within 5 days | Yields within 10% (or 0.02 / price) on at least 99.5%; zero cases at a split ratio left unexplained |
| V5 survivorship | All member cells 2004 to 2025 | At least 95% known; dead minus live within 2 points in every claimed stratum |
| V6 feature | `dividend_yield` after rebuild | No window holds an event the panel treats as suspect; every value equals an independent recompute to 1e-9 on 200 names |
| V7 blast radius | Rebuilt corpus | Every other stored column bit-identical to the current corpus |

Why these sizes, without reference to the seen 0.921: 0.99 is the bar already in force. The old zero-tolerance on recurring payers would fail
any large sample on one vendor slip, so it becomes a rate plus a yield bound. A missed 5 bp a year is under a thousandth of a typical
stock's yearly volatility (about 30% or more) and small beside the cost of trading; a missed name is a whole return stream.
On failure of a stratum: it stays unknown and is labelled survivor-conditioned. If failed strata hold more than 5% of member cells, V5 fails and no counted run uses the panel. No threshold moves after a read.

## Addendum, 2026-12-24: odd-half names seen before the held-out read

No threshold above changes. While the mapping was built and reviewed, these odd-half (md5) names were seen, before V1 to V5 were scored. No witness
(Yahoo or a statement comparison) was read for any of them.

- Reviewer, dividend dates and amounts printed from the Massive capture: CB~20171, GAS, AGL~1004155, AGL~6571, BGC, LLL~0G5FWY69, SVC, TCF, TAP.A. The
  reviewer's first print was filtered on the new owner's half only, so other odd-half refused holders may have been in it.
- Builder, Massive records filed under CB from 2012 to 2016 (the span of CB~20171), and the date and amount of the last mapped event of TPR and T.
- Builder, record or day counts only: JCI, LG, FNF, WTW, GEN~00Q4FY01, GEN~1126294, JEF~1084580, CAL~319687, TYC~833444, WSH, LUK, ABY~1601072, EURN,
  GRAM, RSF, TTO.

After the review the mapping was rebuilt from MRK~64978/SGP, CCU and GAP; CB is kept as a test case with made-up amounts because the review names it.
Whether V4 is affected is the lead's ruling.

Lead ruling, 2026-12-24 (review finding 2): a contested ex-date of an old holder stays unknown, although it is contested only because another
company took the ticker later. This is an accepted dependence on the future: the alternative keeps a value that may be another company's. It is
limited to the contested ex-dates; the holder's other days do not move with the reuse. On the 2026-11-10 capture it covers 9,028 ex-dates of 519
holders, 27 of them because the record is a copy of the later holder's dividend. The same undecided records, and those filed under a ticker
nobody held then, also leave 4,102 ex-dates unknown on 312 other symbols they might belong to. V3 cuts records, not ticker history, so it does not
measure this. No threshold changes.
- Senior developer, hand check for the signal coverage counts (no thresholds scored): Massive ex-dividend months for 2014 and
  2015 printed for DIS (2014-12, 2015-07, 2015-12), dates only, no amounts, no witness. TPR was in the same check and
  nothing was printed for it.

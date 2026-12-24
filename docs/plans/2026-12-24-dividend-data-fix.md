# Dividend data review, 2026-12-24

Status: the validation thresholds below were written 2026-12-24 before any query that tests the fix, and are fixed. Owner, typed in the lead window the same day: "We also need to fix/correct our dividend data if you are planning to use it as a feature". Todo 442 is held until this is done. Full copy of the Opus review.

## Recommendation

Do not run the 442 book on the current dividend data, and do not expect data we hold to repair it. Get a dividend source that keeps delisted names,
correct the ticker mapping, replace the coverage rule with one that does not look ahead, rebuild the 1d features, and re-run the dry S0.

**The one decision needed: approve finding, and if necessary buying, that source.** Alpaca's corporate actions should be probed first because we already
have access. Cost and other vendors were not researched. Without a source that passes, 442 stays held.

Removing `dividend_yield` from the 199 features does not solve it. Targets and prices also go through `panel.total_return`, which drops
every name-day where dividends are unknown.

The main defect is who is missing. Today dividends are known for 100% of member-months of live names and 47% of names marked inactive. Yahoo was only
asked about names that are active now, so a live non-payer reads as a true zero while a dead non-payer disappears. That is survivorship built into the panel.

Scored on half the names, treating silence as "no dividend" passes the pre-written bar in no group of names and years unless later-filed statements are
used, and then in one group only (common stocks 2013-2025, after a first dividend). A later start date does not rescue the book. Do not loosen the bar.

## What is wrong, measured

Universe: 12,857 names; 976,346 member-months from 2004 to 2025-12-23. "Development half" is the even md5 half defined below.

### Missing dividends

| Why the cell is unknown | Member-months | Share of all |
|---|---|---|
| Name has no listed dividend at all | 253,269 | 25.9% |
| Before the first listed dividend | 53,806 | 5.5% |
| Gap in the payment rhythm, or between ticker spans | 42,916 | 4.4% |
| After the last dividend's short tail | 25,577 | 2.6% |
| Yahoo covers the name, but not that date | 47 | 0.0% |
| Total unknown | 375,615 | 38.5% |

The 5,682 names with no coverage row are confirmed, and all are inactive in our table. All have a ticker span. "Inactive" does not mean dead: 1,596 were
members in September or October 2026 (97,183 of the group's 269,947 member-months), and 99.5% of those have a ticker Massive lists as active. One Yahoo pull could settle most of them.

What the 5,682 are:

| Class | Count | Evidence |
|---|---|---|
| Mapping failure, proven | 109 names, 8,501 member-months | Same company (CIK), dividend filed under its later ticker |
| Statements show no dividends paid | 637 of 2,877 in the development half (about 1,260 in all, estimate) | Cash flow statement zero in every full year held; 17 more show preferred dividends only |
| Statements show common dividends | 65 of 2,877 (about 130 in all, estimate) | Vendor or mapping loss; overlaps the 109 |
| Unsettled | 2,158 of 2,877 (about 4,260 in all, estimate) | No full-year statement: ETFs, many ADRs, names that ended early. Not called non-payers |

Statement zeros are good evidence: where Massive lists three or more dividends in a year, the statement also shows a payment 98.9% (inactive) and 99.6% (live) of the time for common stocks.

### Wrong mapping

- **Lost on rename.** Massive files a renamed company's old dividends under its current ticker. We look the ticker up as of the ex-date, find no
  owner, and drop the record. Coach (COH, now TPR), ACE (now CB), McGraw Hill Financial (MHFI, now SPGI) and Silver Wheaton (SLW, now WPM) all read as having no dividends. The CIK
  link recovers 2,484 records on up to 190 names. Yahoo confirms the date on 466 of the 469 it can check.
- **Given to the wrong company.** When the later ticker belonged to someone else at the time, that company gets the dividend. Old Chubb (`CB~20171`)
  holds ACE's 2015 payments (0.65 and 0.67). Standard Register (`SR~93456`) holds 0.425 on a 0.55 share price. Genesis Healthcare (`GEN~00Q4FY01`) holds a 4.00
  payment on a 2.02 share. Ten names and 197 events are supported by Yahoo prices or amounts: those three plus SAFE, FNF, CAL, WW (WTW), JCI, T and old Jefferies (JEF, holding Leucadia's 0.25). A CIK check flags up to
  1,633 events on 121 names, but includes false alarms (fund families share a CIK).
- **Yahoo has this fault too.** RBC Bearings (RBC) carries what look like Regal Rexnord's dividends, including 6.99 on 2021-10-05. Other live names were not swept.
- The 243,771 unmapped records are mostly not ours: 222,977 have a ticker we never map, mainly foreign and over-the-counter. 20,794 have a ticker we know.

### Amounts and dates

- Yahoo and Massive agree well on shared dates: 80 of 30,478 differ by more than 10% and 2 cents (0.26%, development half).
  Of the 80, 25 are same-size payments stored once, 13 fall within 60 days of a split (one side is on the wrong split basis), 21 sit at a split-like ratio with no
  explanation and 21 are other. Yahoo is sometimes the wrong one: AVGO 2018 is 0.35 where 0.175 fits the split. V4 allows no unexplained split-ratio case, so it fails today.
- A regular and a special payment of the same size on one day are stored once, so the amount is halved: 84 dates, 51 names (Ford 2025-02-18, several FCX dates).
- The feature adds up events the panel refuses. `total_return` splits a name at an unconfirmed yield above 10%; the `dividend_yield` kernel has no such rule.
  Up to 611 events on 441 names (some may be confirmed by IBKR, which the panel accepts), in the trailing year of 3,898 member-months (0.6% of known).
- Massive carries cash only, so spin-offs stay in prices as losses (known, todo 516). Non-USD dates are dropped and marked unknown.
- 185 events before 2025-12-24 were declared after their ex-date and are correctly unknown. Declaration dates are almost absent before 2012, so earlier cases cannot be seen.
- Split basis: our factor differs from Massive's on 10,677 records. Unresolved. Reverse splits start a new symbol in our tables, spin-off adjustments explain others, and
  SPTI looks like a missing vendor factor. The 13 cases above show some errors near split dates are real.
- The 12-24 capture will not fill holes: before 2025-12-24 it adds 10 records, removes 1 and changes 5 amounts.

### Looking ahead

Yes, coverage at date t depends on later data:
- A gap is marked unknown from the day after the last dividend, but only because the next one came late or never.
- A name whose dividends stop leaves the panel three quarters of an interval after its last payment, before anyone could know the next was missed.
- The payment interval is the median over the whole history.

Rebuilding the claims with records cut at five dates changes the state of 0.4% to 2.3% of earlier member-months (non-Yahoo names); 4.5% in the final year before the 2008 cut. Most flips are known to unknown.
In addition, whether a name was asked of Yahoo depends on it being active in 2026.

Most gaps are real pauses: only 56 of 529 on Yahoo-covered names (development half) have a Yahoo dividend inside. So today's rule mostly removes suspended payers, not vendor errors.

### Effect on 442

- The panel keeps 6,594 of 11,327 names with feature rows. The kept set leans to names alive in 2026 and to steady payers. I read no return, IC or selection result, so the size of the bias on results is unknown.
- `dividend_yield` is missing, not wrong, on most affected cells. It is wrong on the ten names, the halved dates and the suspect events.

## Fix plan

| Step | What | Rebuild | Pins | Time |
|---|---|---|---|---|
| 1 | New module used only by the writer: map by company (CIK, then ticker history), refuse a wrong owner, keep same-size payments of different types | none | none move | build and review not estimated |
| 2 | In the same module, rule v2 as amended below. Migration for new gap reasons and new rule id; keep `source = 'massive'` | none | none move | with step 1 |
| 3 | Probe Alpaca, then other sources, for delisted names, 2003 on, with ETFs. Yahoo pull for silent names still trading. Files only | none | none | Yahoo pull: minutes (estimate; the nightly 1,529 take about 2). Source: unknown |
| 4 | Score V1 to V5 from files on the odd half and the fresh sample, once. Stop here if they fail | none | none; storing a new source label moves StepM | under an hour (estimate) |
| 5 | Save the old rows, delete the wrong-owner and halved ones, load events, coverage and gaps. **Owner yes required for the delete** | none | none | minutes (last load took 3) |
| 6 | Feature factory: add dividend facts to the unit digest; give the kernel the panel's 10% rule | full 1d features | rebuild key moves; StepM and E17 do not | 1d stage 3.0 h, checks and pilot about 2 h (last run's times) |
| 7 | V6, V7, dry S0, book smoke, memory check | S0 snapshot | none | not measured |

- **Step 5 must delete.** The writer keeps the first value stored for a name, date and source, so a plain reload leaves wrong rows in place.
- **Step 6 cannot be skipped.** The rebuild's input digest covers bars but not dividends. Reloading dividends alone would make the rebuild treat every unit as done and keep the old feature, with no error.
- Do not let the rebuild run `ic_measure`: that is a counted read, and the hold stands.
- **Pins, tested on a scratch copy at d748d7092.** Both reproduce there (StepM 65e35ba3, E17 fc1ee3dd). An edit to `bars/massive_dividends.py`,
  `bars/massive_symbol_map.py`, `research/dividends.py`, `research/snapshot.py` or `research/runner.py` moves StepM. None of those moves E17. The writer, the kernel and the feature
  factory move neither, which is why the rule goes in a new module. Leave the old constants in `massive_dividends.py` until after the read.
- **Fix d748d7092 may become unnecessary.** It counts only names the panel keeps, and more names will be kept. Hold Part C (about 35 h) until step 7 shows whether that
  fix stays, because dropping it changes the StepM pin.
- The Arm 1 replay recomputes recorded sweep cells from stored features. After step 6 it should no longer match for `dividend_yield`, so any proof that needs Arm 1 at the old corpus runs before the rebuild.
- More names means a larger panel, so memory and the ridge floor must be measured again even though no pin moves.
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

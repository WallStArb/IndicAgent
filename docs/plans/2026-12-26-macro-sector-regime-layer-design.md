# Regime layer: a regime for any group

**Status:** proposed, revised 2026-12-26 (second version, replaces the first in place; the first is `fe21316e0:docs/plans/2026-12-26-macro-sector-regime-layer-design.md`). Nothing built. Owning todo: [858](../../.planning/todos/pending/858-macro-and-sector-regime-layer.md).
No look taken; no return, IC, feature or regime label was read. This revision read registry rows, fund bar dates and counts before `oos_start` (2025-12-24), and counts of classified filings to 2025-11.

Owner 2026-12-26, relayed: "opus should devide if what we have is worth keeping/refactoring or take the ideas and build on nee quant strategies"; "the concept is having regimes that can answer what is semi conductor volatlity what is the rate rate regime we arevin what is developed europe market regime etc [...] some on macro level some based on our industry or other groupings like we have in itr"; and "do we want it? [...] do some strategies work better in bullish rate environment or maybe cetain macro regimes favor industrials or consumer cyclicals or dursbals"; and "some signals might not work in all regimes but might work well in specific regimes or when regimes are transitioning".

## Verdict

**Yes, we want it, small.** Rebuild it as one set of functions that answers the same questions for any group: how volatile, which way is it trending, is that rising or falling, and did it change recently. Keep the per-name volatility HMM. Delete the stored market labels and the code behind them.

- **Does a strategy work better in some regimes?** Worth having. Every book reports it at no look cost, and it warns us when a book is one macro bet in disguise. It will rarely prove anything on its own.
- **Can a signal work only in one regime, or only at a change?** Yes, and we can test it honestly, but the effect must be strong. The version with enough cases uses each stock's own regime, not the market's.
- **Do macro regimes favor certain sectors?** Worth one or two cheap, declared tests, not a reason to build the layer. Twenty years holds too few rate cycles to settle it.

## Three questions, answered

| Question | Data | Membership | Can we compute it |
|---|---|---|---|
| How volatile are semiconductors? | SMH daily closes; the instrument tag registry (ITR) already names it as the reference for `semi_cycle` | The fund's own holdings at the time, so nothing is applied backwards | Yes, bars from 2011-12-20, first ranked value about 2013-01. SOXX starts 2003-09 but lacks about 157 sessions in 2008 to 2010, so it is not used or spliced |
| What rate regime are we in? | 10-year and 2-year yields (`DGS10`, `DGS2`) | None needed | Yes, usable from 2005-06-29 by release date. Today's answer needs the economic series timer switched on |
| What regime is developed Europe in? | VGK, which includes the UK and Switzerland; EZU is the euro area only | The fund's own holdings | Yes, bars from 2005-03-10, ranked from about 2006-04. Priced in dollars, so it mixes shares and currency; FXE is shown beside it |

The rate answer has four parts: 10-year change, 2-year change (the policy direction), curve slope, and rate volatility. The first two give the usual names, bull or bear and steepener or flattener, for display only. That is todo 481's fix.

## Groups

A group is an ITR tag that names one **reference series**: a fund, or one fund less another. The map lives in ITR's `factor_series`, not in code, so adding a group is one registry row. Macro states that are not instrument groups (yields, sector correlation) are named formulas. Every answer carries the map version and the windows used. The windows below are parameters in the Adaptive Parameter Registry (APR), set once before any result.

- **Coverage today:** 46 of the 47 ITR exposure tags have a fund with bars, and in 33 the oldest starts by 2008. 18 tags already name a series. The rest are chosen by hand: the oldest fund under `commodity_broad` is EWZ, which is Brazil.
- **First list:** US market, rates, credit, dollar, commodities; the 11 sectors; semiconductors, biotech, software, homebuilders, transports; developed Europe, Japan, emerging markets.
- **Gaps:** the security classification has no region, and ITR's `intl_developed` mixes Europe with Japan, Canada and Korea, so Europe needs its own entry. No tagged fund covers consumer durables; homebuilders (ITB) is the nearest. XLI is industrials, XLY consumer cyclicals.
- **Themes:** AI or quantum funds are recent and chosen with hindsight, and the pre-2017 `AIQ` bars belong to another fund. Description from the fund's start only, no test.

**Membership has three routes; only the first gives history for a group.**

1. **Fund price.** Dead companies are inside it. The fund's index can change, and we chose the fund today; both are disclosed.
2. **Members we list ourselves.** Industry classification starts 2026-09-25. ITR's `valid_from` is not proof of dating: six human tags say 2000-01-01 and were assigned in December 2026. Use `assigned_at` as the earliest date, so this route runs forward only.
3. **Measured exposure of a name to a group.** The name's trailing 252-session loading on the group funds, fitted jointly after SPY. It works at any past date, dead names included. The stored ITR loadings do not: each run overwrites the last.

## Methods

**Everything uses a fixed, finite window.** A fitted book must declare its memory (E17, design 4.5). HMMs, recursive change detectors and all-history ranks have no finite memory, so they cannot be a book input under that rule.

| | State | Trend | Change |
|---|---|---|---|
| Macro | US market volatility over 20 sessions; 10-year and 2-year change over 60; curve slope; 20-session volatility of daily 10-year changes; credit, the 60-session return of HYG less IEF (bars from 2007-04); average correlation of the nine original sector funds over 63 | 126-session total return over its volatility; and each state's rank now less 21 sessions ago | Variance scan on SPY returns and on daily yield changes |
| Industry, region | Volatility of the group fund | Own trend, and trend less SPY's | Variance scan on returns less SPY's |
| Events | Filings of a class per filer, against the same weeks a year earlier | Change in that rate | The same scan on counts |

Each state is reported raw and as its rank in the trailing 252 sessions. A rank says "high for the past year", so after a year of crisis it reads normal; the raw value is shown beside it.

**When a value is known.** At the later of the session close and the input's own release time. An intraday reader sees only values already known at its decision time. A yield more than five business days old counts as missing. Nothing is filled. The longest reach is about 400 sessions (trend, its rank and that rank's direction).

**Variance scan.** Take every split 10 to 63 sessions back. Compare variance after the split with variance over the 252 sessions before it, and keep the split with the largest likelihood ratio. It returns a score, a date and a direction, with a reach of 315 sessions. The cut for display is set on simulated data with clustered volatility and no shift, at one false alarm per 504 sessions, never on returns that follow. Listing which groups changed, and in what order, is the answer to "where is the regime changing".

**What can be dated, and what cannot.** These are floors: the delay of an ideal detector told the size of the shift, on independent normal days, at one false alarm per 504 sessions. Our scan will be slower, and check 7 measures by how much. A rise of a quarter is beyond its 63-session window, so it will mostly miss those.

| Shift | Sessions to detect, at least |
|---|---|
| Volatility doubles | 8 |
| Volatility up half | 28 |
| Volatility up a quarter | 107 |
| Drift changes by a Sharpe of 2 | 784, about 3 years |
| Drift changes by a Sharpe of 1 | about 12 years |

So we date changes in volatility and event rates. Correlation gets a level and a direction, no date. We describe direction as a trailing trend and never claim to date its turn. The trend HMM illustrates this: its states split on volatility, and its up and down labels match the day's direction 51% of the time.

**How each method fails**

| Failure | Where it bites | Guard |
|---|---|---|
| Full-sample fitting | Any HMM, clustering or cut chosen on the whole history | Nothing is fitted; windows fixed before a result |
| Smoothed states read as live | HMM smoothing, offline break dating | Forward-only; a scan date is known only on the day it was computed |
| Label switching | HMM states and clusters at each refit | No fitted states here; the kept HMM orders states by volatility, but its cut still moves at a refit |
| Detection lag | All change methods | Delay reported with every change date |
| Fake regimes | A two-state model finds stable states in pure noise (phase 171: 34 of 34) | Any fitted challenger must beat scrambled data and these measures |

**Events.** 119 classified 8-K event types are on disk for 2020 on, about 45,000 filings a year. They are dated by filing date, and the vendor tagged them in one later pass, so hindsight in the tags cannot be excluded. Joining them to industries at past dates has no source yet. Events are a queue row, not part of the gate.

## How many regimes?

**This design has no number to choose.** Each state is a continuous value. The thirds in the disclosure table are a reporting convention, the same for every state, and not a claim that three regimes exist.

**How it was chosen before**

| Labels | Count | How |
|---|---|---|
| Trend HMM | 3, then 5, now 3 | 5 came from a BIC study on four ETFs at 5 minutes (2026-06-26), then applied to every timeframe. Todo 583 replaced it: the lowest share of refused fits among 3, 4 and 5, ties within two points to the smaller, no returns used |
| Volatility HMM | 3, now 2 | A separate study (todo 478): the first setup in a fixed order to label at least half the daily rows. Three states left one empty |
| Macro labels | 9, 6, 4 and 12 | Fixed cut-offs, chosen after seeing the history. The count was never tested (todo 135) |

Two cautions on the trend HMM's 3. It is the smallest count that study's rule allowed. Two states, added afterwards on daily bars, had fewer refusals still (4.8% against 21.5%) and were set aside because they leave no middle state. And in the second study BIC chose the largest count offered, 6, on every timeframe, so it set no limit. More states were fitting fat tails. Fewest refusals shows that a model fits cleanly, not that the regimes are real.

**Rule for any discrete method from now on,** written before a run and using no returns:

1. Declare the candidate counts, always including one, meaning no regimes.
2. A count passes if every state holds at least 20% of days in each series, the median stay is at least twice the longest forward horizon, states keep their meaning across refits, and it beats the same model on scrambled data. These are todo 583's existing criteria.
3. Take the smallest count above one that passes. If none does, the answer is one and the continuous measure is used.
4. Choosing a count by returns makes every count tried a look.

## What we have: one verdict each

| Item | Verdict | Why |
|---|---|---|
| `cross_sectional_regime_model.py`, the label grid, `alpha.regime.groups` | Delete | Weekend rows no current bar supports, wrong intraday windows, no research reader; grid shape never tested (todo 135) |
| `breadth_vol` | Carry the idea | Volatility returns now. Breadth waits: it used today's tag list, and it is the one heavy input |
| `curve_credit` | Rebuild | "Steep" is mostly the 10-year yield falling. Yields replace it |
| `fx_dollar_carry`, `commodity_momentum_ts` | Delete | One-bar shocks; "contango" reads no futures curve |
| `causal_rank`, `tf_window` | Delete with their callers | Unlimited memory; intraday copies nobody reads |
| Volatility HMM, `regime_volatility`, its disclosure and coverage auditor | Keep | The one fitted state that beat scrambled data; causal since 186-13. Per name, disclosure only |
| Trend HMM: seven `hmm_*` columns and the `regime` label | Replace, owner decides | It measures volatility. The trend measures above are the refinement the owner asked for on 12-24 |
| Nine market-wide columns in `feature_vectors` (`vix_z`, `flight_quality`, `flight_quality_trailing`, `yield_slope_z`, `tip_tlt_ret_z`, `hyg_lqd_ret_z`, three `sb_corr` columns) | Leave storage | The same for every name, so they cannot rank names. None is in the daily blend |
| `equity_beta_z`, `rate_beta_z` | Keep | Differ by name; the blend uses them |
| Economic series store | Keep, turn on | Release dates are measured for the yields (todo 482) |
| `tag_calibrator` loadings | Not for research | Overwritten in place; route 3 replaces them |
| ITR and industry classification | Keep as the source of group names | Not a source of past membership |
| `macro_features` | Delete after export, owner decides | Nine days of June 2026, no reader |

## What the old ideas are worth

| Idea | Verdict |
|---|---|
| Average correlation and dispersion (2026-09-23 breadth design, never run) | The best of them. It says how many separate bets a book really has. In as a state, and the first conditioning test |
| Rate quadrants, participation (RSP less SPY), 52-week extremes | Quadrants in. The other two wait; each is a further look on much the same thing as breadth |
| Early transition detection by HMM entropy (2026-03) | Right question; the variance scan replaces it |
| Several HMMs per name; Hurst and percentile regimes | Closed for this layer. Several failed the scrambled-data control; some of those benchmarks had a lookahead, so the queue keeps the retests |
| Persistence inside regime buckets, "0 of 270" | Weak prior, not a finding: 108 cells were testable, the labels cannot be reproduced and the looks are void. Do not repeat it with buckets |
| Group-to-group lead-lag | Stays in the queue as F3, one look per declared pair and lag |
| Regime-specialist models, regime-split tag loadings | Drop. They split an already small sample |

## Use 1: does a strategy work better in a regime?

**Disclosure, no look.** Each book reports its tested daily series by the bottom, middle and top third of each state's 252-session rank: US volatility, US trend, sector correlation, 10-year change, 2-year change, slope and credit. That is 21 cells in place of design 5.2's 31, plus the share of return those states explain. It never gates or picks a book. A pattern seen there and then used is a new look that names the table.

**A test, one look per state.** The book's weights may lean on one declared state through the S7 slot (todo 548), after a base book exists. First: sector correlation. Second, if wanted: the 10-year change, the owner's bullish-rates question.

**Power.** Take 20 years and a book whose Sharpe is 1 in the best third and 0 in the worst, a very large difference. The expected t is 1.8. A single declared 5% test finds it 57% of the time; at the counted bar (about 4.04) it is 1%. If known perfectly, a dependence that size lifts a Sharpe of 0.50 to about 0.66. So conditioning is an improvement to a book that already works, not a way to find one.

## Signals that work only in one regime, or only at a change

**Rule for both.** Declare the signal, the state and the active window first. The book holds nothing outside the window, and its idle days stay in the test. Never test the active days alone, and never pick the regime from a results table without counting every cell looked at. Report the always-on signal beside it, and the same book with the state series shifted in time: if the shifted one does as well, the regime added nothing.

**A transition without hindsight** is the variance scan's score as known at the close, traded at the next open. The position follows the score, so no cut is needed. Never use dates marked afterwards: the scan's own split date, or official recession dates, which come out months to over a year late.

**The delay eats the signal.** After a volatility doubling the scan is at least 8 sessions late, so an effect lasting 21 sessions keeps at most about 60% of its life. After a rise of a half it is at least 28 late, and nothing is left. Turns in direction cannot be caught at all. Only effects that build slowly or last months after the change are candidates.

| 20 years, market-level state | Share of days active | Sharpe while active needed for 80% power, one declared 5% test | At the counted bar |
|---|---|---|---|
| On in one third of days | 33% | 0.96 | 1.9 |
| On for 21 sessions after a change | 12.5% | 1.6 | 3.1 |

The second row stands in for a score-weighted position. It assumes 20 real changes and 10 false alarms, which is what one false alarm per 504 sessions gives over 20 years. A third of its active time is therefore noise, and the true effect must be larger still.

**Where the power is.** The market changes regime perhaps 20 times in 20 years; thousands of stocks each change many times. So run the scan on each name's own return after the market, and let the signal's weight depend on that score. It varies across names, so S1 does not remove it by construction, and it has far more cases. They cluster in crises, so the gain must be measured in simulation. The same holds for "only in one regime", using the name's own volatility state; the drafted rolling beta test (todo 800) is already that form.

**Looks.** One per signal, state and window declared. Trying the blend's 199 members in 7 states over 3 windows would be 4,179 looks and would lift the bar from 4.04 to 4.31. Instead, give one book every signal and its product with one state, and let the ridge combiner weigh them: one look, answering "does this state matter to any of these signals".

**First two, after a base book:** sector correlation (use 1), then the per-name change score. Each needs a simulated power figure of at least 0.5 before it gets a test card.

## Use 2: do macro regimes favor sectors?

**The runner cannot test this today.** S1 subtracts the market, each name's group and five common factors, which removes most of the sector move. It would take:

- a panel of the sector funds only, 9 with full history, each return measured against their average and not through S1;
- a certified test shape for so small a panel (todo 859; a battery has taken about 35 hours);
- a ledger entry for the new target.

**Rate history is short.** From general market history, not our data: since mid-2005 there are about three Fed tightening cycles, three easing cycles, two recessions, one inflation surge, and roughly a dozen swings in the 10-year yield. With six rising and six falling swings of about 20 months, a sector must beat the others by about 7% a year more in one kind than the other to be found 80% of the time at 5% (assuming 6% a year of sector-relative volatility).

**Published evidence is mixed** (secondary summaries, not the papers). Rotating on Fed policy beat the market by [3.8% a year before costs, 1973 to 2005, on 14 policy shifts](https://www.cxoadvisory.com/economic-indicators/sector-rotation-based-on-monetary-policy/). With perfect knowledge of the business cycle, the usual rotation earned [2.3% a year, 1948 to 2007, not significant after timing errors and costs](https://www.cxoadvisory.com/economic-indicators/perfect-sector-rotation). At 8% tracking volatility, 2.3% is a Sharpe near 0.3: 36% power at a single 5% test over 20 years, under 1% at the counted bar.

**Order.** First a long-history check outside our tradeable data: public industry portfolios, which include durables, against the 10-year yield from 1962 to the end of 2003. It stops there so our fund years stay a separate second sample. It is one declared look, recorded like the midterm one. Forty years at a Sharpe of 0.3 gives about 57% power at a single 5% test, and the published 1973 to 2005 result covers much of the same span, so it is a check and not a discovery. Only if it holds, build the test shape and spend one look on our funds from 2005: cyclicals over defensives when the 10-year yield is falling, the reverse when rising, signs fixed beforehand. Scanning 11 sectors against 7 states instead would be 154 looks counting both signs.

## The owner's sector-exposure idea

"Names exposed to a rising sector rise" is one member: the sum over sectors of a name's loading times the sector's trend, one look. S1 removes most of what it claims. Before it gets a test card, plant an effect of half the published industry-momentum size in simulated data and run it through the real S1 code. Power below 0.5 means no card. The check costs no looks.

**Looks in general.** A hundred more looks move the bar only from about 4.04 to 4.06. The scarce things are independent episodes, battery hours and the one unsearched forward span.

## Smallest version for the next feature rebuild

These measures are not stored in `feature_vectors`, so the rebuild needs only two things:

1. **The functions,** for US market, rates, credit, sector correlation, 11 sectors, semiconductors and developed Europe, passing the checks below.
2. **The column list:** the nine market-wide columns leave; the trend HMM columns follow the owner's answer. `hmm_vol_prob_calm` stays while `segments.py` reads it.

| # | Check, before `oos_start` | Pass |
|---|---|---|
| 1 | 200 random sessions per state, inputs cut at what was available | 0 differences |
| 2 | Two full runs | Identical |
| 3 | Sessions with a value, from each state's first | 98%; gaps listed, never filled |
| 4 | Slope against `T10Y2Y`, from 2014 | Within 0.02 on 99% of days |
| 5 | US volatility against the same on the Yahoo S&P 500 close | Rank correlation 0.99 |
| 6 | One-day total returns above 12% in the funds used | Each matches a second source within 0.5% |
| 7 | The scan on simulated data | False alarms near one per 504 sessions; measured delay reported |
| 8 | Pairs of macro states | Rank correlation above 0.80 is recorded, and a counted test may use only one of the pair |

A failed check blocks that group, and the gate if the group is on the list. The checks show the measures are right and causal, not that they are useful.

**The XLF trap.** On 2016-09-19 XLF handed out its real estate holdings, $4.44 a share. The preferred dividend records lack it, so the close shows a false 18% fall. The layer reads that one event from the Massive record as a declared override. Five sector funds split on 2025-12-05 and are already handled.

**Computed on read, no table.** The inputs are a few dozen daily series. A dashboard route can call the same functions and must return the as-of date, or refuse when a series is stale. This drops the first version's migration, writer and nightly timer.

**What waits:** the other groups (one registry row and checks 1 to 3 and 6 each), breadth (todo 650 must give every member bars), loadings, the S7 slot, the sector member, the per-name scan, every test, events and themes.

## Order

1. Independent review. Then the ledger entry adopting the checks and amending design 5.2, before the daily blend (442) registers. The blend's table is made after its read from the daily series its run record stores (`research_run_series.d_s`, the tested timing series, not gross return), with the states and thirds fixed here. The split by member and family waits.
2. Turn on the economic series timer.
3. Build the functions outside the 442 closure (`code_identity.import_closure` first), and run the checks.
4. After the 442 read: delete the old code and its readers (`vocabulary_drift.py`, the freshness route, the APR keys), move `_compute_vix_pct_rank` beside `tag_calibrator`, update the glossary's `regime` and `regime_group`, and hand the column list to todo 844.

This gate holds the intraday rebuild (todo 584) only through the column list. It does not hold 650 or 442.

## Other plans this changes

The dependent todos, idea notes, research notes, unified design 5.2 and owner action sheet item 19 were updated in the same commit.

**Changed when the old code is deleted,** because they describe what still runs: `CLAUDE.md`'s pipeline line, the glossary, the ITR, layer map, system overview and canonical truth registry pages.

## Superseded from the first version

The restructured table with its writer and timer; breadth as a required state; the 12-check gate; and the first two owner decisions, now ruled by the head quant: themes wait, and the gate holds the intraday rebuild as above.

## Owner decisions

1. **May the old regime rows (5.2 million) and `macro_features` (5,977) be deleted,** after export to a file, a count and hash check, and a copy on the standby host? They cannot be rebuilt. Recommended: yes. Until then they stay, unread.
2. **May the seven trend HMM columns and the `regime` label go in the next rebuild,** replaced by the trend measures here? Recommended: yes.

# Regime layer: a trend regime for every sector, industry and group

**Status:** proposed, third revision 2026-12-28, in place, after the lead's engineering read and the quant seat's checks on inputs and simulated data. The second revision (2026-12-26) followed an independent review and the owner's scope notes; the first was `fe21316e0`, same path. Nothing built. Owning todo: [858](../../.planning/todos/pending/858-macro-and-sector-regime-layer.md).

**What was read.** No return, IC, feature value or book result, and no look taken. The agent that wrote the first version did count `market_regimes` labels and rows past `oos_start` (2025-12-24), against its brief (ledger 2026-12-26d); a forward test using those states lists that entry. The second revision read registry rows, universe rows to 2025-11-28, vendor industry codes, whether daily bars exist before `oos_start`, and yearly filing counts to the end of 2025, a week past it. Its simulations use made-up data only. The third revision (2026-12-28) added counts on inputs only: which month-end members have a dividend on record, by vendor industry division, and how many members have no industry code. No return was read in any revision.

Owner 2026-12-26, relayed: "a trend regime for major sectors and major cross sectikns like industry etc" (first word read from a typo); "semis etc were just an example of the conceptusl grouping that we track its regime as a who (cross sectionsl)"; "do we want it? [...] do some strategies work better in bullish rate environment or maybe cetain macro regimes favor industrials or consumer cyclicals"; "some signals might not work in all regimes but might work well in specific regimes or when regimes are transitioning"; and rebuilding is as open as refactoring.

## Verdict

**Yes. Build the group trend reading first, from the members of each group, one member one vote.** Stage one is three numbers per group and day, computed on read. Volatility, correlation, dispersion and macro states come second. Keep the per-name volatility HMM. Delete the stored market labels and the code behind them.

## The trend regime

**The reading.** For each group and day: the share of its members whose own return over the last 126 sessions is above zero (the return is defined once, under "Members"). It runs from 0 to 1, and every member has one vote, so a few giant companies cannot speak for an industry the way they do in a fund.

**Stage one is three numbers per group and day.**

| Number | Definition |
|---|---|
| The share | The weighted share of coded members whose 126-session return is above zero, one member one vote (the weights are under "Members") |
| The member count | The coded members that voted |
| The change | The share less its value 21 sessions ago |

Two shares are reported beside them and measure nothing: the raw share, one vote per coded member, and the share of the group's members with a dividend on record. The display words, the margin that depends on the member count and the list-wide turning cut wait for a consumer; their rule is kept under "What waits: the display rules", and the three numbers are what a consumer reads.

**Not in stage one, kept for a consumer:** the share of members beating the median stock over the same window. In a strong market nearly every group reads up; this second number says which groups lead. Also the group's equal-weighted 126-session return and the share of members left out.

**What it tells us:** which groups are rising or falling, on how many members, and whether that is spreading or fading.

**What it does not:**

- **It is late.** A steady rise that becomes an equally steady fall crosses the line about three months later. "Turning" says a turn is under way, not that one is coming.
- **It is not a forecast.** That rising groups keep rising is a published idea we have not tested, and our runner removes sector moves (below).
- **Small groups are noisy.** With 20 independent members the reading swings by about 11 points by chance, with 60 by about 6, and more when members move together.

**When.** History from mid-2004 can be computed now: every common stock in four sampled year-end universes (2005, 2012, 2020, 2025) has a daily bar, dead names included. A live daily reading waits for todo 650, because bars for names outside the active list stop at 2026-11-13.

## Members, and when a fund stands in

`universe_membership` already says, month by month since 2003-12, which stocks were tradeable, dead ones included. What is missing is which group each belonged to.

| Source of group | Covers | Use |
|---|---|---|
| Our industry classification | 1,551 names, from 2026-09-25 | Members from that date on. Used backwards it misses 70% to 75% of each past universe |
| Vendor industry code (SIC), one record per ticker, as of its last listed day | 67% of common stocks in 2003, 71% in 2012, 78% in 2020 and 2025 | **Members for history** |
| ITR tags | A few single names per theme; `assigned_at` is the earliest honest date | Themes, forward only |

**Join by ticker and date, never by ticker alone.** Tickers are reused and only the last holder has a record. It counts for a past universe only if the listing ended on or after that date and began on or before it. Many old records carry no start date (546 of about 1,350 coded names in 2003), so an earlier company could be given the last holder's code. Such a name is coded only if its daily bars run unbroken (no gap over 14 days), or one identity record spans, from the universe date to the end of the listing. Otherwise it is uncoded. Of those 546, 468 pass on bars.

**The code has two more flaws, both reported with every reading.**

- **Unequal coverage.** It covers 97% to 99% of the names we still track and at most 62% to 69% of the rest, which include the dead. A group where down voters die more often than up voters would read too high. A coverage floor cannot mend that. In simulation the tilt is +1.4 points of the up share when 20% of a group is dead and down voters die 1.5 times as often as up voters, and +3.9 at 50% dead: the same at every group size, and the same before and after any floor. So every coded member's vote is weighted back to one member. A coded name we still track weighs 1 / 0.97 and a coded dead name 1 / 0.65, two declared constants taken from the measured coverage. In the same simulation the tilt falls to +0.0 to +0.1 points and the noise does not rise (the error at the 95th percentile goes from 13.5 to 11.0 points at 80 members). A dead-name coverage of 0.69 instead of 0.65 would leave about 0.7 points. The weights use today's tracked status, which is a property of the record and not of the past date. No vote uses anything after its own date: the two weights are a sampling correction computed from today's record, so a historical reading is weighted and a live one is not, for the same quantity. A registration will be asked about lookahead, and this is the answer. The raw share is reported beside the weighted one.
- **No code at all.** 374 to 480 members a year (18% to 24% of those with a vendor record) carry no industry code, and 91% to 99% of those are dead today. They sit in no group. So the market-wide reading comes from all names, coded or not, and only group readings from coded names.
- **Hindsight.** The code is the one a company ended with, not the one it had at the time. A test that uses it says so. Filing headers may carry the code as filed (todo 810, unverified).

SIC codes are mapped to our sectors and industries by one declared table, checked against our own classification on live names.

**Size floor: 40 names, and at least 20 coded members on a group-day.** Below either a group reports its parent. In simulation a 20-name group has only 16 to 18 coded members, and the reading's error at the 95th percentile is about 20 points there, 15 at 40 coded members and 10 at 80. 24 of 86 classification nodes reached 20 names on 2026-12-26; how many reach 40 is counted when the reading is built. By SIC, 17 to 27 broad industries do, and semiconductors have 48 to 64 members in every year sampled (counted before the unbroken-bars rule, so slightly high).

**A usable return** is the member's own return from the close 126 sessions back to its last close, in one formula for every reading: the price change plus every recorded distribution in the window, which is total return where a record exists and price-only where none does. That is the owner's option A rule (STATE, 2026-12-24) applied to this layer on the lead's default, which the owner may veto. A member that stops trading during the month keeps its vote, measured to its last close, until the next month-end list drops it. It is counted as stopped. A bankrupt company's last loss may be missing, but it is normally already a down vote. A member with under 126 sessions of history has no vote and counts as left out.

**The dividend record differs by industry, so the share with a dividend on record is reported beside each reading.** Of common-stock members with a dividend on record in the last 12 months (month-ends 2006, 2015 and 2025, by vendor industry division): 17% to 41% in pharmaceuticals, technology, business services and health care, and 65% to 91% in REITs, utilities, banks, insurance and staples. A price-only vote drags a payer down by half its annual yield over 126 sessions. With assumed yields of 2% to 4% and 1.3 to 2 members per point of return near zero (both assumed, not measured), that tilts the up share about 2 to 3 points in REITs and utilities and under 0.5 in technology, against a margin of 10 to 18 points. With total return where a dividend is on record, the tilt left is estimated under half a point. If the owner vetoes the rule, the fallback is price-only for every member, declared, with that cost stated.

**A fund or yield stands in when:**

| Case | Why |
|---|---|
| Regions such as developed Europe | We hold no foreign members. VGK gives the trend, with the share of eight country funds rising beside it (2005 on) |
| Rates, credit, dollar, commodities | They have no members. Yields (`DGS10`, `DGS2`), HYG less IEF, UUP, DBC |
| Themes and groups under 20 members | Too few votes. Fund from its own start, description only |
| Any group, as a cross-check | A fund carries its dead holdings, so a large gap from the member reading is a warning |

A fund is never spliced into a member series; the answer names its source.

## Fund, or a basket chosen by sensitivity or cointegration?

| Way to build a sector | For | Against |
|---|---|---|
| Sector fund | Dead holdings included; from 2003 for nine sectors | A few giants set the answer; no breadth, dispersion or count; few industries |
| Members by industry code | One vote each; breadth; 17 to 27 industries; dead names | The two flaws above |
| Basket by trailing sensitivity to the sector | Any past date, any name, coded or not; captures a retailer that trades like a tech stock | Picking stocks because they move with the sector makes the basket agree with itself, so breadth and correlation read too high. Membership drifts |
| Basket by cointegration | None beyond the above | Needs years of prices, breaks without warning, and 0 of 471 same-sector pairs passed our earlier screen (older data). A basket tied to the fund only repeats the fund's trend |

**Choice:** members by industry code are the reading. The fund is the cross-check (check 6). The sensitivity basket waits for a consumer: as a second opinion and the way to place names with no code, with 252-session loadings on the sector funds after the market, from a window that ends before the 126-session trend window begins, so a stock is not chosen on the days it is then judged on. Cointegration is dropped here; it stays in the queue as pair trading.

## Second: the other measures

| Measure | From members | Macro version |
|---|---|---|
| Volatility | 20-session volatility of the equal-weighted group return | US market; daily changes in the 10-year yield |
| Correlation | Average pairwise over 63 sessions | Average among the 11 sectors, from sector member returns |
| Dispersion | Spread of member returns over 21 sessions | Spread among sectors |
| Direction | Any measure now less 21 sessions ago | 10-year and 2-year change over 60 sessions; curve slope; credit over 60 |
| Change date | Variance scan on the group return less the market | The same on the market and yields |

- **The owner's three examples.** Semiconductors: trend and volatility from its 48 to 64 members. Rates: 10-year and 2-year change, slope and rate volatility, from 2005-06; this is todo 481's fix. Developed Europe: funds, as above, in dollars.
- **Rules for all.** Each is shown raw and as its rank in the trailing 252 sessions. A value counts from the later of the close and its input's release. An intraday reader sees only what was known. A yield older than five business days is missing, and nothing is filled. Members are those of the last month-end before the day.
- **Fixed windows only.** The longest reach is about 400 sessions. A fitted book must declare its memory (E17), which an HMM or an all-history rank cannot. A state used in a test declares its window and cuts in the spec that uses it, so they are hashed with the spec and a counted run is bit-exact from snapshot, code and spec. The registry (APR) keeps display cuts only.

**Variance scan.** Try every split 10 to 63 sessions back, compare variance after it with the 252 sessions before, keep the most likely split. It returns a score, a date and a direction.

**The seven states used with books,** each cut into bottom, middle and top third of its own trailing 252-session rank:

| State | Formula at the close |
|---|---|
| US trend | Share of all common-stock members with a positive 126-session total return |
| US volatility | Standard deviation of SPY's last 20 daily total returns |
| Sector correlation | Mean of the pairwise correlations of the 11 equal-weighted sector member returns, 63 sessions |
| 10-year change | `DGS10` less its value 60 sessions ago |
| 2-year change | `DGS2` less its value 60 sessions ago |
| Slope | `DGS10` less `DGS2` |
| Credit | 60-session total return of HYG less that of IEF |

### The owner's own list

| Idea | Verdict | Data and depth |
|---|---|---|
| Breadth | **Keep: it is the trend reading** | Held, from mid-2004 |
| New highs and lows | **Keep, second stage.** Share of members at a 252-session high less the share at a low, per group. Shows extremes the trend reading misses, but moves closely with it, so a test uses one or the other | Held, from about the end of 2004 |
| Risk on, risk off | **Keep, second stage, as parts and not one blended score:** cyclical less defensive sector trend readings, credit, and SPY less Treasuries (TLT) over 60 sessions. Blending needs weights, and choosing weights is more looks | Held: 2004, 2007 and 2003 |
| Short interest | **Keep as description only.** Share of shares sold short by group, from its publication date. Two reports a month over eight years is too short to test as a state. The per-stock form is queue family 1 | Held in raw files from 2017-12-29; the table is still empty |
| Margin debt | **Drop.** One monthly number for the whole market, published weeks late, that mostly follows prices | Not held; free from FINRA (depth unverified) |

## How fast can a change be seen?

Simulated median delay in sessions for one group, at one false alarm per 504 sessions. Watching the whole list needs a stricter cut, so real delays are longer. The ideal detector is told the size of the shift and sees normal days. Our scan is told nothing.

| Shift | Ideal, normal days | Our scan, normal days | Our scan, clustered volatility |
|---|---|---|---|
| Volatility doubles | 5 | 6 | 20 |
| Volatility up half | 13 | 14 | 68 |
| Volatility up a quarter | 33 | 36 | 179 |
| Return shifts by a Sharpe of 2 | 110 | | |
| Return shifts by a Sharpe of 1 | 178 | | |

Real returns look like the last column. So a doubling of volatility is typically seen in about a month, and smaller rises often come too late to use. A change in direction typically takes five to nine months even for the ideal detector, and with a false alarm every two years many alarms would be wrong. We date volatility changes and describe direction with the trend reading; we do not claim to call turns.

**How methods fail**

| Failure | Guard here |
|---|---|
| Fitting on the whole history | Nothing is fitted; windows fixed first |
| Smoothed states and back-dated breaks | Forward only; a change is known on the day it was computed |
| Labels swapping at a refit | No fitted states; the kept HMM orders states by volatility, but its cut still moves |
| Lag | Reported with every turn and change date |
| Regimes found in noise (phase 171: 34 of 34) | A fitted challenger must beat scrambled data and these measures |

**Events.** 119 classified 8-K event types are on disk from 2020, tagged by the vendor in one later pass. A group's event rate can use the same members and scan. It waits.

## How many regimes?

**This design has no number to choose.** Each state is a continuous value. The thirds in the disclosure table are a reporting convention, the same for every state, and not a claim that three regimes exist. Up, down, mixed and turning are display words with cuts set by member count, not four regimes.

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
| `breadth_vol` | Carry the idea | Its breadth used today's tag list; the member trend reading replaces it |
| `curve_credit` | Rebuild | "Steep" is mostly the 10-year yield falling. Yields replace it |
| `fx_dollar_carry`, `commodity_momentum_ts` | Delete | One-bar shocks; "contango" reads no futures curve |
| `causal_rank`, `tf_window` | Delete with their callers | Unlimited memory; intraday copies nobody reads |
| Volatility HMM, `regime_volatility`, its disclosure and coverage auditor | Keep | The one fitted state that beat scrambled data; causal since 186-13. Per name, disclosure only |
| Trend HMM: seven `hmm_*` columns and the `regime` label | Replace, owner decides | It measures volatility. The trend measures above are the refinement the owner asked for on 12-24 |
| Nine market-wide columns in `feature_vectors` (`vix_z`, `flight_quality`, `flight_quality_trailing`, `yield_slope_z`, `tip_tlt_ret_z`, `hyg_lqd_ret_z`, three `sb_corr` columns) | Leave storage | The same for every name, so they cannot rank names. None is in the daily blend |
| `equity_beta_z`, `rate_beta_z` | Keep | Differ by name; the blend uses them |
| Economic series store | Keep, turn on | Release dates are measured for the yields (todo 482) |
| `tag_calibrator` loadings | Not for research | Overwritten in place, so no history |
| ITR and industry classification | Keep as the source of group names and of members from 2026-09-25 | Not a source of past membership |
| `macro_features` | Delete after export, owner decides | Nine days of June 2026, no reader |

## What the old ideas are worth

| Idea | Verdict |
|---|---|
| February 2026: moving-average trend (SMA 20 and 50 with ADX), Supertrend, Kalman trend | The question was right. They were per name, on minutes, with untested cuts. The group reading replaces them |
| February 2026: GARCH volatility, four levels | Fixed coefficients on one-minute bars, never fitted. Its ratio survives as a feature column. A fitted GARCH is a later challenger to the 20-session measure, not a starting point |
| February 2026: first HMM, and BOCPD change detection | The HMM's trend states turned out to be volatility states. BOCPD has unlimited memory; the scan replaces it |
| February 2026: blocking signals by regime | Do not repeat. By March it suppressed every signal, so nothing could be measured. Regimes report first and never gate |
| Average correlation and dispersion (2026-09-23 design, never run) | The best of the later ideas: how many separate bets a book really has. First conditioning test |
| Rate quadrants; participation (RSP less SPY) | Quadrants in, as numbers. Participation waits: a close cousin of breadth |
| Transition detection by HMM entropy (2026-03) | Right question; turning and the scan replace it |
| Several HMMs per name; Hurst and percentile regimes | Closed for this layer. The queue keeps the retests |
| Persistence inside regime buckets, "0 of 270" | A weak prior, not a finding: 108 cells were testable and the looks are void |
| Group lead-lag | Stays in the queue as F3, one look per declared pair and lag |
| Regime-specialist models, regime-split tag loadings | Drop. They split a small sample |

## Does a signal or strategy work better in a regime?

**Disclosure, no look.** Each book reports by the thirds of the seven states above. It never gates or picks. A state with fewer than 10 separate top or bottom episodes is disclosure only and cannot be tested. A pattern seen there and then used is a new look that names the table.

**A test, one look per state.** A book holding signals plus signals times state can pass on the signals alone, so that is not the test. The tested book holds **only the state part**: the base book's weights times the state less its own trailing mean. It earns nothing if the signals work equally well everywhere. The declared statistic is its t; its overlap with the base book is reported. The base book is a separate look, taken first. The state multiplies the finished weights: our construction ranks each day's forecasts, which would erase it if applied earlier.

**This asks whether the whole blend pays more in a state.** If one signal works in calm markets and another in turbulent ones, they can cancel. The version that catches this fits a combiner on signal-times-state terms only. It is a separate look, and it has more to learn from the same few episodes.

**"Only in one regime" and "only at a change"** are the same test, with the state being in or out of the window. A transition is the turning or scan score as known at the close, traded at the next open. Never use a date marked afterwards, such as an official recession date.

**Power over 20 years**

| Effect | One declared 5% test | At the counted bar (about 4.04) |
|---|---|---|
| Sharpe 1 in the best third, 0.5 in the middle, 0 in the worst | 57% | 1% |
| Works only in one third of days | 80% needs an active Sharpe of 1.2 | 2.3 |
| Works only in the 21 sessions after a change (an eighth of days) | 1.7 | 3.3 |

Comparing the raw returns of the two books instead would cut the first figure from 57% to 25%, which is why the state part is tested alone. The last row assumes 20 real changes and 10 false ones. The lag makes it harder: after a doubling of volatility we are typically 20 sessions late, so an effect lasting 21 is gone. Only effects that last months are candidates.

**Where the power is.** The market changes state perhaps 20 times in 20 years; thousands of stocks and dozens of groups change far more often, though together in a crisis. So the better test uses each stock's own state or its group's trend. Power for that must be simulated.

**Looks.** One per signal set, state and window declared. Testing the blend's 199 members one by one in 7 states and 3 windows would be 4,179 looks and lift the bar from 4.04 to 4.31. One state-part book over all of them is one look; so is one fitted on signal-times-state terms.

The same book with the state series shifted in time is disclosure: no look, no pass or fail. If it does as well, that is a warning. Acting on it is a new look.

**Order, after a base book exists:** each stock's group trend first, since the market changes state perhaps 20 times in 20 years while thousands of stocks change far more often. Before it, an effect half the published size is planted in simulated data and run through the real S1, a check that reads no return: power below 0.5 means no test. Sector correlation and the 10-year change (the owner's bullish-rates question) are market-wide states, at 1% to 2% power at the counted bar by the table above, so they are disclosure only until a test has power. Each test needs simulated power of at least 0.5 first.

## Do groups keep trending, and do macro regimes favor sectors?

**The runner cannot test either today.** S1 subtracts the market, each name's group and five common factors, which removes most of the group move. It would take a panel of group returns measured against their average, a certified test shape for so few series (todo 859; a battery has taken about 35 hours), and a ledger entry for the target.

- **Groups keep trending:** one look, on that panel.
- **"Names in a rising group rise":** one look in today's runner, but S1 may erase it. First plant an effect half the published size in simulated data and run it through the real S1. Power below 0.5 means no test. The check costs no look.
- **Macro regimes favor sectors:** history is short. Since 2005 there are about three Fed tightening cycles, three easing cycles, two recessions, one inflation surge and a dozen swings in the 10-year yield (general knowledge, not our data). A sector must beat the others by about 7% a year more in rising than falling swings to be found 80% of the time in one 5% test.

Published evidence, from secondary summaries: rotating on Fed policy beat the market by [3.8% a year before costs, 1973 to 2005](https://www.cxoadvisory.com/economic-indicators/sector-rotation-based-on-monetary-policy/); perfect knowledge of the business cycle earned [2.3% a year, 1948 to 2007, not significant after timing errors and costs](https://www.cxoadvisory.com/economic-indicators/perfect-sector-rotation).

So for sectors by rates, start with public industry portfolios, which include durables, against the 10-year yield from 1962 to 2003. It stops there so our own years stay a second sample. One declared look, with about 57% power for a Sharpe of 0.3 in one 5% test. Only if it holds, one look on our groups from 2005: cyclicals over defensives when the yield is falling, the reverse when rising.

## Other concepts worth pursuing

Ranked by fit to what we can test and hold. None has been run. Each is a new row in the [hypothesis queue](../ideas/2026-12-04-post-sweep-hypothesis-queue.md) and costs one look when declared. "Group panel" means it also needs the small-panel test shape above.

| # | Concept | Data | Held? |
|---|---|---|---|
| 1 | **Stocks out of step with a broad group move.** Plain catch-up is already the queued `reversal_21`. New here: it should be stronger when most of the group moved, since the stock is then the odd one out. Must add to `reversal_21`. Today's runner can test it | Daily bars, universe, SIC codes | Yes |
| 2 | **Narrow against broad group moves.** An industry carried by a few large names is weaker than one where most members rise | The same, plus dollar volume. Group panel | Yes |
| 3 | **Supplier and customer industries.** News reaches a supplier's industry after its customer's. The published link table fixes the pairs, so no scan | Government input-output tables, each used from its release date. Group panel | Prices yes; tables no, free to get |
| 4 | **Insider buying across an industry.** Many insiders buying at once says more than one | Form 4 filings, from late 2006, with a gap in 2014. Group panel | Yes; needs dated company links (todo 810) |
| 5 | **Why yields are moving.** Split the 10-year yield into its real part and expected inflation; stocks may react differently to each | `DGS10`, `DFII10`, usable from 2005-10 | Yes. Two more states |
| 6 | **Group sales and margin trend.** Share of an industry's members with improving results | Statements as first filed. Group panel | Partly: from 2011, but the vendor overwrites restated figures, so not yet honest for past dates |
| 7 | **Term premium and funding stress.** Is the bond market or the lending market under strain | `THREEFYTP10`, overnight lending rates | Yes, but usable only from 2016 and 2018. Description only |

The first is the one to draft after a base book exists.

## Smallest version for the next feature rebuild

Nothing here is stored in `feature_vectors`, so the rebuild needs:

1. **The trend reading** for the US market (all names, coded or not), 11 sectors and the industries with 40 names and 20 coded members, passing the checks. It is one research module that nothing imports until a spec names it, so no recorded code key moves.
2. **The column list,** which goes to todo 844: nine market-wide columns leave and the trend HMM columns go, as the owner ruled on 2026-12-26. `hmm_vol_prob_calm` stays while `segments.py` reads it. The rebuild is gated by that list alone; this layer does not gate it.

| # | Check, before `oos_start` | Pass |
|---|---|---|
| 1 | 200 random sessions per measure, inputs cut at what was known | 0 differences |
| 2 | Two full runs | Identical |
| 3 | SIC map against our classification, live names | 90% agree on sector |
| 4 | Each sector: the coded share, and the gap between the reading from tracked-coded members and the one from dead-coded members | Both reported with the reading; not a gate |
| 5 | Members with a usable return, each group and day | 95%; the rest counted, never filled |
| 6 | Sector reading against the sector fund's own 126-session trend | Rank correlation 0.7; larger gaps explained |
| 7 | The weights on simulated data | Survivor tilt within 1 point of the up share at 20% and at 50% dead; the noise by coded member count reported |

A failed check blocks that group. If 3 fails, history falls back to sector funds, labelled as funds. The checks show the reading is right and causal, not that it is useful. The second-stage measures repeat checks 1, 2, 5 and 7; yields are also checked against `T10Y2Y`, and two states correlated above 0.80 cannot both be tested.

**The XLF trap.** On 2016-09-19 XLF handed out $4.44 a share of real estate holdings that our preferred dividend record lacks, so its close shows a false 18% fall. Any fund use reads that event from the Massive record.

**Computed on read, no table, writer or timer.** One pass over daily closes. A dashboard route calls the same functions and refuses when its inputs are stale. This drops the first version's migration, writer and timer.

**The industry-code input** has no home today: the vendor bodies are stored unparsed and S0 reads Postgres only. The data lane builds it as one committed file or one small parsed table, pinned by capture date and hash, and the reading takes it from there.

**What waits:** the display words, the margin and the turning cut (next section), the sensitivity basket, the second-stage measures, regions and themes, the live reading (todo 650), events, the S7 slot and every test.

## What waits: the display rules, kept as designed

A consumer declares these in the spec that uses them (under "Second: the other measures").

- **Words.** Up and down when the share is above or below 0.5 by the group's margin; mixed between; turning when it has moved over the last 21 sessions by more than the group's cut.
- **Margin by member count.** With a fixed 0.6 and 0.4, a group of 20 with no trend at all would read up or down half the time by chance. The margin is 0.82 divided by the square root of the member count, and never below 0.10: 0.18 for 20 members, 0.12 for 50, 0.10 from 67. That keeps chance labels near 10% if members were independent. They are not, so the true rate is higher and must be reported.
- **Turning cut for the whole list.** One false turn per 504 sessions in each group would be one every 13 to 17 sessions across the 29 to 39 groups shown. The cut is set for the list instead: one false turn per 63 sessions over all groups together, which makes it stricter for each group, and later.
- **The sensitivity basket.** 252-session loadings on the sector funds after the market, from a window that ends before the 126-session trend window begins, as a second opinion and the way to place names with no code.

## Ledger entry this needs

Nothing is filed for the daily blend (442). One entry is filed when the first conditioning test is declared, and then amends unified design 5.2 and states:

1. The seven states, their formulas and their thirds as tabled above replace the four `market_regimes` groups and their 31 cells.
2. **More than one conditioning variant is allowed,** each its own look. Rule 3 allows one. Its state list (volatility, breadth, curve, dollar) gains sector correlation, yield changes, credit, group trend and each name's own state.
3. The tested book is the state part alone, or a combiner on signal-times-state terms alone.
4. Kept per state: share of P&L, mean, HAC t, hit rate, effective observations and the regime-explained share. For a book already read these come from its stored tested series (`research_run_series.d_s`). IC by state, and the split by member and family, need the book's arrays; the daily blend goes without them, later books report them.
5. Under 10 episodes, disclosure only.
6. The 2026-11-09 amendment on regime-stratified IC names the `market_regimes` groups. They are replaced by these states. Each stratified cell stays a counted attempt.
7. The checks above and the rule for choosing a number of regimes.

Until it lands, 5.2 stands as written.

## Order

1. The data lane builds the industry-code input (above).
2. Build the trend reading outside the 442 closure (`code_identity.import_closure` first), as one research module that nothing imports until a spec names it, and run the checks. Turn on the economic series timer.
3. Second-stage measures; the live reading once 650 is done.
4. With the first batch that moves code keys, after the 442 read: delete the old code and its readers (`regime_signals`, about 1,570 lines with its old service, which have no live user and two readers, `statistics/factor_math.py` and the hand-run cross-sectional service; `vocabulary_drift.py`, the freshness route, the APR keys), move `_compute_vix_pct_rank` beside `tag_calibrator`, hand the column list to todo 844, and update the pages that describe what runs today: `CLAUDE.md`'s pipeline line, glossary, ITR, layer map, system overview, canonical truth registry.

The column list alone holds the feature rebuild and, through it, the intraday rebuild (todo 584). This layer holds neither, and does not hold 650 or 442. The dependent todos, idea notes and plans point here.

## Owner decisions

Both decisions of the second revision were ruled yes on 2026-12-26 (STATE, "Owner rulings 2026-12-26, regime data").

1. **The return of a vote (third revision):** total return where a dividend is on record, price-only where none is. The lead tells the owner as a default they can veto.

The two earlier decisions, for the record:

1. **May the old regime rows (5.2 million) and `macro_features` (5,977) be deleted,** after export to a file, a count and hash check, and a copy on the standby host? They cannot be rebuilt. Recommended: yes. Until then they stay, unread.
2. **May the seven trend HMM columns and the `regime` label go in the next rebuild?** The trend reading is for groups, so this is not like for like: the per-stock label ends, and a stock's own trend stays in its ordinary momentum columns. Recommended: yes.

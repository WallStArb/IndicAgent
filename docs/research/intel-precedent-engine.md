# PrecedentEngine: what happened after similar cases

Date: 2026-07-02, refined 2026-12-26 at the owner's request. Status: design, nothing built or run, no look taken or declared. The canonical definition cited by the glossary and naming system. Earlier full text: git history. Status and looks: the precedent row of the [hypothesis queue](../ideas/2026-12-04-post-sweep-hypothesis-queue.md).

Owner: "pattern or histricalbsimilsrities between securities or sometjjng" (the original framing); "add detail refine/improve and raise its importance and profile some" (2026-12-26).

## Verdict

"Find similar cases" is two things with different answers.

- **Descriptive uses rise.** A monitor that says when today looks like nothing on record, and a lookup that names similar past dates, cost no look. They join the second stage of the regime layer ([858](../../.planning/todos/pending/858-macro-and-sector-regime-layer.md)).
- **The forecast does not rise as a bet.** On our estimates it fails both power and cost. It moves up only for one cheap test on made-up data, which can end it without a look.

It stays one evidence source inside the one book, never a second system.

## Four uses

| Use | What it returns | Kind |
|---|---|---|
| Similar past states of a stock | The average later residual return of similar name-days, across all names | Forecast, counted (the pinned test below) |
| Similar securities | The names that move most like this one | Description. Second opinion for names with no industry code, as 858 designs it. As a forecast it is neighbour lead-lag, dropped 2026-12-25; its queue row says what reopens it |
| Similar market or sector states | Past dates, one per 21-session block, and their distances | Description only |
| Nothing like this seen | How unusual today is against the past | Monitor, reads no outcome |

One stock's own past is too short to average: 252 noisy days cannot show an effect this small. So the forecast pools all names, and own history is a lookup.

Market states cannot be a counted test in this form. The market changes state perhaps 20 times in 20 years, and a one-year library holds almost none of them. Even the list of dates is not neutral, since a reader knows what followed March 2020. A later test that uses a state someone looked up lists that lookup under `informed_by`.

## Leakage rules

- **Two cut-offs.** A neighbour's inputs were known before the decision, and its outcome window had closed. At horizon 5, entered at the next open, the library ends 6 sessions before the decision.
- **Scaling** uses that day's cross-section or the past only, never the whole history.
- **Dead names stay in** the library until they end, with membership as of each date.
- **Same date.** Rows from one day share that day's shock, so thousands of neighbours may be far fewer independent cases. No date supplies more than 2% of the neighbours, and the number of distinct dates is reported.
- **Same name.** A name is never its own neighbour. Otherwise the term partly becomes the name's own past average, which the statistic (E17) subtracts. No other name supplies more than 50 rows.
- **Ties** break by date, then instrument id.

## The pinned test

One setting each, chosen by reason and before any result. Changing one is a new attempt.

| Choice | Value | Reason |
|---|---|---|
| Inputs | `ret_lag_fast` (5 sessions), `volume_z`, `garman_klass_vol_z`, `high_52w_dist`, `idiosyncratic_volatility` | A price move may mean different things by volume, volatility and distance from the high. Five, because the gain fades by 20 |
| Scaling | Rank within the day, equal weight per input | Nothing fitted |
| Distance | Euclidean | Cosine ignores size, so an extreme day can match a mild one in the same direction |
| Library | The 252 sessions before the embargo, all eligible names, renewed every 21 sessions | An all-history library has no valid memory L under E17 |
| Neighbours | 5% of library rows, about 38,000 of 756,000 at 3,000 names | If neighbours were independent, the noise of the average would be about 0.5% of one return's spread, the size of the effect planted below. At 1% it would be 1.2%, mostly noise; far above 5% the neighbours stop being similar |
| Weighting | Equal | A distance kernel is one more setting to choose |
| Outcome | 5-session S1 residual return, less a ridge on the same five inputs fitted in the same library | Leaves only what a straight-line model misses. Five coefficients on 756,000 rows fit almost no noise, so no second fitting window is needed |
| Missing input | No forecast | Nothing is filled |
| Tested series | The term alone, sign +1 | The blend plus the term could pass on the blend alone |

Memory L is about 550 sessions by arithmetic (inputs 273, library 252, renewal 21, embargo 6), to be measured before registration. The inputs were among the 1,896 one-day looks already read; a preregistration discloses that. They were picked by mechanism, not from those results.

**Exact search only.** Counted work searches a pinned snapshot in memory. An approximate index can change the neighbours, and a live table changes under the test. pgvector 0.8.7 is installed (checked read-only 2026-12-26, no table uses it) and serves lookups only. A lookup returns names, dates and distances. Outcomes are joined only by the research runner, which counts the look. A book that used the term would run the same exact search live.

## Power, cost and looks

The Sharpe and turnover figures are judgment, not measurement.

| Question | Answer |
|---|---|
| Power alone, Sharpe 0.2, 15.5 years, bar 4.04 | 0.06%. At half that Sharpe, 0.01% |
| Sharpe for even odds | 1.03 |
| Gain inside a book of Sharpe 0.7, if fully independent and ideally weighted | 0.70 to 0.73; power 10% to 12% |
| Gross return | About 40 bp a year at 2% book volatility |
| Cost above $250M a day | 380 to 760 bp a year at the open; about 70 to 330 bp at the close |
| Looks | One declared test, up to about four charged attempts (member and book, on two panels) |

So no counted test alone is justified. The only route in sight is as one member of a second combined book, where it adds no attempt of its own and shares trades. That gives no verdict on the term itself. It is a fitted term, so it needs its own size battery or a certified shape C ([test cadence](../plans/2026-12-26-test-cadence-design.md)).

**Synthetic evidence so far** (2026-12-25; true IC 0.02, independent inputs, 100,000 training rows or 200,000 at 5 inputs, one seed). The neighbour count shown is the best one with hindsight, so the figures flatter it.

| Inputs | True pattern | Ridge IC | Neighbours IC |
|---|---|---|---|
| 5 | straight line | 0.0198 | 0.0191 |
| 5 | one interaction | 0.0007 | 0.0108 |
| 20 | straight line | 0.0175 | 0.0151 |
| 20 | one interaction | 0.0001 | 0.0040 |
| 20 | half and half | 0.0070 | 0.0061 |

## First step, no look: the kill test

Made-up data only, one run, the pinned settings above and no menu.

- **World:** 3,000 names correlated through a market and groups, fat tails, inputs as persistent as the real ones, targets passed through the real S1 step.
- **Three arms on the same inputs and neighbours:** nothing planted; a straight-line effect of IC 0.01; that effect plus one interaction of IC 0.005.
- **Size:** 40 seeds, five library renewals each. Standard errors come from the spread across seeds.
- **Pass, all three:** in the third arm the term's mean IC is at least 0.0025 and more than two standard errors above zero; in each of the other two it is within three standard errors of zero.
- **What the line means:** a delivered IC of 0.0025 is a Sharpe of about 1, the level needed for even odds, if 3,000 names gave independent residuals for 50 five-day periods a year. They do not, so the line is lenient. Our Sharpe guess of 0.2 is an IC of about 0.0005, a tenth of what is planted.
- **Expect a fail.** By arithmetic, noise cuts the planted 0.005 to about 0.0035 with independent neighbours, and to 0.0020 if overlapping five-day outcomes leave a fifth as many. Blurring among unlike neighbours costs more.
- **A fail is still fair.** The planted effect is ten times the size we guess is real, so a method that misses it cannot find the real one. The line and the settings do not move in response.
- **Cost:** about 9 core-hours of search, derived from an earlier timing of 3.4 ns per element. The date and name caps and the S1 step are not timed. It takes the heavy slot unless the lead names it light, and it records its own timing.

A pass shows only that the method can find such a pattern, not that one exists. It opens the member route above and nothing else.

## What ends it

1. The kill test fails. No second run with other settings.
2. The blend's 199 members explain more than half of the term's rank variance. This reads past prices as inputs, so the lead rules before it runs.
3. The book it would join is not positive after costs with it included.
4. Its size battery fails, or a counted test is lost. Neither is retried with a changed setting.

## The monitor and the lookup

- **Inputs are raw values scaled by the past,** not same-day ranks, which look alike every day by construction. Market: the seven states of the regime design. Stocks: the five inputs above.
- **Library:** a fixed 1,260 sessions for the market and 252 for stocks, ending 21 sessions back, because yesterday always looks familiar and distances shrink as a library grows. "Nothing like this" therefore means in about five years, or one.
- **Output:** the distance to the nearest past case, as its rank among earlier days' own distances; for stocks, the share of names beyond the past 99th percentile.
- **First use is data quality.** A strange stock-day is often a missed split or a bad bar.
- **It reports and never acts.** Using it to size, filter or stop a book is a new look.
- **Drop it** if it ranks days like the volatility state does (rank correlation above 0.80).
- History is computed before `alpha.validation.oos_start`. A live reading uses inputs after it and needs the same ruling as 858's live reading.

Start in memory. A table and an index wait for a lookup measured as too slow. If one is built: one `embeddings` table with an `embedding_version`, a stable feature order, no comparison across versions, and no outcome in the table or readable by the lookup's database role.

## Place in the order

Rank: the forecast sits behind all eight ideas in the 859 screen. The monitor and lookup sit in 858's second stage.

1. The price fix (650) and the daily blend (442), unchanged. This term cannot help either.
2. The kill test, after the eight-row screen of [859](../../.planning/todos/pending/859-test-cadence-certified-shapes.md). Those ideas have better odds.
3. The monitor and lookup, in 858's second stage after the trend reading. They do not gate the feature rebuild.
4. The forecast, only after a pass, the 442 read and a decision to build a second combined book. It gets no phase of its own.

Similarity over filing text and company links is a separate set of ideas, ranked in the [idea notes](../ideas/idea-notes.md#similarity-search-for-edge-ranked).

## Dropped from the earlier design

Its own measurement stack; approximate search for counted work; cosine distance; hard regime filters (the stored regime labels are deleted, and each filter splits the sample); the four sub-scores and outcome-shape labels, each of which would be its own look; the multi-timeframe form. Retrieval per feature family (todo 167) stays an idea, a new attempt for each family.

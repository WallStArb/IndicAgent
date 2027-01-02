# Price and time ideas after the 442 book (2026-12-25)

**Status:** idea, not a registration; no look is taken or declared. Proposed by two research agents; the first two were
attacked by a third (review below). Sharpe, turnover and power figures are estimates from published results and synthetic runs; no real
return was read. Status of each idea is its row in the
[hypothesis queue](2026-12-04-post-sweep-hypothesis-queue.md).

Owner 2026-12-25: price and time strategies first; filings and fundamentals later.

## What success means (proposed 2026-12-25; the owner has not set these)

Each idea passes these in order and stops at the first it fails. Gates 4 to 6 are the existing evidence rules
(`docs/plans/2026-09-24-evidence-framework.md`, E18); 1 to 3 are cheap and charge no look.

| Gate | Passes when |
|---|---|
| 1. Card | Every line of the head-quant test card is filled |
| 2. Synthetic | Power at least 0.5 at half the published effect, through the real statistic, and size holds on a null |
| 3. Cost | Estimated net expectation is positive at measured cost and the idea's own turnover |
| 4. Selection | Selected by StepM with every look counted |
| 5. Promotion | Positive net expectation after costs |
| 6. Confirmation | Frozen book passes one test on its own forward span |

Program measures, about the speed and honesty of testing, never about results found (a target on edge found invites
searching until something passes): ideas carded; share stopped before any look; days from card to counted verdict;
looks charged per selected book; books accruing a forward span.

Proposed targets to 2027-01-31: the 442 counted result read; ten ideas carded with power computed; at least one with
power 0.5 and positive estimated net, or a written finding that none exists with the data held.

## The arithmetic every idea faces

At about z 4.04 over 15.5 tested years, even odds of selection needs a true annual Sharpe near 1.03. Equal members of
Sharpe s at pairwise correlation rho cap at s / sqrt(rho)
([screen](../../scripts/research/book_power_screen.py), todo 847). A price-only stack plausibly reaches 0.6 to 0.8 gross.
Traded at the open, the slower designs below need a Sharpe of roughly 0.8 to 1.9 to pay their costs.

## Owner ruling: predictable gaps and flows can be edge (2026-12-25)

Owner, typed in the edge session about 14:45 EST: "am gaps and buying pressure based on fund or market mechaincs can be a
demonstable edge if data proves we can predict (maybe its based on market regime?) we should.  I dont want canon to rule
out new ideas - we are refining our mandate and north star is learn/adapt like Renaissance and Simons". So a persistent,
predictable overnight gap is no longer ruled out because the current statistic removes it. This changes no rule yet and
lifts no hold.

What has to be built before such an idea can be counted:

- **A second declared statistic**, beside E17 and not replacing it: the P&L without the subtraction of each name's own
  past mean. E17 subtracts it because a standing tilt can come from things that are not prediction: market, sector and
  other risk exposure, survivorship (today's universe favours past winners), and price errors such as a stored open that
  is not the auction print.
- **Guards that answer those causes:** neutral to market, sector and size; dead names included; official auction prices;
  a null simulation that plants static means and price errors and shows the test does not fire on them; confirmation on a
  forward span.
- **A ledger entry and independent review before any real result**, so the definition is fixed blind.

Flow and mechanics ideas to card next, each with a stated forced trader: the closing-auction imbalance and overnight
reversal, leveraged ETF rebalancing into the close, month-end and quarter-end rebalancing, index reconstitution (no event
history yet). Market regime is a condition to test on top of one of these, declared up front, since each state splits the
sample and adds looks.

## Forced-flow screen (2026-12-25)

One research agent's analytic screen at half the published effect and z 4.04; not reviewed, no real result read. No
candidate passes both power and cost.

| Candidate | Power | Outcome |
|---|---|---|
| End-of-day reversal (buy the day's losers from 15:30 to the close) | 0.97 at an assumed 20 bp daily spread; 0.14 to 1.00 for 15 to 40 bp | Fails cost: can pay 0.47 to 0.86 bp per dollar traded, against a 3.3 bp half-spread above $250M a day |
| Dividend month | 0.01 to 0.15 | Fails power |
| Stock and bond rebalancing | 0.06 | Fails power |
| Leveraged ETF hedging into the close | about 0.06 | Fails power |
| Month-end cash, options expiry | below 0.01 | Fails power |
| Closing-auction reversal overnight | not computed | The signal is known only after the auction prints |

What would change it: for the reversal, entering passively to earn the spread, or using it only to time orders another
book already places (no added turnover); for rebalancing, a Sharpe of 0.88 rather than 0.54, or 56 years of data; for the
auction reversal, an order-imbalance feed before the cutoff.

Re-costed with the close-window spread (1.8 bp above $250M a day, not the 3.3 bp all-day figure): a free auction exit
still leaves about 3.7 bp a day of entry cost against 1.9 to 3.4 bp earned, so the reversal still fails.

## Kill review (2026-12-25)

- **Night and day persistence: not now.** E17 subtracts each name's older mean; with a quarter of the tilt permanent, power
  is about 0.23. With rank weights break-even is about 0.7 bp per dollar traded. The stored open matched the official open
  on 62% of name-sessions of the auction scan (mean gap 5.5 bp; the close always matched), and a per-name error would
  mimic the effect. Next: rule whether a constant night tilt counts as edge; if it does, compare stored and official opens
  by year, before `oos_start`.
- **Neighbour lead-lag: dropped as designed.** The closest paper assigns most of the effect to industry returns, which S1
  removes from the target. The rest is about 56 bp a year at half size (112 at full) against 180 to 380 bp of cost at the
  open. It returns only with a design that is not mostly industry momentum and a cheaper way to trade.

**Disclosures for any later preregistration:** the review saw about 20 recorded test results printed in repo documents,
including `overnight_gap` and family F2's one-line outcome, and it summarized stored-versus-print price gaps on 33
sessions after `oos_start` (no returns, no signals). Records conflict on whether F2 ran.

## Gap statistic: not designed yet (2026-12-25 evening)

The second statistic was to be designed around night persistence, night leg only. It stops at price validity, so no
statistic is specified. The owner's ruling stands: the idea waits on data and a cost rule, it is not retired. No look,
no real return.

- **Price (blocks).** The night leg exits at the open. The stored open matched the listing venue's official opening print
  on 62% of name-sessions of a 33-session 2026 scan (mean unsigned gap 5.5 bp over 233 names, rows over 100 bp set
  aside; the close always matched), and the signed effect sought is 2.9 to 4.5 bp a night. A lasting per-name error mimics it. We know of no held source of official opens before 2025:
  the trade-window pull covers 2025 and 2026 only. Vendor definitions of the daily open were not found.
- **Possible control, not reviewed:** the same test on the return from the close to 09:35 (first 5m bar) does not use
  the stored open, back to 2003: an effect that survives there is not made by open errors. One that vanishes is not
  proof it was, since a daytime reversal could erase a real effect by 09:35. Missed splits and dividends survive the
  control, drift after the open shows in it, it needs the 5m data gate, and it is a real-return look on a target other
  than open to open, so it needs a declared look, a ruling and the hold lifted.
- **Cost (undetermined).** Night only, rank weights, half the published size: break-even about 0.72 bp per dollar traded,
  0.62 after sales fees. With the design 9.2 impact term, `sigma * sqrt(Q / ADV)`, at an assumed 200 bp daily
  volatility and coefficient 1, a $25k order costs 2.0 bp in a $250M-a-day name and 1.0 bp in a $1B name; a $5k order
  0.9 and 0.45 bp. It passes only for small orders in the largest names, if the square-root form holds at that size.
  Real small orders cannot show their own impact, and trades alone cannot measure it.
- **What reopens it:** the signed gap between stored and official open, by name, on the 2025 sessions held (all before
  `oos_start`; inputs only, no signal weighting) shows no lasting per-name error, and a ruling that this carries back to
  earlier years; or official opens for the history. Then the statistic is specified as listed above.
- **Meanwhile:** the leg effect may still choose the auction for orders a book already places (no added turnover).
- **For the lead:** F2's status conflicts across records (queue says run and ruled not evidence; the archived
  preregistration and verdict ledger say never run). Settle it before any `informed_by` line.

So no gap or flow candidate screened here has been shown to clear both power and cost. That is not yet the "none exists"
finding the proposed targets allow for: night persistence has its cost undetermined.

## Night persistence: cost and price check (2026-12-26)

**Cost, redone.** Goyal, Jegadeesh and Wu, Table 3 (closing auctions) and Table 5 (opening auctions), model A, give
Large-cap coefficients that the 12-25 draft did not use (it applied the Small ones to Large names). Large is above the
median NYSE market value. Night only trades the close and the open, so the charge per dollar is the mean of the two
impacts `100 * lambda * sqrt(Q / ADV)` bp plus 0.1 bp of sales fees. Break-even is 0.72 bp. Names above $250M a day,
median $485M, about 62% NYSE (four 2025 dates):

| Order per name | NYSE only | 62/38 NYSE/Nasdaq | Nasdaq only |
|---|---|---|---|
| $1k | 0.23 | 0.39 | 0.67 |
| $5k | 0.39 | 0.75 | 1.38 |
| $25k | 0.74 | 1.54 | 2.95 |

So the night-only form is not dead on cost, only for small orders: at about $1k a name it keeps roughly 3% a year on $1
long and $1 short at half the published effect. These are point estimates, extrapolated far below the order sizes the
paper observed, from a sample of names with pre-market trades; ADV above $250M stands in for their size class. The
registered charge is still the half-spread (ledger 2026-12-19a), under which the idea fails, so counting it needs that
amendment (todo 855), which loosens a gate and is the owner's. Power on this subset is below.

**Price check, written, never run, not on main.** `git show e1538367e` holds it (branch removed 2026-12-30, commit in ~/backups bundles):
it measures the night return that a signal keyed only on stored-open error would earn, on the pre-boundary 2025 sessions
of the window capture, with pass level 0.9 bp (one-sided 95% upper bound) and fail level 2.25 bp fixed before any run.
It is a ceiling only if the error is unrelated to a name's true overnight drift and recent overnight returns, which it
does not test. It is not worth a heavy slot while the idea is parked.

**Disclosure.** On 2026-12-26 the edge session printed the first lines of `logs/lead/step1-full-1221b/step1_rows.csv`,
which showed stored and official open and close prices of two names (AA, AAPL) on 2026-03-11, after the boundary. No
signal, return or choice used them.

**Power and status: parked (2026-12-26).** Common stock members above $250M a day were 24% to 47% of those above $100M
(monthly `universe_membership` counts, mean 0.35), 39 names in 2005 and 355 in 2025. `book_power_screen.power` at z 4.04
(1,898 looks), for the published size halved, night and day together (Sharpe 1.2) and night alone (0.95). The loss
columns assume Sharpe scales with the name count ratio to the power 0, 0.25 or 0.5; which holds is not measured, and
whether the published Sharpe applies at our $100M breadth is an assumption too. "A quarter permanent" keeps 65% of the
Sharpe after E17; the other rows are what a second statistic without the subtraction would face.

| Form | Case | Years | No breadth loss | Fourth root | Square root |
|---|---|---|---|---|---|
| Night and day | nothing permanent | 15.5 | 0.75 | 0.34 | 0.11 |
| Night and day | nothing permanent | 18 | 0.85 | 0.45 | 0.15 |
| Night and day | a quarter permanent | 18 | 0.23 | 0.07 | 0.02 |
| Night | nothing permanent | 15.5 | 0.38 | 0.12 | 0.03 |
| Night | nothing permanent | 18 | 0.49 | 0.17 | 0.05 |
| Night | a quarter permanent | 18 | 0.08 | 0.02 | 0.01 |

Both forms trade the same two auctions, so the cost per dollar is the same. Night and day breaks even near 1 bp on decile
weights (+9.8% a year at 0.5 bp, -0.3% at 1 bp) and lower on rank weights (not recomputed), so it can also pay at about
$1k an order. Under the rules in force (half-spread charge, E17 with a lasting tilt) the idea fails. With a cost
amendment and a second statistic its power is undetermined: it turns on how Sharpe scales with breadth.

## Auction fills are costed with the wrong model (not ready to file)

Ledger 2026-12-19a charges a market-on-open book the quoted half-spread of 09:30 to 10:00. An order filled at the
official auction print does not cross that spread. The design (9.2) lists opening auction slippage as the fill cost of
daily books, lists impact `k * sigma_daily * sqrt(Q / ADV)` as a separate term, and leaves impact to the capital tier.

**The replacement is measured, and it is not much cheaper for Nasdaq names** (todo 855). Goyal, Jegadeesh and Wu
(December 2025) estimate opening-auction impact on US data, 2012 to 2021, as `lambda * sqrt(Q / ADV)` and find opening
auctions illiquid. At $25k an order, their Small-stock coefficient plus two standard errors, and assumed ADV of $35M,
$70M, $160M and $600M, the four-bucket mean is about 3.8 bp for NYSE names and 21 bp for Nasdaq names, against an open
half-spread of 17.4 bp at the median name and 32.7 bp at p75. An equal venue mix is about 12.5 bp. An earlier figure here
(3.2 bp, from daily volatility and coefficient 1) understated it.

Cost as % a year on the [slower 442 draft](../plans/archive/2026-12-25-442-slower-book-prereg-draft.md)'s arithmetic, $1 long and
$1 short, before fees and the stored-open error; its gross at a just-selected Sharpe is about 6.2:

| Persistence | Half-spread p50 / p75 | Auction impact, equal mix | NYSE names only |
|---|---|---|---|
| 0.80 | 22.8 / 42.9 | 16.4 | 5.0 |
| 0.95 | 11.4 / 21.4 | 8.2 | 2.5 |
| 0.99 | 5.3 / 9.9 | 3.8 | 1.2 |

These use the Small-stock coefficients. While a name's size cannot be dated, the Micro coefficients apply (about 19 bp
for an equal mix, 6 bp NYSE only), which is no cheaper than the median half-spread. So a replacement does not by itself make 442 promotable at the open: at persistence 0.95 it stays above the gross, at
0.99 it moves from failing at p75 to passing. The conditions for replacing the half-spread (order size, coefficient,
a signed stored-open read, live auction fills) are drafted for the lead, with the recommendation to keep the half-spread and file nothing.

## 1. Night and day persistence

- **Claim:** names that rose overnight over the last 21 sessions keep rising overnight and falling by day (Lou, Polk and
  Skouras 2019).
- **Other side:** investors who trade mainly at the open pay those who trade later; harvesting it means trading the whole
  book twice a day.
- **Fixed:** signal is the mean of 21 overnight residual returns; +1 night leg (close to open), -1 day leg (open to close);
  common stock above $100M a day; one combined series.
- **Estimate:** Sharpe about 1.2 gross at half the published size. E17 subtracts each name's own past mean, so a permanent
  tilt is removed: in synthetic data 35% to 100% of the effect survives, and power runs from 1% to 85%.
- **Cost:** breaks even near 0.72 bp per dollar traded with rank weights (night only; 1.1 bp is the decile figure). Our
  auction cost is not measured.
- **Blockers:** the rule wants open-to-open targets, so close-to-open needs a ledger entry; new certificate. A missed
  split or unknown dividend lands wholly in the night leg.
- **Prior looks:** family F2 (2026-10-29, ruled not evidence); one-day open and gap features are 442 members.
- **Weaker relatives, as book members:** how often an up night is followed by a down day, over 21 sessions (Sharpe 0.3 to
  0.4).

## 2. Neighbour lead-lag

- **Claim:** news reaches similar companies at different speeds; the recent residual return of the 10 names that move most
  like a stock predicts its next 5 sessions.
- **Other side:** slow holders of the lagging name; attention is limited.
- **Fixed:** neighbours by 252-session correlation of market-residual returns; 5-session return skipping the latest day;
  sign +1.
- **Why it matters:** no 442 member reads another company's return.
- **Evidence so far:** survives the S1 residual step on planted synthetic data with no false signal under the null.
- **Estimate:** Sharpe 0.4, about 1% power alone, so a book member only. Turnover of the 5-session form is too high unless
  slowed.
- **Next:** rank overlap with the 199 members (inputs only, lead to rule first).

## 3. Residual lag curve

One ridge over a name's own residual return in blocks from 1 day to 12 months, shrunk to a declared shape. Sharpe 0.4;
highest null-size risk here and likely the most correlated with 442.

## 4. Trade at the close (a cheaper path, not new edge)

Enter at the next session's closing auction instead of the open. The close's half-spread is roughly 18 to 44% of the
open's. Changes the executable-return rule (ledger entry) and needs a certificate. Cheapest test: closing spreads from the
held quote files.

Close spreads are already measured (ledger 2026-12-19a) and every held quote file is from 2026, after `oos_start`, so no
quote-file test is run. The 442 variant that would use the close is
[parked](../plans/archive/2026-12-25-442-slower-book-prereg-draft.md): held as five overlapping cohorts it fails at the open
at the p75 spread for persistence up to 0.99, and power is below 0.5.

## 5. Small precedent (nearest-neighbour) term

Refined 2026-12-26 in the [precedent design](../research/intel-precedent-engine.md), which holds the pinned settings, the
synthetic evidence and the kill test. As a forecast it fails power (Sharpe guess 0.2) and cost. Its uses that read no
outcome, a "nothing like this seen" monitor and a lookup of similar dates, go ahead of it.

## Second search (2026-12-26)

Two research agents, one for effects testable alone and one for members unlike the daily blend (todo 442), from data held
but unused. **None qualifies.** No return, IC, selection or book result was computed, and no look taken. No kill review ran,
since neither claims a pass. Figures are published or assumed, not verified here.

**Bar:** even odds need a Sharpe of 0.95 over 18 tested years (1.03 over 15.5). A book of members at 0.4 needs 8 at pairwise
correlation 0.05 and 12 at 0.10; at 0.20 no number is enough.

| Candidate | Outcome |
|---|---|
| Closed-market country ETFs reverse overnight (Asia and Europe funds, close-to-close) | Best near miss: our guess 0.8 to 1.2 gross, power 0.26 to 0.85; break-even about 2.0 bp (1.3 to 3.0, assumed volatility) against 2.4 bp on five liquid Asia funds; needs a close-to-close target. Published: Pagonidis 2013; Pandey and Joshi 2023 (arXiv 2306.12434, a student report) |
| Change in closing-auction share of volume (day file less minute file) | Halved gross about 2.1% a year against 5.4% cost; 2020 draft only |
| Discordant semibeta from 5m bars | Halved Sharpe 0.30; can pay cost on assumed turnover (Bollerslev and others, 2019 draft) |
| SPY last half hour; SPY trend outside a noise band | Power 0.04 and 0.12 |
| Time the orders a book already has in the last half hour | About 4 to 8 bp a year at turnover 12; revisit once a book exists |

The full reports are in the lead's local logs (`hq-ideas-standalone-1226.md`, `hq-ideas-members-1226.md`).

**Disclosures for a later preregistration:** a search snippet showed Sharpe ratios from a 2013 to 2026 test of the country-ETF
range signal, which includes months after `oos_start` (not opened or used; it points to a weaker effect). One agent printed
a tape manifest line for 2025-12-24, the boundary day (row and name counts only). The agents also saw recorded results in
repo documents, among them `retail_immediacy_provision` (SPY, QQQ, IWM last-bar momentum) and `cross_sectional_relative_value`
(names include EWT, EWY, FXI, INDA), both overlapping the ETF ideas, and the 1d selection counts.

## The queue against the daily blend (2026-12-26)

Which older ideas the daily blend (todo 442) already uses. Matched by member name and definition
(`tests/unit/research/fixtures/member_memory_199.json`), not by measured correlation. No look, no real return.

| Group | Queue ideas |
|---|---|
| Inputs already in the blend, in this or a close form | corpus features through a combiner; low risk (H-B); 52-week high (F9); volume and order flow (F10) and volume shock; short-term reversal (F4, short lags); one-day overnight and gap parts of F2; range percentile; microstructure spread proxies; named levels and zones; momentum acceleration; daily return skew; cross-sectional ranks |
| Price only, not in the blend, screened and short of power or cost | residual momentum; same-month seasonality; dividend month; residual lag curve; daytime-reversal frequency; discordant semibeta; auction share; night persistence; neighbour lead-lag; end-of-day reversal; stock-bond rebalancing; leveraged hedging; month-end cash; closing-auction reversal; closed-market ETFs |
| Price only, not in the blend, never power screened | auction-to-auction hold and timing grid (intraday, drafted); cross-timeframe family and divergence; 5m realized skew; ETF and group lead-lag (F3); period-end marking and flows (F5, F6); options expiry (F8); time-series momentum across assets; industry momentum; immediacy in less liquid ETFs; Treasury auction cycle; 1d volume profile; change in HMM probability; extended hours; spread pairs; leveraged pair decay (ten rows screened 2026-12-27, [below](#retest-screens-2026-12-27)) |
| Waits on data that can be dated, or filings (later, per the owner) | short interest (parked on null size); earnings premium and drift; news; fundamentals; 10-K text and late filings; insiders; 13F; biotech; sentiment; sector and theme exposure (classification starts 2026-09-25, so no history to test) |
| Not a signal | regime states, combiners, construction rules, platform items |

**A second blend does not pass.** The uncovered ideas with a usable published size are five: residual momentum (0.45),
seasonality (0.40, or 0.68 on one agent's reading), daytime reversal (0.35), dividend month (0.35), semibeta (0.30).
With ideal weights the best case (0.68, zero correlation, 17 years) has power 0.53; at correlation 0.05 it is 0.41, over 13
years 0.24, and with the lower seasonality figure 0.19. Fitted weights do worse.

**Wider universe:** the published sizes already assume a broad universe, so more names bring us toward them, not past them.
It helps the daily blend most. It does not rescue an idea that fails on cost: the added names are dearer to trade.

## What would change the odds most

A longer daily history with dead names (30 years lowers the Sharpe needed from 1.03 to 0.74; needs a paid source, owner
decision), or members of 0.6 in place of 0.4.

## Retest screens (2026-12-27)

Analytic screens of the ten queue rows marked for a fresh test. No return, IC, selection or book result was computed, no
look taken, no kill review. Power is `book_power_screen.power` at z 4.04 (about 1,900 looks; each family's own 2 to 6
declared looks do not move it) for one series at half the published gross Sharpe, over 15.5 tested years (18 where
shown). Even odds need a Sharpe of 1.03 (0.95 over 18). Published figures come from search results or the paper's text
and are not checked against the final published versions; member strengths marked "judged" are not from any paper.

| Rank | Row | Effect used | Power | Cost | What stops it |
|---|---|---|---|---|---|
| 1 | Equity stat arb, PCA residuals | Avellaneda and Lee: 1.44 net 1997-2007, 0.9 in 2003-2007, at 5 bp a trade, fills at the signal's close; gross derived below | 0.05 to 0.80; 0.05 to 0.42 on 2003-2007 | depends on execution, spread and name floor (below) | close execution is not ruled; overlap with the blend |
| 2 | F2 overnight versus intraday | night and day persistence, table above | night and day: 0.02 to 0.85; 0.75 at 15.5 years with nothing permanent and no breadth loss | fails the half-spread | cost rule, stored-open price error, close-to-open target; a second statistic if a tilt is permanent |
| 3 | Time-series momentum | Hurst, Ooi and Pedersen: 1.17 gross over 67 markets (from a search summary) | 0.04 (0.09 over 20 years), an upper bound for our ETFs | low turnover, not computed | power; does not fit the residual target, construction unbuilt |
| 4 | H-C seasonality | 0.40, or 0.68 on one agent's reading (judged) | 0.01 to 0.09, upper bound: seasonality sets have about 9 tested years | not computed here | power; already screened |
| 5 | F10 volume and order flow | 0.30 (judged) | below 0.01 | not computed | power; inputs already in the blend |
| 6 | F9 52-week high | 0.20 (judged) | below 0.01 | not computed | power; input already in the blend |
| - | Spread and pair reversion | Gatev and others report up to about 12% a year on top pairs, 1962 to 1997, later work a decline; no Sharpe checked | not computed, needs about 1.0 | not computed | no usable size; construction unbuilt |
| - | Cross-timeframe family | no published size known, not searched | not computed; a published size would need about 2.06 | not computed | no size; at 1d `ctf_momentum` is a same-timeframe oscillator |
| - | Cross-timeframe divergence | as above | not computed | not computed | no size; kernel unbuilt |
| - | Volume-price and dominance | as above | not computed | not computed | no size |

**Tested span, corrected 2026-12-27.** Daily bars run from 2003-09, 22.3 years to `oos_start`. A tested span is that
less one warmup year less the signal's memory L. 15.5 years is the daily blend's span at its declared memory (L 1,427);
a single short-memory signal gets about 20, where even odds need 0.90, not 1.03. Holding 25 years would need data from
before 2003, which we do not have. Each card states its own span. At 20 years: stat arb 0.46 to 0.94 on 1997-2007 gross
and 0.09 to 0.63 on 2003-2007 (the best row's ceiling rises above 0.5 on the recent period too); night and day (nothing
permanent, no breadth loss) 0.91; time-series momentum 0.08. Seasonality keeps about 15.5 (1,403 sessions of history),
so the 9 years quoted above belongs to the fitted price-only sets, not to it alone. Ranking and cost verdicts stand.

**Stat arb derivation.** The test statistic charges no cost, so power needs a gross Sharpe. Gross = net + (252 x traded
per day x 5 bp) / annual volatility. The paper states neither turnover nor gross: traded per day per $1 long and $1
short is assumed 0.25 to 0.5 and volatility 6% to 10%. A book held for the median reversion time of 7.5 days trades
about 0.53 a day, so 0.5 is near the centre rather than the top; faster trading raises both derived gross and cost.

| Period | Derived gross | Half | Gross return at half, % a year | Power 15.5 / 18 years |
|---|---|---|---|---|
| 1997-2007 | 1.75 to 2.49 | 0.88 to 1.25 | 5.9 to 10.3 | 0.28 to 0.80 / 0.37 to 0.89 |
| 2003-2007 | 1.22 to 1.95 | 0.61 to 0.98 | 4.3 to 7.7 | 0.05 to 0.42 / 0.07 to 0.54 |

Cost in % a year at 0.25 / 0.5 traded a day (`book_turnover_screen` arithmetic), to set against the gross return at the
same turnover. "Above $25M" is the mean of the four buckets; "above $250M" is the top bucket.

| Fill and spread | Above $25M | Above $250M | 2003-2007 result |
|---|---|---|---|
| Open, median | 11.0 / 21.9 | 4.8 / 9.6 | above $25M fails; above $250M net -3.7 to +1.3 |
| Open, p75 | 20.6 / 41.2 | 8.6 / 17.1 | fails |
| Close, median | 2.3 / 4.6 | 1.2 / 2.3 | pays |
| Close, p75 | 4.3 / 8.6 | 2.1 / 4.1 | above $25M net -2.7 to +1.8; above $250M pays |

Gross return at half on 2003-2007 is 4.3 to 6.1% at 0.25 a day and 5.9 to 7.7% at 0.5. Restricting to names above $250M
costs breadth, which these power figures leave out (name counts are in the night persistence section). The paper fills
at the close that makes the signal; our rule fills at the next open, and what one session's delay costs is not measured.

**Verdict.** No row is shown to clear both power and cost. Stat arb ranks first because it is the only row that fits the
residual target and reaches power 0.5 under some assumption. F2 needs a close-to-open target, has an open stored-open
price problem and fails the registered half-spread, and
time-series momentum cannot reach 0.5 even as an upper bound. It is not ready for a card to be counted: the recent period
says power below 0.5, and short-term reversal members already sit in the blend. What would change the odds: close
execution (todo 847: ruled only if 442 is selected), longer history, or members near 0.6. The next no-look step is rank
overlap of a residual reversion score with the 199 blend members (inputs only, lead to rule first).

Sources: [Avellaneda and Lee](https://math.nyu.edu/~avellane/AvellanedaLeeStatArb071008.pdf),
[Gatev and others](https://nber.org/papers/w7032),
[time-series momentum](https://papers.ssrn.com/abstract=2089463),
[Hurst, Ooi and Pedersen](https://fairmodel.econ.yale.edu/ec439/hurst.pdf).

## Tape checks (2027-01-01)

Inputs only, from the trade summaries of the 32 days with a passed check, 2004 to 2020, names above $25M that day. The days are those
ledger 2027-01-01a picked for its quote disclosure; trade summaries are outside that entry. A registration that uses the stored open or
retail flow lists these checks under `informed_by`. No
return, IC or book result was computed and no look taken. Scripts: the lead's local `logs/lead/hq-0101/`.

**Stored open against the listing venue's print.** Share of names within 0.5 bp, rows over 100 bp set aside. Nasdaq names use the
official open (code 16), NYSE names the opening trade (code 17), since the NYSE official open appears only from the 2019-11-19 day.

| Years | Nasdaq names | NYSE names |
|---|---|---|
| 2004 to 2007-02 | 0.43 to 0.87 | too few prints (at most 14 names) |
| 2007-11 to 2009 | 0.64 to 0.85 | 0.06 to 0.31 (18 to 459 names) |
| 2010 to 2012 | 0.83 to 0.95 | 0.11 to 0.64 |
| 2013 to 2016 | 0.88 to 0.93 | 0.46 to 0.77 |
| 2017 to 2020 | 0.86 to 0.95 | 0.70 to 0.89 |

- Set aside on the NYSE rows from 2007-11 to 2012: 0 to 59 names a day, at most 14% of a day's names with a print except 23% on 2007-11-28 and 24% on
  2009-03-23; counting them as misses lowers a share by at most 0.03.
- On an NYSE name the 90th percentile gap is 17 to 86 bp on the days from 2009 to 2012, against the 2.9 to 4.5 bp a night that night
  persistence seeks.
- For Nasdaq names the signed gap hardly repeats between two days of one year (correlation -0.05 to 0.13). The same test has not been
  run for NYSE names before 2019.
- So daytime-reversal frequency fails qualification as a member, and a 2025 check of the stored open would not carry back, which
  closes that route for night persistence. Official opens for every session would reopen both; the trade files hold them, for
  Nasdaq names from 2004-12-31 on the days read.
- Open-to-open targets carry the same gap as noise on NYSE names. Its size against the target was not measured.

**Candidate 1, the residual members book: parked at power on published evidence.** Gross figures read in the papers' own text:

| Member | Source | Gross annual Sharpe |
|---|---|---|
| Residual reversal, above NYSE median size | Blitz, Huij, Lansdorp and Verbeek, Table 2 | 0.71 in 2000 to 2008, 0.81 in 1990 to 2008 |
| Residual reversal within industries | same, Table 7, Panel B (0.87% a month, t 4.48) | 1.03 in 1990 to 2008 |
| Residual reversal, 500 largest | same, Table 3 (0.79% a month, t 3.29) | 0.75 in 1990 to 2008, from t |
| Residual reversion, 15 factors | Avellaneda and Lee, abstract | 0.9 in 2003 to 2007, net of 5 bp a trade, filled at the signal's own close |
| Residual reversion, sector funds, volume time | same, abstract | 1.51 in 2003 to 2007, net |
| Residual momentum, large caps | Blitz, Huij and Martens, section 5.2 | 0.60 in 1926 to 2009 |
| Residual momentum, all | same, Table 3 (4.65% a year, t 1.18) | not stated; that t uses volatility over 80 years, so 0.37 is a 2000s return over full-sample volatility |

Power at half effect over 19 years, z 4.04: 0.006 to 0.019 for reversal at 0.71 to 0.81, 0.014 to 0.042 with momentum at 0.60 and
member correlation 0 to 0.2. The best long-sample row, 1.03, gives 0.04 alone and 0.06 with momentum; the best row of all, 1.51 over
five years, 0.23. The bar is 0.5, a half-effect Sharpe of 0.93. The draft's 0.36 to 0.42 took reversal at 1.22 to 1.95 gross.
No paper read states that for its source, the 15-factor form in 2003 to 2007 (Blitz and others print 1.28, and 1.99 within industries,
over 1929 to 2008): the draft added cost back to Avellaneda and Lee's net figure at an assumed turnover and volatility. Blitz and others
hold monthly decile books and ours holds 5 sessions, so this does not show that a faster form earns nothing. It reopens on a sourced
gross Sharpe at a horizon near ours, or a lower bar.

**Retail order imbalance: stops at power.** Boehmer, Jones, Zhang and Zhang (2021) report about 10 bp a week, 2010 to 2015. Ardia,
Aymard and Cenesizoglu (arXiv 2403.17095, Table 6, read through a summary, not checked line by line) give weekly alphas by size.
Sharpe is t over the square root of 6 years.

| Names | Sharpe 2010-15 / 2016-21 | Power at half the mean of the two, 4 / 9 / 18 years |
|---|---|---|
| All | 1.13 / -0.20 | 0.00 / 0.00 / 0.00 |
| Medium | 2.28 / 0.66 | 0.01 / 0.03 / 0.18 |
| Big | 0.62 / -0.37 | 0.00 / 0.00 / 0.00 |

Medium names on 2010 to 2015 alone reach 0.79 over 18 years, a figure the later years contradict. Cost: half the pooled medium effect is
3.1% a year gross, against 4.6% at the median mid-session spread if only 30% of each leg is replaced a week (turnover assumed).
These are trade summaries of recipe 2, which count a corrected trade from the wrong record, so the coverage is provisional until
recipe 3; the stop rests on the published figures. The flag covers almost every name from late 2006, so the longest span is about 18 years, if every session were summarised.

**What the tape can support.** At z 4.04 a signal needs a half-effect Sharpe of about 2.0 over 4 tested years, 1.35 over 9 and 0.95
over 18. Recent years alone cannot carry a counted test of any published size listed here; length of history decides it.

## Literature checks (2027-01-01)

Published figures only; no data of ours, no look. Power at z 4.04. The bar is 0.5 at half effect.

| Idea | Best figure found | Power at half effect | Result |
|---|---|---|---|
| Pair and spread reversion | Distance pairs, 1962 to 2014: monthly Sharpe 0.75 before cost, 0.35 after (Rad, Low and Faff 2016, Table 3), so 2.60 and 1.21 a year | 0.95 on the full-sample gross figure; 0.05 if the return first falls to its 1989 to 2002 level | parked |
| Cross-timeframe family | Trend factor, monthly Sharpe 0.47 (Han, Zhou and Zhu 2016), 1.63 a year, from search summaries; the paper could not be opened | 0.22 over 16 years | parked |
| Cross-timeframe divergence | None for an intraday read against a daily one over the next days | not computable | parked |

- **Pairs pass only if the early decades still hold.** The paper says profits fall over time; its later-period figures are in a chart and were not read.
  Returns of 0.86% a month for 1962 to 1988 and 0.37% for 1989 to 2002 are Do and Faff's, from a search summary. The 0.05 assumes unchanged volatility.
- **Later years, net of cost:** on NYSE names in 2009 to 2020 the base rules give yearly Sharpes of -1.6 (distance) and -0.64 (cointegration) (arXiv 2010.01157,
  Table 2). That paper is net of 26 to 35 bp one way, more than we assume, and gives no gross figure.
- **Nearest to divergence:** Lou, Polk and Skouras find overnight and intraday returns continue within their own period and reverse across, over months.
  That is the night persistence idea, already listed.
- **Reopens:** pairs, on a gross Sharpe for years after 2003; the cross-timeframe family, on the paper's own large-stock figures after 2000; divergence, on any published size.
- **Parked here is not ruled out.** A missing published figure is no evidence against an idea. All three stay on the owner's retest list
  (2026-12-26), which opens once the data and the process are settled, with or without a published size.

## What the price ideas add up to (2027-01-01)

Published figures only; no data of ours, no look. The 72 price and time ideas of the [queue](2026-12-04-post-sweep-hypothesis-queue.md) each carry a
"Published size" in their row. Figures marked as a search summary were not read in the paper. "Joint set"
at the end of a row says whether it joined, failed its cost, or why it was left out, so it need not be screened again from the start.

**Joined, they reach a yearly Sharpe of about 0.7 before cost, fair range 0.6 to 1.0, against the 1.3 a daily book needs for even odds on past data.**
Published price ideas do not carry a daily book alone.

| Assumed strength | Correlation in a group, between groups | Before cost | After cost |
|---|---|---|---|
| As printed | 0.3, 0 | 1.82 | 1.55 |
| Halved, the one that counts | 0.5, 0.05 | 0.71 | 0.52 |
| A quarter | 0.7, 0.15 | 0.28 | 0.19 |

- **Who joins:** ideas with a published size that was read, on large stocks or value-weighted, that still pay their cost after halving. All-stock figures
  enter at half. 17 join, 8 fail their cost, and 47 trade inside the day, are one market series or single events, lack data, or have no published size.
- **Strongest group:** reversal and residuals, 0.53. Risk and skew 0.37, calendar 0.27, lead-lag 0.24, momentum 0.23, volume 0.21.
- **Choices that move it:** the several-length trend factor added, 0.90; the strongest published row for each idea, 0.81; both with the 52-week high, 0.98.
  Best weights instead of equal risk give 0.92. No halved set at these correlations reaches 1.3; the highest built is 1.24, with best weights and every favourable choice.
- **Not done:** correlations are assumed, not measured, and the years we can test were not counted idea by idea.
- **Cost:** 2.63 bp a half-spread on names above $25M, 90% replaced a month where no paper says; no impact or borrow.
- **Not a verdict on our versions.** It adds up published sizes. Nothing is closed, and every row stays open to a test.

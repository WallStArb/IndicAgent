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

## Night persistence: dropped on power (2026-12-26)

Only the night leg can pay its cost, and only in names above $250M a day. That form does not reach even odds of
selection, so no further work runs on it. No return was read and no look taken.

- **Published size:** night leg alone, halved, Sharpe 0.95 (Lou, Polk and Skouras, value-weighted deciles over thousands
  of names). The 1.2 above is night and day together, which costs more to trade than it earns at 1 bp.
- **Breadth:** common stock members above $250M a day were 24% to 47% of those above $100M (2005 to 2025, monthly
  `universe_membership` counts), 39 names in 2005 and 355 in 2025.
- **Power** (`book_power_screen.power`, z 4.04 at 1,898 looks):

| Tested years | Nothing permanent, no breadth loss | Nothing permanent, square-root loss | A quarter permanent, no breadth loss | A quarter permanent, square-root loss |
|---|---|---|---|---|
| 18 | 0.49 | 0.05 | 0.08 | 0.01 |
| 20 | 0.58 | 0.06 | 0.10 | 0.01 |

"A quarter permanent" keeps 65% of the Sharpe after E17. The square-root column assumes Sharpe scales with the square
root of the name count, the mean ratio being 0.35; correlated residuals soften that, and at a fourth-root loss the best
cell is 0.22. A second statistic without the subtraction has the first two columns, so it does not rescue the idea
either.

So the stored-open check (`wip/head-quant-open-check`) is not worth a heavy slot and is not run, the second statistic is
not designed for this idea, and todo 855 does not need an amendment for it. It reopens with a cost rule under which the
night and day form, or names below $250M a day, pay their way, or with materially more breadth.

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

Fitted to what the ridge leaves over, on at most five declared inputs, one look. In synthetic data neighbours beat the
ridge only on interactions, and the gain fades by 20 inputs. Sharpe 0.2; ranked last. No vector database is needed for the
counted test; pgvector is installed for live lookup.

## What would change the odds most

A longer daily history with dead names (30 years lowers the Sharpe needed from 1.03 to 0.74; needs a paid source, owner
decision), or members of 0.6 in place of 0.4.

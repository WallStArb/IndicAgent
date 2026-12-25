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

## 1. Night and day persistence

- **Claim:** names that rose overnight over the last 21 sessions keep rising overnight and falling by day (Lou, Polk and
  Skouras 2019).
- **Other side:** investors who trade mainly at the open pay those who trade later; harvesting it means trading the whole
  book twice a day.
- **Fixed:** signal is the mean of 21 overnight residual returns; +1 night leg (close to open), -1 day leg (open to close);
  common stock above $100M a day; one combined series.
- **Estimate:** Sharpe about 1.2 gross at half the published size. E17 subtracts each name's own past mean, so a permanent
  tilt is removed: in synthetic data 35% to 100% of the effect survives, and power runs from 1% to 85%.
- **Cost:** breaks even near 1.1 bp per dollar traded (night only). Our auction cost is not measured.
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
[parked](../plans/2026-12-25-442-slower-book-prereg-draft.md): held as five overlapping cohorts it fails at the open
at the p75 spread for persistence up to 0.99, and power is below 0.5.

## 5. Small precedent (nearest-neighbour) term

Fitted to what the ridge leaves over, on at most five declared inputs, one look. In synthetic data neighbours beat the
ridge only on interactions, and the gain fades by 20 inputs. Sharpe 0.2; ranked last. No vector database is needed for the
counted test; pgvector is installed for live lookup.

## What would change the odds most

A longer daily history with dead names (30 years lowers the Sharpe needed from 1.03 to 0.74; needs a paid source, owner
decision), or members of 0.6 in place of 0.4.

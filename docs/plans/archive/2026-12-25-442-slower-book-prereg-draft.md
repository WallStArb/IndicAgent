# Slower, tradeable variant of the combined-feature book (todo 847)

Status: PARKED 2026-12-25. Nothing is filed, counted or built. No real result was read for this draft; the lane's
earlier reads are in ledger 2026-12-25e. Written before the 442 read so that the choices below are not fitted to it.

## Claim

The 442 forecast, in liquid names and traded at the close, earns more than it costs. 442 as registered is gross, trades
at the open and covers the full membership.

## The traded form of 442

The statistic scores each session's weights against the full five-session forward return (`timing.py`), so the book
that matches it holds five overlapping fifths: each session it holds the mean of the last five target books. That
already slows trading. No kappa term is added: it would smooth twice, and the confirmed book must be the tested one.

## Fixed now

| Choice | Value | Why |
|---|---|---|
| Members, combiner, signs, refit, horizon 5, target residual step, construction | As 442 | One variant, not a search |
| Holding | Five overlapping cohorts, kappa unset | The traded form of the statistic |
| Universe | Point-in-time `book_eligible` ($25M enter, $12.5M exit, 60-session median dollar volume) | The promoted read (ledger 2026-12-19a); today's `tier_5m` rule until the rebuild lowers that tier |
| Execution | Closing auction of the next session, `ln(close[T+6] / close[T+1])` | Cheaper than the open by about five times (table below) |

The signal uses data through session T and trades at the close of T+1, so there is no lookahead. It gives up session
T+1's move, which a forecast led by one-day reversal would feel.

## Cost arithmetic

`scripts/research/book_turnover_screen.py`: synthetic scores with day-to-day correlation rho, five cohorts, $1 long and
$1 short. Half-spreads are the unweighted mean of the four buckets above $25M in the ledger 2026-12-19a calibration: open
17.4 bp at the median name and 32.7 bp at p75, close 3.6 and 6.8 bp. The open and close p75 figures are assumed bands.
Promotion reads a conservative quantile (design 7.3.3), so p75 is shown.

| rho | Traded per session | Open p50, % a year | Open p75 | Close p50 | Close p75 |
|---|---|---|---|---|---|
| 0.80 | 0.52 | 23.0 | 43.1 | 4.8 | 9.0 |
| 0.95 | 0.26 | 11.3 | 21.3 | 2.4 | 4.4 |
| 0.99 | 0.12 | 5.1 | 9.5 | 1.1 | 2.0 |

Cost and return are on the same base, $1 long and $1 short. A gross Sharpe of 0.6 to 0.8 at an assumed 6% book
volatility is 3.6 to 4.8% a year. A selected book would show an observed Sharpe near 1.03, about 6.2% a year, before the
shrinkage promotion applies (ledger 2026-12-23b). Volatility and rho are unmeasured.

- At the open the book fails at the p75 spread for every rho up to 0.99, even at 6.2% gross. At the median spread it
  needs rho near 0.99.
- At the close and rho 0.95, 3.6 to 4.8% gross nets +1.2 to +2.4% at the median spread and -0.8 to +0.4% at p75; 6.2%
  gross nets about +3.8 and +1.8%. At rho 0.8 only the 6.2% case stays positive, and only at the median.

On the same arithmetic, 442 as registered (open, wider names) is hard to promote even if selected, unless its forecast
changes very slowly. This covers five cohorts with no further slowing, and is no reason to stop the 442 run or read.

## Power

The promoted construction must itself be in the selection set (design 7.3.3). At about t 4.04 over 15.5 years, power is
0.19 at Sharpe 0.8 and 0.05 at 0.6 (analytic, no E17 loss). That is below 0.5, so it is parked.

## Looks

One series on vintage_1, one more counted attempt. `informed_by`: the 442 book and its read, the 1,896 counted 1d
attempts on the same member recipes, this screen, and ledger 2026-12-25e (this variant trades the closing auction).

## Revival and abandonment

Revive only if 442 is selected. Then, in order:

1. Rule on close execution, a change to the executable-return rule in `.claude/rules/research.md`, with a ledger entry;
   and rule that five cohorts with kappa unset satisfy unified design 4.4 and 9.1, which run the candidate with its
   costed kappa (or derive one).
2. Build the daily close-to-close target with its residual step and total-return handling (`panel.forward_returns` has
   only open entry and exit).
3. Let a daily panel use the tradeable universe (`spec.py` refuses a tier universe on a daily panel today).
4. Get a certificate that covers the new target and universe, a power check with the real statistic, a rehearsal, the
   ledger entry, one run.

If close execution is refused or 442 is not selected, the variant is dropped, not re-run at the open. The forward span
follows design 7.3.4 and ledger 2026-12-23b.

## Not checked

Auction price impact and the closing auction's own cost (the 15:30 to 16:00 quoted spread stands in), borrow cost and
whether shorting is allowed, spreads over time (three quote days in 2026 applied to 15.5 years), book volatility, the forecast's persistence, fewer names in early years (about 1,000 above
$25M in 2008).

# Known strategies: is it the test or the construction? (2026-12-27)

**Status:** review, not a registration or a ruling. Four Opus research agents (test design, published practice,
construction path, attack review); no return, IC, selection or book result was computed and no look taken. One agent read
closes, instrument types, membership and dividends before 2025-12-24 to measure volatilities and betas. Full reports are
in the lead's local `logs/lead/method-review-1227/`.

## Answer

Partly the test, mostly weak effects, short history and construction.

- One pre-stated test needs an annual Sharpe of about 0.42 for even odds over 15.5 years; after 1,896 counted looks, about
  1.03. Published effects are planned at half their size.
- The statistic subtracts each name's older mean, so permanent tilts keep none of their Sharpe and low-risk and
  value-like premia lose most. Signals lasting up to a year keep 0.94 or more (synthetic).
- Confirmation binds harder than selection: under the three-year forward rule a book needs a screen Sharpe near 2.9
  (true 1.44). A plausible book (0.4 to 1.0) cannot be promoted, so loosening the selection bar alone promotes nothing.
- No member list held today is shown to clear both power and cost.

## The first counted book (442): raised to the lead, not yet ruled

Checked in code by the attack review; dollar shares are on a random ranking, not the book's weights.

- No real volatility floor (`portfolio.py:239` rejects only sd at or below 1e-12; weight is centred rank over residual
  volatility, `portfolio.py:296-304`) and no instrument-type predicate in the spec.
- At 2025-12-22 ETFs are 34% of names and 86% of dollars; near-cash and short-bond funds 47%.
- A book with Sharpe 1 then earns about 0.09% a year per $1 gross, against about 0.32% cost at 1 bp.
- About half of 2025 dollars sit in names the statistic does not yet score.
- Weights are dollar neutral only, while the test scores residual returns; random-rank volatility on total returns is 2.7
  times residual volatility in 2025.
- The null battery gives every name the same noise sd, so size at this volatility mix is not certified.
- Inference, unchecked: the residual keeps drift, so a T-bill fund's yield (0 to 5% over the span) counts as residual
  return; a fitted book could earn interest or ex-dividend drops and the statistic would read it.

Proposed check, no look: a synthetic cell with the measured volatility spread and a near-cash group with a slowly changing
yield and monthly distributions.

## How known strategies are refined

From published work (search and paper excerpts, figures not checked against final versions): net many weak signals in one
book; use entry and exit bands or partial trading; rank on residual returns and hold the book market and sector neutral;
allow for borrow cost on shorts; fill fast signals at the closing auction. Volatility scaling is weak net of costs. Small
size removes price impact, not spread, borrow or decay.

## Rules for a second book (draft, to fix before 442 is read)

Written before the 442 read so that they are not chosen on its result. They are not blind to the 1,896 counted looks.

1. Members, signs and horizons copied from the source paper by rule; equal weights, no sign fitted on one year.
2. Common stocks and ADRs only; no ETFs or funds.
3. A volatility floor in the position rule, level fixed from inputs only.
4. Partial trading toward the target (kappa), fixed from turnover on synthetic or input data; not above what the
   certificate covers.
5. Final weights projected off the S1 market and group loadings.
6. Built only if the list passes the power screen (todo 847) and a cost screen at the p75 spread.

## Later, each the owner's decision (both loosen a gate)

- A rule for small, loss-limited capital on books labelled unconfirmed.
- One pooled book of published premia at its own added error (nominal 0.01, not blind); power 0.34 to 0.67 before cost.
- A second declared statistic without the own-mean step, for slow premia only.

## Reporting defects, to fix after the 442 read (its run imports the code)

- `annualized_sharpe` scales overlapping 5-session returns by sqrt(252), reading 1.0 to 2.24 times high
  (`timing.py:234`); `resolution_years` is then too short. The decision t is unaffected.
- `turnover_per_session` is always 2.0 under the rank rule.

## Not verified

Published figures against final papers; real signal persistence, member correlations and member Sharpes; the 442 shares
under real weights; spreads rest on three 2026 days and impact and borrow are not costed.

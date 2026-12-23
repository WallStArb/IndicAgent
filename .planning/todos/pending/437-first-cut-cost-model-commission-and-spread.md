---
status: pending
priority: P1
filed: 2026-09-26
source: adopted unified design (todo 436), sections 4.4, 7.3 and 9; E18
---

# First-cut cost model: sell-side fee plus quoted half-spread by dollar-volume bucket

## What

E18 makes promotion require positive net expectation, and kappa is derived from costs (design section 4.4). Alpaca charges
no commission (2026-10-09) and there is no Alpaca quote history in this model. The spread is the Massive quoted
half-spread measured by ledger 2026-12-19a.

## Built (2026-12-23)

- `src/intelligence/trading_cost.py`: pure, outside every pinned closure (tested). `trade_cost` takes dollar volume,
  notional, price, side, execution window, quantile, calibration and fee rates; no number has a default.
  `net_simple_returns` converts log returns per name before weighting and subtracts one-side cost per unit traded.
- `docs/research/trading-cost-calibration-2026-12-19.json`: p25, median and p75 per bucket (all day); open and close
  bands are assumed (all-day quartiles scaled by the window median ratio). Quantiles outside 0.25..0.75 are refused.
- `scripts/research/trading_cost_validation.py`: the comparison below.

## Validation (half-spread bp; quotes 2026, estimators 2025, no matched dates)

200 names per bucket (seed 437, membership 2025-09-30). Abdi-Ranaldo (AR): daily bars 2025-09-26..12-22. Roll: trades
09:30-09:45 on 2025-01-17, 01-21, 01-22, about 181 to 199 names per bucket. "neg" is the share of names whose estimate
is not positive (reported, never set to zero); medians are over the estimable names only, so they read high.

| Bucket | Quote all day | Quote open | AR median | AR neg | Roll median | Roll neg |
|---|---|---|---|---|---|---|
| under 2.5M | 16.3 | 25.7 | 23.8 | 18% | 10.8 | 2% |
| 2.5-5M | 13.7 | 23.1 | 25.7 | 29% | 13.3 | 2% |
| 5-10M | 13.2 | 26.5 | 31.9 | 37% | 12.3 | 1% |
| 10-15M | 11.0 | 22.1 | 36.5 | 33% | 11.8 | 1% |
| 15-25M | 10.4 | 24.9 | 38.7 | 39% | 11.0 | 0% |
| 25-50M | 8.9 | 20.9 | 35.7 | 33% | 10.6 | 1% |
| 50-100M | 8.7 | 24.2 | 31.9 | 37% | 8.1 | 0% |
| 100-250M | 6.4 | 16.8 | 29.6 | 43% | 6.2 | 0% |
| over 250M | 3.3 | 7.6 | 29.6 | 36% | 4.4 | 0% |

AR is rejected as a level or fallback: it does not fall as liquidity rises and is about nine times the quote above $250M.
Roll falls with liquidity and sits near the all-day quote, well under the open quote, so it does not support lowering the
open level. A missing calibration bucket is an error, not an estimator fallback.

## Open

- Fee rates (SEC per dollar sold, FINRA per share and cap) are not recorded in the repo; take them from the published
  schedules for the trade date before the first net expectation.
- When a caller exists, the quantile and fee rates become APR keys (or constants in a ledger entry if they gate
  promotion).
- Opening-auction slippage is not measured; the open quoted half-spread stands in for it.
- No stress-regime quote day. Borrow cost, impact, capacity and `instruments.live_tradeable` are not built (phase 188).
- Turnover cost per year is `2 x half-spread x T` (ledger 2026-12-19a, declaration 5); the book declares T.

## Done when

The function exists with tests and the estimator comparison is recorded (done); fee rates are entered and a family's net
expectation is computed by a caller under a declared shrinkage method (open).

## Shrunk gross figure for promotion (added 2026-12-23)

Ledger 2026-12-23b (items 2 and 5) replaces the selected in-sample mean in net expectation with a shrunk gross figure,
and declares no method or constants. A ledger entry declares them before any candidate's net expectation is computed;
no book is promoted without it. The figure is for the traded construction's own gross return series, is never above its
in-sample mean, and is used both to rank books and to test net expectation above zero.

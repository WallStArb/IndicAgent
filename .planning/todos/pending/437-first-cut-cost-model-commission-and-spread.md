---
objective: O1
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
09:30-09:45 on 2025-01-17, 01-21, 01-22, about 181 to 199 names per bucket. "all" is the root of the median signed
squared spread over every name, "pooled" the root of its mean ("n/e": not positive, so not estimable), "neg" the share of
names whose own estimate is not positive.

| Bucket | Quote all day | Quote open | AR all | AR pooled | AR neg | Roll all | Roll neg |
|---|---|---|---|---|---|---|---|
| under 2.5M | 16.3 | 25.7 | 19.4 | 31.9 | 18% | 10.6 | 2% |
| 2.5-5M | 13.7 | 23.1 | 18.6 | n/e | 29% | 12.8 | 2% |
| 5-10M | 13.2 | 26.5 | 8.8 | n/e | 37% | 12.2 | 1% |
| 10-15M | 11.0 | 22.1 | 21.4 | 33.7 | 32% | 11.7 | 1% |
| 15-25M | 10.4 | 24.9 | 13.8 | 28.5 | 38% | 11.0 | 0% |
| 25-50M | 8.9 | 20.9 | 22.2 | 40.0 | 33% | 10.2 | 1% |
| 50-100M | 8.7 | 24.2 | 15.6 | 32.1 | 36% | 8.1 | 0% |
| 100-250M | 6.4 | 16.8 | 11.7 | 4.5 | 43% | 6.2 | 0% |
| over 250M | 3.3 | 7.6 | 19.6 | 17.5 | 36% | 4.4 | 0% |

AR is rejected as a level or fallback: it has no liquidity gradient, the all-name median and the pooled value disagree by
up to a factor of about 2.6, 18 to 43% of names are not estimable, and above $250M it is several times the quote. A
missing calibration bucket is an error, not an estimator fallback.

Roll is a diagnostic, not a check of the open level. It falls with liquidity and sits near the all-day quote, well under
the open quote, but runs of same-side trades bias it down, no trade-condition or correction filter is applied (auction
and late prints are in), and its window is 09:30-09:45 against 09:30-10:00 for the quotes.

## Open

- Fee rates (SEC per dollar sold, FINRA per share and cap) are not recorded in the repo; take them from the published
  schedules for the trade date before the first net expectation.
- When a caller exists, the quantile and fee rates become APR keys (or constants in a ledger entry if they gate
  promotion).
- Opening-auction slippage is not measured; the open quoted half-spread stands in for it.
- No stress-regime quote day. Borrow cost, impact, capacity and `instruments.live_tradeable` are not built (phase 188).
- Turnover cost per year is `2 x half-spread x T` (ledger 2026-12-19a, declaration 5); the book declares T.
- A quartile the calibration file marks `band_assumed` is an assumed band and never a measurement: the cost model never
  quotes it as measured, and where a measured quartile is needed it is taken from the per-name quote files on the names
  the book trades, or reported as missing (lead ruling 2026-12-28). The measured stock and ADR name-weighted figures for
  the open, the mid-session window and the close are in `docs/plans/2026-12-27-442-universe-and-fill-proposal.md`.

## Done when

The function exists with tests and the estimator comparison is recorded (done); fee rates are entered and a family's net
expectation is computed by a caller under a declared shrinkage method (open).

## Shrunk gross figure for promotion (added 2026-12-23)

Ledger 2026-12-23b (items 2 and 5) replaces the selected in-sample mean in net expectation with a shrunk gross figure,
and declares no method or constants. A ledger entry declares them before any candidate's net expectation is computed;
no book is promoted without it. The figure is for the traded construction's own gross return series, is never above its
in-sample mean, and is used both to rank books and to test net expectation above zero.

## Owed before a promotion uses it (independent review 2026-12-23)

Both boxes are small and outside the pinned closures: do them now.

- [ ] Write the open and close p25/p75 rule (all-day band scaled by the median ratio) into the calibration JSON provenance.
- [ ] `net_simple_returns` refuses a negative `cost_bp` (still accepted, code read 2026-12-31).

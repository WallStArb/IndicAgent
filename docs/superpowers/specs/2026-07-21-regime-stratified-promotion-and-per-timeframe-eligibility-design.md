# Regime-stratified promotion gate and per-timeframe eligibility (todos 165, 164)

**Status:** closed. The ensemble trainer and promotion gate it changed are deleted.
**Condensed:** 2026-12-13 (todo 568); full text: `git show 76f865987:docs/superpowers/specs/2026-07-21-regime-stratified-promotion-and-per-timeframe-eligibility-design.md`

## Ideas worth keeping

- One fixed holdout start measures whatever regime the window happens to hold (the 2025-12-24 to 2026-07-07 window was a +8.82% SPY rally), so report a promotion result by regime.
- Eligibility minimums calibrated on 5m and 15m starve 1h by population count, not statistical power.

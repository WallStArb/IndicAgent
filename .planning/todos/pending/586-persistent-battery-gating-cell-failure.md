---
status: pending
objective: O1
priority: P1
filed: 2026-11-04
source: plan 184-05 battery report (184-05-BATTERY.md), 1,000 simulations per cell at 4,000 sessions
---

# Persistent-predictor E17 battery: gating cells exceed size

## What failed

Ten gating cells of `null_battery_persistent` exceed the upper 99% binomial bound at 0.05 (67) or 0.01 (18) in at least one arm. Nothing is reclassified; the cells stay gating.

| Certificate (route) | Failing gating cells |
|---|---|
| feature, 1d source, 1d book, no smoothing (bound 252) | f1d_tau60, f1d_tau200, f1d_static_tau200 |
| feature, 5m source, 1d book (bound 1,560) | f5m_tau200 |
| feature, 1d source, smoothing 21 | f1d_s21_tau5 |
| feature, 1d source, smoothing 63 | f1d_s63_tau5, f1d_s63_tau60 |
| feature, 1h source, smoothing 21 | f1h_s21_tau5 |
| rk_price_percentile window 126, 1d | rk_price_percentile_w126_1d |
| feature, 1d source, 1h book (bound 252) | book1h_f1d_tau200 |

Members needing any of these certificates stay refused (`PASSING_CERTIFICATES` in `null_battery_persistent.py`) until this is resolved.

## Observed pattern

Oversize grows with predictor persistence tau. In the book arm the sd of t is 0.9 to 1.0 at tau 1-20, 1.06 at tau 60 and 1.15 at tau 200 (1d source), and 1.12 to 1.18 for the 63-day smoother; the member arm (daily overlap statistic) stays near 1.0 and fails only at 5m tau 200 and on the hourly book. This is consistent with an HAC lag that does not scale with the persistence of the weights. Related: todo 547 (the horizon-tied lag amendment, which covers target overlap, not weight persistence). No fix is proposed here.

## Passing certificates

feature 1h and 15m sources (no smoothing), feature 1d with smoothing 5, rk_high_dist 126, rk_vwap_dev 20 on 1d and on 1h.

## Update 2026-11-04 (todo 588 part B)

The part B cell `f1d_s5_tau200` (feature, smoothing 5, 1d source, 1d book) fails in the book arm
(70 of 1,000 at 0.05 against a bound of 67; 23 at 0.01 against 18; sd of t 1.16). Smoothing 5 on a
1d source therefore leaves the passing list: it passed at tau 5 and 60 only because the unsmoothed
route fails at tau 60 and 200, and smoothing does not remove that persistence. The route stays
refused. The other twelve part B cells hold (184-05-BATTERY.md, Part B extension).

## Recovered work (2026-11-24)

Local branch `wip/586-persistence-statistic` (not pushed; based on an old main) holds the opt-in persistence-widened E17 standard error in new modules, its design note, the battery result and `scripts/research/e17_persistence_probe.py`. Rebase onto main before use; any edit under `src/intelligence/statistics/` needs `repro_frozen` bit-identical.

## Part of todo 669 (2026-11-24, lead ruling)

No separate fix is proposed here: the lag that scales with weight persistence is built under [todo 669](669-shared-horizon-5-1d-feature-route-in-the-runner.md) together with [todo 547](547-e17-hac-lag-for-overlapping-targets.md)'s horizon-tied lag. This todo closes when its ten gating cells hold under the fixed statistic.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-04, plan 184-05. Ten gating cells of the persistent-predictor E17 battery exceed size (long tau, 1d and 5m sources, 21 and 63 smoothing, the hourly book, rk_price_percentile 126); oversize grows with persistence, consistent with an HAC lag that does not scale with weight persistence (cf. 547). Members on those routes stay refused. Part of [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md): no separate fix.

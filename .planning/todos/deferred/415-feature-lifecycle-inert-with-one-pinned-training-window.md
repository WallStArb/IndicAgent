---
objective: O1
gate: "the walk-forward cadence yields a second training window"
priority: P2
filed: 2026-09-24
source: todo 407 closure (council review)
---

# The feature lifecycle acts on more than one window, with a power-aware change statistic

Absorbs 414.

## What it gets us

Feature governance that can demote and promote on evidence, and a regime-shift guard that separates "the signal
vanished" from "we cannot measure here".

## Order and gates

- A second training window must exist. Demotion needs `alpha.decay.demotion_min_consecutive` (2) failing windows and
  promotion `recovery_min_passes` (2) passing windows, but `alpha.validation.oos_start` pins one training window
  (2025-12-24 05:15 UTC), so `feature_lifecycle` records evidence and does not transition on one window. That is correct,
  not a bug.
- [584](../pending/584-corpus-rerun-fix-manifest.md) (from 571) plans a lifecycle run at two window ends, 2025-09-25 and
  2025-12-24, on the rebuilt corpus. Whether that counts as the second window is for the lead to decide.
- Trap: governance must never read the post-oos_start holdout, or it leaks into every later verdict.
- Regime-stratified IC is now general (`stratified_ic`, adopted 2026-11-13), so only the window count still holds this.

## Done when

The lifecycle acts on two windows with a power-aware statistic.

## Cadence

- [ ] Decide when and how training windows advance (for example yearly walk-forward) and how that interacts with the
      holdout. It was to be part of the Phase 179/180 walk-forward work. Related: 405 (trainer reads must pin a window).

Old text: `git show fe1ec86f3:.planning/todos/deferred/415-feature-lifecycle-inert-with-one-pinned-training-window.md`.

## From 414: replace the guard's fail fraction with a common-mode, power-normalized statistic

The guard asks "is this window a market dislocation, not per-feature decay?". Its input, the share of failing cells per
`(tf, regime_group)`, mostly measures statistical power: cross-asset slices have much wider confidence intervals
than equity, so binary pass or fail confounds no signal with no measurement. The level-based hold is gone (todo 407), so
a stratum holds only against its own calibrated history (8 earlier windows): correct, but inert for years. Measured
figures are in the old text.

- [ ] Preregister before a second training window exists: per (feature, stratum),
      `z = (IC_now - IC_prev) / sqrt(se_now^2 + se_prev^2)` with `se` from each cell's bootstrap CI. A dislocation is
      common-mode (median z across features in a stratum strongly negative); idiosyncratic decay moves single features
      with the median near 0.
- [ ] Calibrate the hold threshold against a preregistered null (feature-label permutation within stratum, or circular
      shift of the window pair). No rails or seeded bands; works from the second window on.
- [ ] The code lives in `feature_lifecycle`, not `ic_math`.
- [ ] Delete `ic_math.evaluate_guard_fraction` with its rail parameters and the `alpha.decay.guard_*` keys it replaces.
      It has no caller on main (`tools/vulture_whitelist.py` lists it as unused).

Thin regime by timeframe cells are the Phase 148 failure shape, so this does not restart by default.

Old text: `git show fe1ec86f3:.planning/todos/deferred/414-regime-shift-guard-common-mode-power-normalized-statistic.md`.

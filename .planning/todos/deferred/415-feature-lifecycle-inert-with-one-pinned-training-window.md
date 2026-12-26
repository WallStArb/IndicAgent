---
gate: "the walk-forward cadence yields a second training window"
priority: P2
filed: 2026-09-24
source: todo 407 closure (council review)
---

# The feature lifecycle cannot act while only one training window exists

Demotion needs alpha.decay.demotion_min_consecutive (2) failing windows and promotion needs
recovery_min_passes (2) passing windows, but alpha.validation.oos_start pins one training window
(2025-12-24 05:15 UTC). So feature_lifecycle records evidence and can never transition anything.
That is correct behaviour, not a bug. It means feature governance is a planning decision: when
and how training windows advance (for example yearly walk-forward), and how that interacts with
the holdout. Governance must never read the post-oos_start holdout, or it leaks into every later
verdict. Decide the cadence as part of the Phase 179/180 walk-forward work.
Related: 414 (guard statistic, needs >= 2 windows), 405 (trainer reads must pin a window).

## Triage 2026-09-26 (backlog review with the owner)

Deferred (per-feature regime stratification in ic_engine/lifecycle). Gate: reactivate if regime-stratified per-feature IC becomes part of a method in the research methods plan (todo 436). Thin regime x tf cells are the Phase 148 failure shape, so this does not restart by default.

## Status 2026-11-24 (deferred todo re-check)

Gate reworded. The old gate (regime-stratified per-feature IC becomes part of a method) is met in part: the unified design generalizes regime-stratified IC through `stratified_ic` (E21 amendment 2026-11-09, adopted 2026-11-13). Still deferred: `feature_lifecycle` runs on the one pinned training window and the guard statistic needs at least two windows, so reactivate when the walk-forward cadence (todo 415) yields a second window. Kept; the guard-fraction code (`ic_math.evaluate_guard_fraction`) is still live.

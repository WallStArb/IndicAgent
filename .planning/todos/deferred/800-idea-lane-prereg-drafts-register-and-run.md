---
objective: O1
status: deferred
gate: "the idea blockers below (todo 742, the state axis wiring, a ruling on the 547 hold)"
priority: P3
filed: 2026-12-18
source: idea lane 2026-12-18, opus design review
claimable: false
---

# Idea-lane preregistration drafts: register in order, then run

Deferred 2026-12-24: the idea blockers are deferred 742 (earnings events) and the unwired state axis (747), and the
2026-12-24 signal review advises against H-B and the earnings premium. Each draft is unapplied: nothing counted, no spec on disk, no return read.

| Draft | Declared looks (series) | Blocks |
|---|---|---|
| `docs/plans/2026-12-18-earnings-announcement-premium-prereg-draft.md` | 2 (1 member x 2 panels) | todo 742 (item 2.02 parser, `earnings_events` table, window kernel); EDGAR is closed (todo 735), so the source is the held Massive 8-K text |
| `docs/plans/archive/2026-12-18-rolling-beta-regime-interaction-prereg-draft.md` | 8 (2 betas x 2 volatility states x 2 panels) | `segments.py` defines the volatility state axis but the runner does not pass it yet |
| `docs/plans/archive/2026-12-18-low-risk-family-prereg-draft.md` (H-B) | 6 (3 members x 2 panels), charged as re-looks with `informed_by` | ledger 2026-11-28a item 4: rerun Part C first; decide the 547 S1-drift hold (in [669](../pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md)) before H-B registers |
| `docs/plans/archive/2026-12-18-information-discreteness-momentum-prereg-draft.md` (parked) | 1 (prior doc; 2 was a drafter convention) | own battery after amendment A4 (2026-11-21c), new kernel, determinism proof (todo 746) |

Done when: each draft has its TO FILL items resolved, its n_looks ledger entry appended before any run, and either registered and run or retired with a counted-null or withdrawal note. Ranking and order are the lead's call at the time; the drafts do not move any gate.

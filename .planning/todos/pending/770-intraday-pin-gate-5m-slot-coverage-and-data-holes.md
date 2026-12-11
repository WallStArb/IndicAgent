---
objective: O1
status: pending
priority: P1
filed: 2026-12-11
source: scope-all pin refusal 2026-12-11 (lead)
claimable: false
---

# Make the 5m pin gate passable: tier-month slot_coverage, November 5m holes, missing listing_end rows

## What

The scope-all resume (run 95952bd9, 2026-12-11 19:48Z) refused at the pin gate: 4,492 of 5,192 names fail 5m slot_coverage (evidence: logs/lead/slot-coverage-scope-finding-1211.md, ruling logs/lead/ruling-1d-first-1211.md). The check judges the worst year over the whole raw 5m history, not the tier months the gate means (owner 2026-11-20 materiality). The worker fix on origin/wip/slot-coverage-tier-scope-1211 (head 4e874aee0: tier-month scoping, `--slot-coverage-only` audit mode, unreviewed, full suite not run) clears only 34 of 150 sampled failing names. The residual is real: about half of it is 2026-11 (sessions after the Massive archive end 2026-11-16 missing 5m bars for tier names, about 0.51 coverage), the rest delisted names with no listing_end row and mid-history gaps. The counted 1d run does not wait for this (scope 1d); the intraday run does.

## Done when

- The November 5m hole is explained (Alpaca nightly 5m route versus the archive end) and filled or excused by a written materiality rule.
- listing_end rows are added by migration for the delisted names (todo 673 pattern); mid-history gaps are classified.
- The tier-month fix is reviewed, the full suite passes, and `--slot-coverage-only` refreshes the verdicts (about 87 min serial, measured at 1.0 s per name) with the remaining fails explained by class.
- Before the intraday run launches, the plan states whether the counted 1d looks survive its stage_1d rewrite of `feature_vectors`.

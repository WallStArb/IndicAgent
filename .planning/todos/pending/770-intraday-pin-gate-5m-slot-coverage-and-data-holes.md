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

## Findings 2026-12-11 (read-only analysis, `logs/lead/5m-holes-analysis-1211.md`)

The 4,554 failing names after the tier-month rule, by cause:

| Class | Names | Cause | Action |
|---|---|---|---|
| none | 113 | no tier month | pass under the tier-month fix |
| A | 1,472 | 2026-11-16 to 11-30 never captured: the Alpaca nightly asks active names only (about 1,515 a night, todo 650 deferred); 1,468 tier names are inactive; Massive raw holds the sessions but rule d2-v6 ignores it after the archive end | fill: `ops_bar_nightly.py --apply --timeframes 5m --start 2026-11-16 --end 2026-12-01 --skip-complete --symbols <1,468>` (about 8 to 16 min, one heavy slot; smoke 10 names first) |
| B | 1,853 | ended before 11-13, no listing_end row (only 9 exist); 1,342 have a tier month at or after their last bar | listing_end migration (todo 673 pattern); check freshness_1d consumers of `listing_end_current` do not move a 1d key |
| C and D | 487 and 629 | thin trading: session-level coverage passes (sample 40/40 and 28/30), slots without a trade | materiality rule: a slot counts as answered when the session holds any bar (needs the tier-month fix first) |

Order: tier-month fix review and landing (wip/slot-coverage-tier-scope-1211, rebase onto the landed audit-parallel code), the materiality rule, the listing_end migration, the fill, then `--slot-coverage-only` (about 87 min serial, less with workers). The tier-month fix and the rule change slot_coverage semantics, so they land between audit runs and carry a ledger line. Not before the counted 1d run.

## Landed 2026-12-12: tier-month slot_coverage (fc5fcb594, ea1f8e0f1), review clean

- `--slot-coverage-only` refreshes the verdicts in about 19 min at 4 workers (51 min serial). The pending audit run writes them too.
- New finding (review of ea1f8e0f1): 32 tier names have no Massive 5m rows before 2016-01-04 (only Alpaca sip_rth from 2016; A, STX, ASML, BRK.B, CCL, FISV, ETN among them), so they now fail for their 3 to 144 pre-first-slot tier months. That is a gap in the Massive 5m load (not confirmed in the archive), hidden by the old rule. Backfill Massive 5m for these 32 before the 5m pin; about 30 more tier names have no 5m rows at all and get no verdict (the gate reports them missing).
- Still open for the 5m pin: the November fill (class A), the listing_end migration (class B), the thin-trading materiality rule (classes C and D), the 32-name Massive backfill.

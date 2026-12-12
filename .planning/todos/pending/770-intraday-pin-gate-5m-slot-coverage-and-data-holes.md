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

## Ruling-ready state 2026-12-11 (worker read-only pass, no code or data changed)

Materiality applied per class (owner 2026-11-20). Nothing below edits a module the 1d run or a timer imports.

| Class | Names | Verdict by materiality | Needed |
|---|---|---|---|
| A, 2026-11-16..30 never captured | 1,472 | Fill: a span of 10 sessions across 1,468 names, not an isolated bar. Raw Massive holds the sessions (sip_flat_agg to 2026-12-03), canonical drops them under rule d2-v6 after the seam. | Lead ruling: Alpaca history re-ask (command above, one heavy slot, smoke 10 first) is the only path inside the seam ruling. Run it only in a heavy slot after the counted 1d run. |
| B, ended before 2026-11-13, no listing_end | 1,853 | Excuse by a derived end, not by rows. A listing_end row needs a reason in (acquired, merged, taken_private, delisted) and non-empty evidence; the 9 existing rows cite EDGAR forms. Writing 1,853 rows from "last bar" alone would record a cause that was inferred, not witnessed. | Lead ruling: slot_coverage ends the expected window at the name's last canonical 5m bar when that bar is older than the freshness cutoff (a data-derived end, no table write); the verdict then reports the name as ended, with the count disclosed. Needs a code change in services/bar_integrity_intraday.py, which the audit timer imports: land it between timer runs with a review. |
| C and D, thin trading | 1,116 | Disclose and excuse: session-level coverage passes (D 40/40, C 28/30 sampled), the missing slots are no-trade slots, not holes. | Lead ruling: count a slot as answered when its session holds any bar. Same file and landing rule as B; one change covers both. |
| none, no tier month | 113 | Passes under the landed tier-month fix. | none |
| 32 names with no Massive 5m before 2016 | 32 | Real load gap, not a materiality case: pre-2016 tier months have no bar at all. Checked A, CCL, STX: raw 5m holds only alpaca sip_rth from 2016-01-04, while Massive 1d exists for A and CCL from 2003-09-10 (5,836 rows) and Massive 5m exists for AAPL from 2003-09-10. Whether the archive minute files hold these names is not measured (needs a presence check on the minute files, a heavy read). | Lead ruling: run the load_hole presence check for the 32 names, then load or exclude them from the 5m tier under the problem-name policy (todo 512). Until then they fail 5m slot_coverage by class. |

Expected result after A filled and the B/C/D rule landed: the failures left are the 32 names plus the 30 tier names with no 5m rows, both disclosed by class. `--slot-coverage-only` (about 19 min at 4 workers) refreshes the verdicts after each change.

Not done here: the full per-name list of the 32 (the per-name first-bar query scans the 5m hypertable and was cancelled to protect the heavy slot; use the audit's own stored slots in the `--slot-coverage-only` run instead).

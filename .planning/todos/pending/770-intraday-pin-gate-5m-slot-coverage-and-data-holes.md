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

The scope-all resume (run 95952bd9, 2026-12-11 19:48Z) refused at the pin gate: 4,492 of 5,192 names fail 5m slot_coverage (evidence: logs/lead/slot-coverage-scope-finding-1211.md, ruling logs/lead/ruling-1d-first-1211.md). The check judges the worst year over the whole raw 5m history, not the tier months the gate means (owner 2026-11-20 materiality). The worker fix on main (landed, 5c4371966; former branch head 4e874aee0: tier-month scoping, `--slot-coverage-only` audit mode, unreviewed, full suite not run) clears only 34 of 150 sampled failing names. The residual is real: about half of it is 2026-11 (sessions after the Massive archive end 2026-11-16 missing 5m bars for tier names, about 0.51 coverage), the rest delisted names with no listing_end row and mid-history gaps. The counted 1d run does not wait for this (scope 1d); the intraday run does.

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

Order: tier-month fix (landed, 5c4371966), the materiality rule, the listing_end migration, the fill, then `--slot-coverage-only` (about 87 min serial, less with workers). The tier-month fix and the rule change slot_coverage semantics, so they land between audit runs and carry a ledger line. Not before the counted 1d run.

## Landed 2026-12-12: tier-month slot_coverage (fc5fcb594, ea1f8e0f1), review clean

- `--slot-coverage-only` refreshes the verdicts in about 19 min at 4 workers (51 min serial). The pending audit run writes them too.
- New finding (review of ea1f8e0f1): 32 tier names have no Massive 5m rows before 2016-01-04 (only Alpaca sip_rth from 2016; A, STX, ASML, BRK.B, CCL, FISV, ETN among them), so they now fail for their 3 to 144 pre-first-slot tier months. That is a gap in the Massive 5m load (not confirmed in the archive), hidden by the old rule. Backfill Massive 5m for these 32 before the 5m pin; about 30 more tier names have no 5m rows at all and get no verdict (the gate reports them missing).
- Still open for the 5m pin: the November fill (class A), the listing_end migration (class B), the thin-trading materiality rule (classes C and D), the 32-name Massive backfill.

## Merged from todos 461, 471, 667, 734 and notes from 597 and 652 (triage 2026-12-13)

- [ ] (461) Re-measure `gap_z` IC on the rebuilt intraday rows and confirm the drift report shows it moving (lookahead fix db4ef4e80 is on main).
- [ ] (667, 471) Record the measured `ic_measure` peak RSS at 15m on a 400-name sample before the scope-all pin (extraction: `logs/lead/667-extraction-0f.md`).
- [ ] (667) Record the real-data 1h identity: `ic_measure --tf 1h --dry-run` with and without `infra.ic_measure.time_chunk_rows.1h`, rows equal. Set the per-tf keys before `--new-run`.
- [ ] (471) Find the per-block transient (about 14 GiB over base on the full 1d grid) before any tf wider than the chunked mode covers.
- [x] (734) Lead ruling 2026-12-17: the chain runs `ic_sweep_recheck.py --tf {1h,15m,5m} --blocks 3` after the intraday records and before 4r, a PASS required per tf (draft `logs/lead/draft-3b-intraday-recheck.md`; proposal `logs/lead/734-recheck-rule-proposal-1217.md`). It restates ledger 2026-11-27a and loosens no gate. Arm it in the intraday chain.
- [ ] (C6) Before any intraday record: recount n_looks per tf on the launch head with `tools/sweep_nlooks.py` and append an increment entry (form of ledger 2026-12-13a) replacing the 2026-12-09b counts; the recorder refuses a mismatch. Loosens no gate.
- [ ] (734) Closing condition: each intraday record (1h, 15m, 5m) has a PASS bit-for-bit recheck report, or a lead ruling on a mismatch, before 4r releases the hold and before the final `select_books` read (ledger 2026-11-27a, 2026-12-04b).
- [ ] (597) The 32-name Massive load and the November fill get a `bar_scrub` pass before the 5m pin.
- [ ] (652) The column screen still fails the beta and residual first rows on intraday tfs (they repeat the daily record); check before the intraday pilot.

## 2026-12-13: 5m pin data fixes, owner agreement relayed (session "Lead status question"; not typed in the lead session)

Agreed: (1) load the 32 tier names with no pre-2016 Massive 5m from the on-disk minute files (A, ASML, STX, ETN, BRK.B
checked present for 2010-06-15; the other 27 not checked); (2) November 16..30: try Alpaca on 10 inactive names first, and
only if it does not answer use the Massive rows already in raw under a dated selection rule plus ledger line (lead's call);
(3) listing_end dates; (4) thin-trading slot rule. No pre-2003-09 intraday from another vendor.

Lead sequencing: prepare now (why the 32 were skipped, listing_end migration, thin-trading rule; read only); write data
only after the 746 capture, Arm 1 and the slot K replays, so no replay reads moved inputs. The ledger line waits for the
owner's confirmation in the lead session. Still a launch blocker: whether the counted 1d looks survive the intraday
stage_1d rewrite of `feature_vectors`.

Prep result (4ea7, 2026-12-13; read from code and files, not dry-run). The 32 were left out on purpose (ledger 2026-12-03d,
identity gap list: 25 `massive_no_figi`, 7 `event_chain_head_mismatch`); all are present in `minute_aggs` 2015-12-15. Load:
`ops_massive_load --symbols-file logs/lead/massive-5m-gap-list-names-excluded.txt`, restricted to 2003-2015, stop if the
selection-gate compare shows any canonical change on or after 2016-01-04; needs a ledger line amending 12-03d.
listing_end: the 12-12 ruling stands (no inferred rows). The gate judges to the recorded end, else the day after the last
traded canonical 1d bar, and separately fails a 5m tail that stops short of it; a migration writes proven ends only. Thin
slots: a slot is answered when its session has a traded bar, one shared reader with the data gate's day-file answer.
Unchecked: whether a name whose 1d and 5m both stop early is caught anywhere.

## 2026-12-13: build-ahead on `wip/770-lane2` (indicagent-4b7f1e), nothing applied

- Thin slots: the blanket session floor is replaced by the data gate's day-file answer
  (`day_file_answers` and `DAY_FILE_SQL` reused), for sessions holding a traded Massive bar.
  On 60 failing names (read-only, to 2026-11-14): 32 pass without either rule, 59 with the floor, 59
  with the day file, no name differing.
- A name whose 1d and 5m both stop early is caught nowhere. `ops_member_verdicts_1d` judges an inactive
  member to its own last 1d bar, and slot_coverage now does the same. All 1,879 tier names ended
  before 2026-11-13 without a `listing_end` pass freshness_1d at 0 sessions behind.
- Vendor cross-check of those 1,879 against Massive `delisted_utc`: 1,034 within 7 days after the last
  bar; 197 delisted more than 7 days after it (truncation candidates, not yet examined); 648 with no
  entry for the ticker. Matched by ticker string only, so a reused ticker is not ruled out.
- `listing_end` migration: asked for, NOT written. The 5m gate no longer depends on it. Ruling needed from
  the lead: does a Massive `delisted_utc` within 7 days of the tape end, identity-matched by FIGI/CIK to
  exclude reused tickers, count as proven (reason `delisted`)? Existing rows rest on mixed evidence
  (filings, vendor tape, `ohlcv_request`, investor pages).
- Early-end identity check: `logs/lead/770-early-end-identity-1213.md`.

## 2026-12-13: lead rulings on the build-ahead (lead session; not yet applied to the branch)

1. `listing_end` proof: a vendor `delisted_utc` within 7 days of the last traded 1d bar, identity-matched, is a
   vendor plus tape witness, so proven, not inferred. The recorded date follows the table's convention
   (from the tape); the vendor date is kept as evidence. Unmatched or over 7 days: no row.
2. Renumber migration 673 to 677 (file, its `migration_673` markers and the contract test).

Applied on `wip/770-lane2-fix` (2026-12-13): the renumber; and, from an independent review, a recorded
`listing_end` gets no end grace. A 1d-derived end keeps the grace (ruling 2026-12-12, item 2, Class B).

## 2026-12-13: the counted 1d looks survive the intraday run (launch blocker answered)

`select_books` reads only `research_run` and the append-only `research_run_series`, never `feature_vectors`; a rewrite
can only remove the ability to recompute them (finding: `logs/lead/770-looks-survival-1213.md`; 8 of 515 1d chunks
sampled). Lead ruling on order: no 1d unit of run 8432096a is superseded, no universe month-end is built and no 1d input
is changed by hand until the todo 771 recheck of the 272 record and the slot K replays have passed. The intraday run
launches with `--horizon 2026-12-01`, its `--new-run --plan-only` shows 1d adopt equal to planned, and the data fixes
and the 597 `bar_scrub` pass write 5m only.

2026-12-14: hold migration 678 (apply source `wip/770-678-rework3`, 85a261bfa). Its author found 180 candidate ticker renames among the 3,772 rows it
would write as delisted (same CIK, successor starts within days at a close price). The write is one-way. Rework first.

## 2026-12-14: migration 678 reworked (`wip/770-678-rework3`, 85a261bfa), not applied

3,141 rows. 631 of the 3,772 vendor matches are held back for a possible successor (same CIK or composite FIGI, first
1d bar 6 days before to 45 days after last_session, trading beyond it); the rule and its limits are in the migration
header, the list in `logs/lead/770-678-held-successor-1214.tsv`. All 180 names on the earlier possible-renames list are
held. Of the 631, 558 are held by the rule, 51 by name after the review (`logs/lead/678-review-1214.md`: 42 renames or
continuations, 9 uncertain) and 22 by later named holds. It goes to the owner. Standalone on main: no ordering against
the lane2 code. Owed: owner confirmation of the one-way apply, then `psql -v ON_ERROR_STOP=1 -f` the migration (expect
INSERT 0 3141), count the rows with `evidence->>'migration' = '678'`, and add a ledger line with the measured
slot_coverage flips. Independent review of the landing merge: safe to land; before the apply, run one read-only query
that joins the 3,141 literal rows to each name's current last tradeable 1d bar and `is_active` and stop on any
mismatch: `ops_678_drift_check` (read only, exit 1 on any difference; deleted 2026-12-23 once 678 was applied). Run 2026-12-22 on the
landing head: 3,141 rows, 0 last bars moved, 0 active, 0 with a listing_end row, 0 without a bar.

Follow-ups of that review, not blockers:
- The held rule should take identity from vendor ticker data (`tickers_active`, ticker events), not from
  `provider_meta`, which is empty for 1,523 active instruments, and should test whether a successor trades after the
  old name's last session rather than test its first bar.
- Identity layer: active successors hold copies of the old name's prices (TPR holds COH's, CB holds ACE's, SPGI holds
  MHFI's, BRSL holds IGT's). No month has both as members (18 pairs checked), so membership does not double count.

## 2026-12-14: lane2 ruling 2 amended (lead), on `wip/770-lane2-amend`, nothing applied

A last 1d bar on or after 2026-11-13 (`threshold.bar_integrity.intraday_end_evidence_before`, migration 677) is not
evidence that a name ended: with no `listing_end` it is judged to the audit end, with no grace. The nightly stopped
asking inactive names then, and 1,467 names end both series there while their November tier months go on. The Class A
fill stays 5m only (runbook step 2); the November 1d hole is todo 785. Reviewed (`logs/lead/770-lane2-review2-1214.md`).

## 2026-12-17: G2 and G3 closed as disclosed classes (lead ruling, materiality rule); the stale 1,100 is retired

The "about 1,100 names with no step" (1,004 plus the held 101) came from the 2026-12-14 09:58Z audit run, before the
slot_coverage rule landed (17:39Z). The 2026-12-15 11:32Z refresh on the landed rule fails 1,569 of 5,339 names (was
3,443); no name moved from pass to fail. By 12-14 class, still failing on 12-15: active 179 to 3, other inactive 828 to
41 (RSX included), held 101 to 3, members of 678 833 to 24. After Class A, 678 and the 32-name load the residual outside
Class A is about 71 names. Every missing slot sits in a session with all its slots missing, with no bar of any kind from any
vendor (nothing unselected); blocks are rename months (WYND 2018-06, DAY 2024-02, XIFR 2025-02), a 1d identity hole too,
and RSX is volume-0 halt placeholders. The 71 hold 21 of the 17,420 tier_5m name-years of 2018-2025 (0.12%); the 32
names hold 0 in that window; applying 678 flips none of its 24 failing members. Ruling: disclosed as classes, no pin
blocker, subject to the step D refresh confirming the counts (reopen if a class is materially larger). Detail and
queries: `logs/lead/770-g3-class-breakdown-1217.md`. Not checked there: the 3,770 passing names at today's data; Class A
was sampled (177 of a 180-name sample pass).

Consequences: the 32-name load stays approved but leaves the critical path and queues behind 442 and Part C; the 20
Class A names excluded for a split rerun after the raw-kind cutover; rename-month tracing is todo 793.

- 2026-12-23: migration 678 applied (ledger 2026-12-23a). Owed: slot_coverage refresh and flip count after E17.

---
objective: O1
status: pending
priority: P1
filed: 2026-12-12
source: speed plan draft 2026-12-12 (logs/lead/speed-plan-draft-1212.md, git-ignored; figures below are copied from it and were not re-measured)
claimable: false
---

# Record before ic_measure

## End state

The counted chain runs the IC sweep record right after feature_complete, then the plain ic_measure launcher, which releases the hold on its own clean exit. ic_measure stays in the run (close needs it; d19_bound and canary read it). IC values inform no part of the record (ledger 2026-12-04b item 2).

## Scope

- [ ] The next chain follows the runbook order: record, then ic_measure
- [ ] Delete `KEEP_HOLD=1` and the chain's quiesce-record check
- [ ] Update the launcher header and the runbook where they state the old order
- [ ] Close or schedule todo 704 (ic_measure's idle `read_conn`)

## Gates

Done-Coding SOP with independent review (launchers). Lands between runs, never in an armed chain.

## Expected hours saved

2 to 5 h per answer once a battery record exists (ic_measure took 1.98 h, 5.15 h on 903dd334, and a failed attempt 5.16 h).

## Risk

Low; no invariant. The hold must stay unbroken across both readers (`hold_continuity_gate`).

## Owner ruling

None.

## Signal and check date

On the next run the record starts within 15 min of feature_complete. Check 2026-12-19.

## Status 2026-12-12 (built, on wip/774-record-first; not landed)

`scripts/ops/record_then_measure_launch.sh` runs the record, then `ic_measure_launch.sh`; the measure refuses until the record is logged done (`NO_RECORD=1` otherwise) and `KEEP_HOLD` refuses. It checks the ledger entry on origin/main before the record (`--ledger-entry`), and with `--select` reads an accepted battery record's selection before the measure. Runbook, lifecycle and guarded-run docs state the new order. Todo 704 is scheduled: the next counted run's measure goes through this launcher without `PGOPTIONS`, which is its condition 1. Lands after the armed chain has ended: its `ic_measure_launch.sh` call with `KEEP_HOLD=1` now refuses, and so does its `PREFLIGHT_ONLY=1` probe before that call, since no record is logged yet. Open: independent review; the next-run signal (record starts within 15 min of feature_complete).

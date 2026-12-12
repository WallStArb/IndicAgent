---
objective: O1
status: pending
priority: P1
filed: 2026-12-12
source: speed plan draft 2026-12-12 (logs/lead/speed-plan-draft-1212.md, git-ignored; figures below are copied from it and were not re-measured)
claimable: false
---

# Take the StepM battery off the answer path

## End state

A counted answer never waits for a battery that already holds: the chain reuses any record that `select_books.battery_refusals` accepts (battery, schema, complete, sessions, failures, StepM hash, studentize, fwer and block mean against APR), and `select_books` follows the record directly. The run of the first record stays with todo 698 item 4.

## Scope

- [ ] The chain or launcher checks an existing battery record with `battery_refusals` and runs the battery only on a refusal
- [ ] `select_books` is the step after the record, with nothing that does not feed it in between
- [ ] Rule on 8 battery workers in place of 4 (APR `infra.stepm_battery.workers`; lead DIMM ruling, owner veto)
- [ ] A test covers reuse and refusal

## Gates

Done-Coding SOP with independent review (launcher and selection path). Lands between runs. Todo 698 item 4 first produces the record.

## Expected hours saved

16 to 32 h on each later answer, against running the battery in series again. The battery's wall time at block 126 is not measured; the two extrapolations disagree by about 2x. On the run that first needs the record, nothing is saved.

## Risk

Low for statistics: `select_books` still refuses a mismatched record. A StepM code or APR change invalidates the record.

## Owner ruling

None for reuse. 8 workers is a lead DIMM ruling with owner veto.

## Signal and check date

A `complete: true` block-126 record exists by 2026-12-15. On the next run, record end to `select_books` takes under 1 h.

## Status 2026-12-12 (built, on wip/772-battery-reuse; not landed)

Reuse is in `ic_sweep_launch.sh battery` (`scripts/research/battery_reuse.py`, tests `tests/unit/research/test_battery_reuse.py` and `test_ic_sweep_launch.py`); scope item 2 is on wip/774-record-first (`record_then_measure_launch.sh --select`: record, `select_books`, then the measure). Open: the 8-worker ruling; independent review; `battery_refusals` itself does not check simulations, reps or seed (the reuse check does).

---
objective: O1
status: deferred
gate: "todo 772 fails to land; delete once 772 lands and makes the co-run moot"
priority: P2
filed: 2026-12-12
source: speed plan draft 2026-12-12 (logs/lead/speed-plan-draft-1212.md, git-ignored; figures below are copied from it and were not re-measured)
---

# Thermal trial of the StepM battery beside a heavy job

## End state

A measured answer to whether the battery (CPU only, under 3 GB estimated, reads no database) can run beside the DB-bound corpus stage or ic_measure on ubuntu1. Until a ruling on that measurement, the one-heavy-job rule stands unchanged.

## Scope

- [ ] Write the abort temperature and the DIMM error signatures that stop the trial before it starts
- [ ] A 30 min thermal-watched co-run under the DIMM watchdog, the battery's workers from APR
- [ ] Record peak temperatures, the heavy job's throughput with and without the co-run, and battery core-seconds per simulation
- [ ] Lead ruling: allow or refuse a co-run; a refusal closes the todo

## Gates

A heavy window chosen by the lead, never over a counted step whose loss would cost more than the trial. ubuntu1 DIMMs overheated on 2026-11-23, so the watchdog is mandatory.

## Expected hours saved

About 3 to 5 h on a run that still owes a battery (its overlap with stage and ic_measure); 0 once a reusable record exists (todo 772).

## Risk

Thermal: unmeasured. A memory fault during a counted step would lose the step.

## Owner ruling

Lead DIMM and slot ruling, owner veto.

## Signal and check date

Peak temperatures and a ruling recorded here by 2026-12-19.

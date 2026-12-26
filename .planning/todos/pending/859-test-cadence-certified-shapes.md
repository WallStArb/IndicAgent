---
objective: O1
status: pending
priority: P1
filed: 2026-12-26
source: owner 2026-12-26, relayed by the chief, "so we need to architect that more refactor and refine the process"
claimable: false
---

# Test cadence: certified test shapes and a synthetic screen

[Design](../../../docs/plans/2026-12-26-test-cadence-design.md): one spec-driven battery per test shape instead of a module per
idea, passes bound to the code they depend on, and a power and cost screen before any look is charged. Nothing 442
imports changes before its read. Parts A and B of the persistent route stay in todo 669.

- [ ] Independent review of the design, then the owner's five yes or no decisions.
- [ ] Step 1: screen verdict in the queue row of each of the eight open retest rows.
- [ ] Step 2: `null_battery_daily_shape.py` and its test, equal on fixed seeds to the three modules it replaces.
- [ ] After the 442 read, step 3: spec passed through the driver and gates; passes bound to named definitions.
- [ ] After the 442 read, step 4: the three per-idea batteries, their tests and the stale passes deleted.
- [ ] After the 442 read, step 6: `ShapeCertificate` with measured bounds, every corner passing (needs the owner's yes).
- [ ] After the 442 read, step 7: first batch from one pinned snapshot, one ledger entry and one selection read.
- [ ] The weekly line reported under K1.3 and K1.4.

Done when a new daily price idea goes from its spec to a counted result with no new battery module.

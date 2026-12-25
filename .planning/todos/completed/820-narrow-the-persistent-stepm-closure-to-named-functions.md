---
objective: O1
status: completed
priority: P0
filed: 2026-12-21
source: chief of staff review 2026-12-21 (note N3); lead 6d75f2
claimable: false
---

# Narrow the persistent StepM closure to named functions

End state: an edit that does not touch the StepM computation (a run record field, a slot mask, a pass rule in a helper) no longer voids the persistent StepM attestation, so it no longer costs a rerun of both Part C blocks (about 35 hours of heavy slot).

Why: `stepm_source_sha256(persistent=True)` (`scripts/research/stepm_null_battery.py`) hashes the whole import closure of `null_battery_persistent_h5_stepm`, `stepm_persistent` and the driver, 119 modules on 2026-12-21, `runner.py` and `battery_pass.py` among them. The e17 closures hash the same `runner.py` by named function only. In one week two Part C runs were forced by edits outside the StepM computation: the key-move batch's record fields, and the certificate's pass rule.

Scope, checkable:

- [x] A written inventory of what the persistent StepM selection actually executes: the functions in `runner.py`, `battery_pass.py` and the other whole-file members that `null_battery_persistent_h5_stepm`, `stepm_persistent` and the driver call, directly or through one another.
- [x] The persistent hash covers those functions by normalized source and every other module by name, as the e17 closures do; a test pins the inventory, so a new call path fails loudly until the inventory is updated.
- [x] An edit outside the inventory leaves the hash unchanged (test); an edit inside it moves the hash (test).
- [x] The change lands only in a batch that already forces a Part C rerun, with its own ledger entry, because it moves the hash once.

Out of scope: the present key-move batch and certificate amendment (2026-12-21), which are large enough on their own.

## Closed 2026-12-25

Landed alone (932fef7fa, 36051d2b5, 7b07e88a0) with ledger 2026-12-25b, which quotes the owner's yes, records the
20-cell trace and states the gap the re-review left open. Persistent hash `4a9c3d44b4af`. The Part C rerun it rides,
and its re-declaration at the final head, are in todo 442.

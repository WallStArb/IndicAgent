---
objective: O1
gate: "the first read of a forward span is planned (todo 745)"
priority: P2
filed: 2026-12-12
source: speed plan draft 2026-12-12 (deleted 2026-12-31; figures below are copied from it and were not re-measured)
claimable: false
---

# Judge and digest only bars the counted read can see

## End state

The data gates (d2_landed, data_gate, hold continuity) and the unit input digest judge only bars before `alpha.validation.oos_start` plus the longest horizon, so post-vintage seams stop failing pins and the nightly can run during a run. Post-oos bars are the forward confirmation span: their gate moves to before each forward confirmation, it is not deleted. Phase-sized: promote to a ROADMAP phase once the proof holds.

## Scope

- [ ] Design note
- [ ] Read-only proof that no feature or price for a pre-oos row reads a later bar (split back-adjustment, dividend coverage rewrites)
- [ ] Establish whether the unit input digest includes post-oos bars today
- [ ] Ledger entry, then the gate changes, then the forward-confirmation gate

## Gates

The proof before any gate edit. Ledger entry. Determinism proof for research edits. Independent review.

## Expected hours saved

1.8 h of verdict refresh per run, one new run for each post-vintage seam (3 of 6 pin-gate failures were data verdicts: e8f95b33, 7c5612f0, 1680b3ed), and about 20 h a run without nightly capture. Stage recompute on new bars is unverified.

## Risk

Medium: temporal_integrity and point_in_time.

## Owner ruling

Yes: lead ruling with a ledger entry, owner veto, because it changes what a gate protects.

## Signal and check date

The 2026-12-31 date passed with nothing built; the gate replaces it. Signal: zero pin failures on post-oos sessions across the next three runs, and the nightly runs during a run with hold continuity still passing.

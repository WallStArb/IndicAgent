---
objective: O1
status: deferred
gate: "the daily residual family is queued for a counted run; before that run `select_books` must refuse it without the five gating cells"
priority: P1
filed: 2026-12-03
source: daily residual prereg 11.6 (Q6), lead indicagent-e2 ruling 2026-12-03
---

# StepM attestation at block 126 for the daily residual family's gating cells

## What

The block-126 StepM battery of todo 698 (`null_battery_stepm`, ledger 2026-11-28b and 2026-11-28c) simulates the daily residual family's four arms (`residual_momentum_12_1`, `residual_momentum_12_1_z`, `reversal_21` and `book_equal`) at every 1d horizon, but only as the `daily_gaussian` cell. Selection of the frozen family (ledger 2026-12-03h, specs `daily_residual_h5` and `daily_residual_h5_price_only`) also needs the family's gating cells at the StepM level: `daily_static_means`, `daily_late_listings`, `daily_hostile`, `daily_hostile_no_static` and `daily_s1_hostile`. The last holds todo 547's S1-drift pattern. Per the lead's Q6 ruling, the family's selection waits for this run.

## Scope

1. A StepM cell set (or driver option) that runs these five cells of `null_battery_daily_residual` beside the plain cells at block 126, attested at 4,000 sessions (ledger 2026-12-03f), with a pre-declared seed base and pass rule recorded in the ledger before launch. This change is under `src/intelligence/research`, so `repro_frozen` must be bit-identical (or a recorded methodology entry), the change gets an independent review, and the suite exit code is checked.
2. `select_books` (or the attestation record) refuses this family's attempts until the record covers the cells.
3. One run in the heavy slot. The estimate (prereg 11.6, one simulation per cell, busy host) is about 31 core-hours, or about 8 h at 4 workers; `daily_s1_hostile` alone is about 3.6 h.

## Sequencing

Slotted after the 1d battery (todo 698). The edit is frozen while any run or battery that imports the StepM driver is live. Do not build it before the 698 battery has finished.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-03, P1 (lead indicagent-e2 Q6 ruling): the block-126 StepM battery (698) covers the frozen daily residual family (ledger 2026-12-03h) only in `daily_gaussian`; its five other gating cells (static means, late listings, hostile, hostile no static, S1 hostile) need a StepM cell set under `src/intelligence/research` and one run of about 8 h at 4 workers (estimated). The family's selection waits for it. Slotted after 698; frozen while the StepM driver is imported by a live run.

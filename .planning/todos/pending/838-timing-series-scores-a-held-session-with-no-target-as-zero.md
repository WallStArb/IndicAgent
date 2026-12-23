---
objective: O1
status: pending
priority: P3
filed: 2026-12-23
source: lead rulings A7, 2026-12-20 and 2026-12-21; logs/lead/keymove-batch-plan-1220.md row 4
claimable: false
---

# A held session with no observed target scores 0 instead of missing

## Problem

`timing.timing_series` (`src/intelligence/research/timing.py`) gives a tested session that holds a position and has no
observed target a score of 0. For a daily h = 5 book the last six signal sessions enter as exact zeros (6 of 4,043
tested sessions). A session with no position is rightly 0.

## Fix

The change is written: `wip/tail-zero-a7` (15a139270). It was reverted out of the key-move batch (df905ba8e) because
both committed determinism captures then stop replaying bit-identical (7 battery cells each).

It needs a new capture and its own ledger declaration. `timing_series` is in the certified code of both certificates and
`timing.py` is in the persistent closure, so it moves the Part C and E17 keys: land it with the next batch that already
forces a Part C rerun. The todo 442 run uses the present convention: the lead took the fix out of its batch on
2026-12-21, and the registration entry draft states the six zeros.

Todo 832 carries the same function's treatment of a missing entry price.

---
objective: O1
status: pending
priority: P3
filed: 2026-12-08
source: opus review of todo 442 plan 2 T9b for lead indicagent-b6, 2026-12-08
claimable: false
claimable_after: the next window that moves the battery code key (store.py is in the battery closure)
---

# The panel store writes to one fixed temp directory, so two builds in one output directory delete each other's files

## What

`src/intelligence/research/store.py` (line 33 at the review) builds every panel through the same fixed `panel_tmp` directory under the output directory. Two snapshot builds that share an output directory remove each other's temporary files. The streaming snapshot's spill directories do not collide (each uses `mkdtemp`); only this one does.

## Scope

Give each build its own temporary directory (`mkdtemp` under the output directory) and clean it on every exit path, with a test that two builds into one directory both succeed and produce identical bytes. The file is inside the battery code closure, so the edit moves the battery key and voids the recorded passes: schedule it with a landing that already reruns the battery, never alone.

## Gates

Done-Coding SOP research class: independent review; the determinism proof is vacuous until todo 746. Nothing on the path to the counted 442 run depends on it (runs build one snapshot at a time).

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-08, P3, not claimable until a landing that already reruns the battery (lead indicagent-b6, from the T9b review). `store.py` writes every panel through one fixed `panel_tmp` directory, so two builds in one output directory delete each other's temp files. The file is in the battery closure, so the fix moves the battery key.

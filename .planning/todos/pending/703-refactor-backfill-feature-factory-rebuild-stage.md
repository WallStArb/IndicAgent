---
objective: O3
status: pending
priority: P2
filed: 2026-11-29
source: todo 686 hotspot report (lead indicagent-3d ruling 2026-11-29, scope 3)
claimable: true
---

# Refactor the rebuild stage of the feature factory (a re-pin item)

## What

`services/backfill_feature_factory.py` is the third hotspot in the code health report (`tools/code_health.py`, 2026-11-29). Its score is 395: 52 commits in 90 days, 17 of them worded fix, on 2,000 lines. `run_rebuild_stage` is 302 lines, followed by `_write_group` (132) and `_rebuild_worker` (89).

## Scope

1. Split `run_rebuild_stage` into plan, dispatch and write, so a stage failure names its phase.
2. `_write_group` and `_rebuild_worker` each come under 100 lines. No unit, chunk, adoption or write behavior changes.

## Done when

1. No function in the file runs past 100 lines.
2. A rerun at the new pin adopts or computes exactly the units the old code plans: the `--new-run` plan prints the same planned and adoptable counts (todo 689).
3. The unit suite exits 0, and an independent review converges.

## Prediction (checked at the monthly retro, 2026-12-27)

The file's 90-day fix-worded commits fall, and a stage failure names its phase in the log.

Claimable as a build-ahead on wip/703 only (lead ruling 2026-12-01; nothing lands on main before the 698 battery ends): the file defines `rebuild_code_key` and sits inside the writer closure, so any edit moves the key. It is a re-pin item and rides the next re-pin batch after the 1d IC measure, with the lead's sequencing.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-29, P2, claimable as a wip/703 build-ahead only (lead ruling 2026-12-01): a re-pin item, because `services/backfill_feature_factory.py` defines `rebuild_code_key`. Split the 302-line `run_rebuild_stage` into plan, dispatch and write; it rides the next re-pin batch after the IC measure. Prediction checked at the monthly retro on 2026-12-27. Re-pin batch step 1 (todo 723).

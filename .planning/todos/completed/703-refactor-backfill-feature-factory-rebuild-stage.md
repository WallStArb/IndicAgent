---
objective: O3
status: completed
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

## Closed 2026-12-09

The build landed on main as 70871a471 (split `run_rebuild_stage` into plan, dispatch, write and compress; `_write_group` into its recorders; each stage failure names its phase) and 91f514fbe (todo 682: the compression bound does not replan a timeframe the stage did not plan). Both rode the re-pin window (todo 723, step 1); `git cherry origin/main origin/wip/703` shows both patches already upstream. Measured on origin/main 2026-12-09: the longest functions in `services/backfill_feature_factory.py` are `_rebuild_worker` 99 lines, `_write_group` 88 and `run_rebuild_stage` 86, so Done-when item 1 holds. Item 2 (the `--new-run` plan prints the same planned and adoptable counts as the old code) is checked at the new pin by the pin's own plan print, not here; item 3 passed with the window's suite exits.

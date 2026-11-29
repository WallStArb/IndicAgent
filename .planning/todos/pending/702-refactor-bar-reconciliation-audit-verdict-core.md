---
objective: O3
status: pending
priority: P2
filed: 2026-11-29
source: todo 686 hotspot report (lead indicagent-3d ruling 2026-11-29, scope 3)
claimable: true
claimed_by: indicagent-de
claimed_at: 2026-11-29T19:51:40+00:00
---

# Refactor the D7 audit: one verdict core, two thin renderers

## What

`services/bar_reconciliation_audit.py` is the top hotspot in the code health report (`tools/code_health.py`, 2026-11-29, 90-day window). Its score is 603: 75 commits, 28 of them worded fix, repair or correct, on 3,113 lines with 48 SQL constants and 17 classes. Three functions run past 80 lines: `_verdict_report_1d` (174), `_verdict_report_intraday` (133) and `judge_name_intraday` (115). The two verdict reports are parallel copies, one per timeframe, so each fix has to be made twice.

## Scope

1. One pure verdict core per name, as functions over arrays with state at the edges. The 1d and intraday reports become thin renderers over that core.
2. SQL constants grouped by check. No check, threshold or fact shape changes.
3. Edit only in a detached worktree off `origin/main`. The file runs from the 06:00Z D7 timer, so it lands between runs. Todo 650 P2-3 adds D7's universe read (`capture_universe`); whichever lands second rebases onto the other.

## Done when

1. Equivalence proof, not just tests. D7 is an integrity audit. Replay at least the last 5 stored D7 runs: for each, the old and the refactored code run in dry-run mode on the same inputs and produce identical `integrity_monitor` facts (`monitor_type` bar_integrity, every subject, metric, value and `passed`). Where a run's inputs are unchanged since it ran, those facts also equal the stored ones. The proof script and its output are committed with the landing.
2. No function in the file runs past 80 lines. The file is under 2,300 lines.
3. The unit suite exits 0, and an independent review converges.

## Prediction (checked at the monthly retro, 2026-12-27)

In `tools/code_health.py`, the file's 90-day churn and its fix-worded commits both fall, and no escaped defect cites the refactor.

Claimable: outside every pin closure. A code change leaves `rebuild_code_key` at 487f4ab434df, and no IC sweep, IC measure or corpus rerun module imports the file (checked 2026-11-29).

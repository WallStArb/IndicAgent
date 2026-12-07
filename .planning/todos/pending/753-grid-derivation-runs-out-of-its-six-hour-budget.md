---
objective: O1
status: pending
priority: P2
filed: 2026-12-07
source: indicagent-f4 read-only check for lead indicagent-1f, 2026-12-07
claimable: false
claimable_after: the owner applies the unit change (sudo) and the 723 window has closed; the code part waits for the tier load chain to finish
---

# The 15m/1h grid derivation hits TimeoutStartSec=6h

## What

`indicagent-bar-derivation-grid.service` (timer 05:45Z, `services.bar_derivation --stage grid --changed-only --apply`, `TimeoutStartSec=6h`) was killed at the cap on 2026-12-06 and 2026-12-07 with about 267 of 5,157 symbols left (the log's last chunk lines read 4,880 and 4,890 of 5,157). The unit then shows failed, and the next run restarts the pass from the changed-symbol check, so the tail is redone each night. Two in a row makes it a shape.

Measured from the journal (the unit's own accounting):

| run | wall | CPU |
|---|---|---|
| 2026-12-04 | 1 h 52 min | 1 h 50 min |
| 2026-12-05 | 2 h 30 min | 1 h 59 min |
| 2026-12-06 (killed) | 6 h 00 min | 2 h 23 min |
| 2026-12-07 (killed) | 6 h 00 min | 3 h 09 min |

The last two spent half or more of their wall time waiting, not computing (the cause is not measured here: a guess is database or host contention with the tier load chain running beside them, and a larger changed set after the 12-06 nightly's 2,837 new 1d rows). Raising the cap hides the shape: the work grows with the changed set and the contention, and a fixed cap fails again on the next bad night.

## Decision

Make the pass resumable and time-budgeted instead of raising the cap: `--changed-only` takes a wall budget (an APR key, default 4 h), processes due symbols in a stable order, stops cleanly at the budget with the batch closed partial as it is today, exits 0, and records how many due symbols remain. The next run picks up the remaining due symbols first, because a symbol whose digest is stale is still due. The unit's cap stays as the backstop, and a run that leaves due symbols for three consecutive nights exits non-zero and names the count. No work is lost at a kill, and the failure is a loud backlog count, not a daily red unit that hides which night mattered.

## Scope

1. Time budget and remaining-due count in `services/bar_derivation.py` (the grid stage); an APR key for the budget; the exit-code rule above; a unit test on a planted due set that stops at the budget and resumes.
2. Measure first: log the per-chunk wall time and the database wait for one night, to confirm contention versus volume before the code lands. No edit to the unit or timer here; the owner applies any unit change with sudo.
3. Owner action if the budget needs a larger `TimeoutStartSec` as a backstop: one line for the owner sheet.

## Gates

`bar_derivation.py` is a timer-run writer and an input to the tier load chain; no edit while that chain runs. Detached worktree off `origin/main`, Done-Coding SOP, an independent review, `tools/lint_env_check.sh` before the push. The derived rows must be bit-identical to an uninterrupted run on the same inputs (a replay on a small symbol set).

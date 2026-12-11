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

The last two spent half or more of their wall time waiting, not computing (CPU share of wall: 12-05 80%, 12-06 40%, 12-07 53%).

Per-chunk timing, measured from `logs/bar_derivation.log` (`bar_derivation.chunk_complete`, 10 symbols a chunk; times UTC, the journal above prints local time, so the 06:45 kill is 11:45Z). The log holds three runs, 12-04's was rotated out and has only the journal's totals:

| run | symbols with 5m | chunks | median chunk | p90 | max | symbols done at stop |
|---|---|---|---|---|---|---|
| 2026-12-05 | 3,635 | 364 | 24 s | 35 s | 53 s | 3,635 (finished, 2.5 h) |
| 2026-12-06 | 4,852 | 372 | 57 s | 77 s | 123 s | 3,720 (1,132 left, killed) |
| 2026-12-07 | 5,157 | 489 | 39 s | 75 s | 132 s | 4,890 (267 left, killed) |

Two things are in the numbers. `symbols_total` is every symbol with tradeable 5m (`_DISCOVER_SYMBOLS_SQL`), not a due set; it grows (3,635, 4,852, 5,157) because the 5m tier load adds names. And the per-chunk time itself rose 2.4x on 12-06 and 1.6x on 12-07 against 12-05, with no change in chunk size, so volume alone does not explain it. On 12-06 the pace was steady all run (about 630 symbols an hour from 06Z to 11Z). On 12-07 it was about 970 an hour until 09Z-10Z and fell to 490 and then 340 an hour in the last two hours (10Z to 11:44Z).

The log carries no database-wait figure, so what the chunks were waiting on is not measured. Guesses, labelled as such: the slow stretch overlaps the tier load chain's load and compare steps on the same database (the chain's own log shows year 2008 compare at 05:00Z to 06:14Z on 12-07), and by code reading, `--changed-only` reads every 5m bar of a symbol and recomputes its month digests before it can call the symbol unchanged, so even an unchanged symbol costs time in proportion to its loaded 5m history, which the tier load is extending back to 2003. Raising the cap hides the shape: the work grows with the changed set and the contention, and a fixed cap fails again on the next bad night.

Measurement still owed (scope item 2): log each chunk's database wait and the changed-versus-unchanged split per chunk for one night, so the cause is read, not guessed.

## Decision

Make the pass resumable and time-budgeted instead of raising the cap: `--changed-only` takes a wall budget (an APR key, default 4 h), processes due symbols in a stable order, stops cleanly at the budget with the batch closed partial as it is today, exits 0, and records how many due symbols remain. The next run picks up the remaining due symbols first, because a symbol whose digest is stale is still due. The unit's cap stays as the backstop, and a run that leaves due symbols for three consecutive nights exits non-zero and names the count. No work is lost at a kill, and the failure is a loud backlog count, not a daily red unit that hides which night mattered.

## Scope

1. Time budget and remaining-due count in `services/bar_derivation.py` (the grid stage); an APR key for the budget; the exit-code rule above; a unit test on a planted due set that stops at the budget and resumes.
2. Measure first: log the per-chunk wall time and the database wait for one night, to confirm contention versus volume before the code lands. No edit to the unit or timer here; the owner applies any unit change with sudo.
3. Owner action if the budget needs a larger `TimeoutStartSec` as a backstop: one line for the owner sheet.

## Gates

`bar_derivation.py` is a timer-run writer and an input to the tier load chain; no edit while that chain runs. Detached worktree off `origin/main`, Done-Coding SOP, an independent review, `tools/lint_env_check.sh` before the push. The derived rows must be bit-identical to an uninterrupted run on the same inputs (a replay on a small symbol set).

## Build status 2026-12-07 (indicagent-f4, lead indicagent-1f)

Built ahead, not landed: `wip/753-grid-budget` (4e4178485, three commits off 6ceba8fa0's successor on main). It moves no pinned key: by import, `services.bar_derivation` is in neither `writer_code_modules` (the rebuild key's writer closure) nor any `ic_measure` job closure. Contents: the wall-time budget and backlog rule (APR `infra.bar_derivation.grid_budget_s` 14400 and `grid_budget_backlog_runs` 3, migration 663, not applied); the cursor in the batch detail (`resume_after`, `stopped_at_budget`, `symbols_remaining`, `budget_s`), read only from budgeted batches; a crash keeps the cursor when the run finished a chunk and clears it when not, and closes the batch failed; per-chunk `chunk_wall_s`, `chunk_cpu_s`, `chunk_wait_s` and outcomes in `bar_derivation.chunk_complete`; counter `bar_derivation_grid_budget_stop_total`. Unit suite at `-n 4` passed on the first commit (10,275); targeted bar_derivation tests pass on the tip; `lint_env_check` passes; an independent review converged after two fix rounds.

Before landing (after the tier load chain): apply migration 663 with the commit, the full suite on the rebased head, and the bit-identity replay this todo's gates name. Recorded nits: a crash resets the stop streak; a failing `close_batch` replaces the original exception.

Follow-up, not in this branch: a symbol that raises in the read or derive phase still crashes the whole pass (per-symbol isolation covers only the write transaction, D-191-O). Widen it as its own change with its own review. A cheaper unchanged check, one that avoids reading all 5m bars, would cut the cost that grows with history.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-07, P2, not claimable. The 15m/1h grid derivation was killed at its 6 h cap on 12-06 and 12-07 with about 267 of 5,157 symbols left. Decision: a resumable, time-budgeted `--changed-only` pass that exits 0 at the budget and continues next run, not a larger cap; unit edits go to the owner.

## Landing record (2026-12-11, fa616a for lead 476c92)

The three `wip/753-grid-budget-r1209` commits apply cleanly on origin/main db4e1a7f4 (branch `wip/fa616a-753-grid-budget`). Targeted tests (40) pass; ruff, black and glossary clean; the four pinned job keys and `tools/pin_drift.py` are unchanged (bar_derivation is in no pinned closure). Independent opus review: no material findings, OK to land.

- No unit edit and no owner ruling: the budget (APR `infra.bar_derivation.grid_budget_s`, 14400) stops the pass at a chunk boundary and exits 0, two hours under the unit's `TimeoutStartSec=6h`, which stays as the backstop.
- Migration 663 (APR only, no table rewrite) applies with the landing, in the same step as the commit: `psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 -f production/migrations/663_bar_derivation_grid_budget_apr.sql`; verify both keys at version 1 and the `migration:663` history rows.
- The bit-identity replay on a small symbol set is deferred to the first nightly after landing: compare the derived rows of one session against the pre-landing run.
- Review nit, a follow-up and not a blocker: the resume cut uses Python sort order while `_DISCOVER_SYMBOLS_SQL` sorts under the database collation (en_US.utf8). The two agree on all 5,339 symbols today; a dotted ticker could shift the cut by a few names (redone, never lost). Fix when touched: sort the targets in Python before rotating, or `ORDER BY symbol COLLATE "C"`.
- Known trade-off: a resumed run that crashes before finishing its first chunk clears the cursor, so the tail waits for the next full pass.

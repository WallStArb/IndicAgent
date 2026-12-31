---
objective: O1
gate: "the owner's hold is lifted and the 442 read is done"
priority: P2
filed: 2026-12-23
source: owner 2026-12-22; form ruled 2026-12-23 (platform-blueprint.md section 11, row 3)
claimable: false
---

# Holding period and entry and exit timing: register and run

Design: `docs/ideas/idea-notes.md`, "Holding horizon and entry and exit timing study"; drafts
`docs/plans/archive/2026-12-22-holding-horizon-entry-exit-timing-prereg-draft.md` and
`docs/plans/archive/2026-12-22-timing-kill-test-prereg-draft.md`. Ruled form: nested choice inside training folds for slower
books, a declared grid for `intraday_periodicity`.

Gate: the owner's hold is lifted and the 442 read is done. Every cell is a counted look.

- [x] Fold in the 09:31 and 09:35 entries (the owner's amendment: entry may be after the open): 88 series, 82 new, 2026-12-30.
- [ ] Declare the menu, the grid and the look count in a ledger entry before any run.
- [ ] Null battery for each new horizon or for the nested choice, then run.

## Open before filing (added 2026-12-23)

- Lead rulings owed on the 09:31 and 09:35 entries: the missing-entry-price rule (`timing.timing_series` scores it 0 while the weight stays, todo 838) and the coverage threshold.
- The 09:31 cells read the 1m cache: migration 694 is on main and not applied, the load not run (todo 831).

Owner idea, 2026-12-31 (typed in the chief window, relayed; exact words: "in theory automated trades from others might be
ckystered around common times like 10 noon 330"): with this study, measure volume and quoted spread by minute around
round clock times (10:00, 12:00, 15:30). Costs and volume only, no returns read, no look. After the 442 read.

Owner, 2026-12-31 (typed in the chief window, relayed by the lead; exact words): "we should run tests to determine
optimalbentry exit timing strategies? or use trendcanalyisi to make it flexible". Lead's order the same day: a design for
the daily blend's own fill time, on paper by 2027-01-05: cost and volume by time of day without returns, then a small
fixed menu of times and one or two trend rules against the 10:00 to 15:30 average, chosen inside each training window so
that it is one look. AGY and Codex review it before anything is built. The gate above is unchanged.

`data/scratch/timing-snapshots-1222` (760 MB, from the parked kill test) stays until the 2027-01-05 design is settled: use it
there or delete it then (lead, 2026-12-31).

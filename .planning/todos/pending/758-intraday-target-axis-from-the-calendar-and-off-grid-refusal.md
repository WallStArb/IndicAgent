---
objective: O1
status: pending
priority: P3
filed: 2026-12-09
source: carried item of todo 723, lead 3e 2026-12-09 (from todo 709, lead e2 ruling 2026-12-03)
claimable: false
claimable_after: the scope-all pin (it moves ic_measure job keys; no key move before it)
---

# The intraday target axis from the calendar, with the dropped_off_grid_bars refusal

## What

`wip/709-calendar-axis` (c3c163c84 off a51cca9b8, review 515fc0153: nothing material, its nits listed there). It equals the scanned axis on chunks 60 and 6 with a byte-identical panel and saves about 13 min per 5m build. It moves the `snapshot.py` bytes (ic_measure job keys), so it lands with its own `repro_frozen` run or a ledger entry. With it, `build_panel` refuses `dropped_off_grid_bars > 0` on the intraday target path; today the count goes only to the manifest, which nothing reads. Runbook step B1d (sweep all 104 chunks of the 5m tier, pass at zero dropped) covers the scanned axis until the refusal lands. Rebase the branch onto main first: `_AXIS_SQL` and `_chunk_grid` are gone since 715.

## Done when

- The axis is read from the calendar, equal to the scanned axis on a byte-identical panel (test).
- `build_panel` refuses `dropped_off_grid_bars > 0` on the intraday target path (test).
- Recorded ic_measure job keys and an independent review; lands after the scope-all pin, in a key-move window.

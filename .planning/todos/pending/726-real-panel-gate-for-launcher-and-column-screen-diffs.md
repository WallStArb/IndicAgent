---
objective: O3
status: pending
priority: P3
filed: 2026-12-02
source: harness retro 2026-12-02 (todo 685), proposal 3; lead indicagent-e2 ruling 2026-12-02
claimable: false
---

# Real-panel gate for launcher, column-screen and open_tf diffs

## What

Dry run A and the pilot of run 3b16402a each failed on a guard that passed its unit tests on hand-fed values. `tools/gate.py` should run the pilot column screen and the first `open_tf` chunk on a fixed 25-name set when the diff touches a launcher, the column screen or `open_tf`. Design: `docs/plans/2026-12-02-real-panel-gate-design.md`.

## Done when

- The 25-name set, its runtime budget (measured, in APR) and the heavy-slot rule are built as the design states.
- A planted case (the 3b16402a dividend_yield defect at the commit before 2d30e83ca) turns the step red.
- Checked 2026-12-27: live-only pilot or dry-run failures per re-pin and `fixes <sha>` on `scripts/ops/` files; revert if neither moves.

## Not claimable

Needs the database and the heavy slot, and the corpus run takes the slot. Build after the counted sweep launches (lead ruling 2026-12-02).

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-02, P3, not claimable (lead indicagent-e2 ruling, from the harness retro): `tools/gate.py` runs the pilot column screen and the first `open_tf` chunk on a fixed 25-name set when a launcher, the column screen or `open_tf` changes, because dry run A and the 3b16402a pilot each failed on a guard only a live run exercised. Design in `docs/plans/2026-12-02-real-panel-gate-design.md`; builds after the counted sweep launches.

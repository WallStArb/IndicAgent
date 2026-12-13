---
objective: O1
status: pending
priority: P2
filed: 2026-12-13
source: independent review of wip/746-tooling-main 108080605, 2026-12-13
claimable: false
---

# The determinism gate replays digests and never checks coverage

## What

`tools/gate.py` replays every committed capture and reports bit-identical. The line coverage check
(`scripts/research/determinism/linecov.py`) runs only when a capture is taken, against one named
ref. A later edit to a line no workload runs therefore replays bit-identical and passes, though
the replay says nothing about it.

## Scope

- [ ] At gate time, compare the changed lines under `src/intelligence/research/` and
      `src/intelligence/statistics/` with the executed lines each manifest holds.
- [ ] Fail on a changed line or function no capture ran, unless a waiver names it.
- [ ] A test with an edit in a function no workload runs.

Claimable once the 746 tooling and its first capture are on main.

## Known gap (2026-12-13 probe)

No workload runs the 1d open-to-open branch of `panel.forward_returns` (`closes` is None): the
workload panels are intraday and take the close-exit branch. Only Arm 1's 1d record covers it.

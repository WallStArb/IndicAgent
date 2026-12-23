---
objective: O2
status: pending
priority: P1
filed: 2026-12-23
source: lead handoffs and memory, 2026-12-23
claimable: false
---

# Tape outputs: integrity pass before the archive plan ends

Deadline: 2027-01-09. The Massive plan ends then, and a lost or damaged tape day cannot be re-fetched.

Starts when the running tape pull has finished.

- [ ] sha256 manifest over the tape outputs (kept window files and earlier full day files).
- [ ] Days on disk checked against the expected session list; missing or failed days listed.
- [ ] Re-pull every missing or failed day, then repeat the checks.
- [ ] Land `wip/tape-windows` (`massive_tape_windows.py` and its test) or delete it with an archive stub.

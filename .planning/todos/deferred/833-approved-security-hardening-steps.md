---
objective: O2
status: deferred
gate: "the 442 counted read (owner 2026-12-24 moved the whole window after it)"
priority: P3
filed: 2026-12-23
source: owner 2026-12-23 (STATE.md, strategic plan)
claimable: false
---

# Approved security hardening steps

The owner approved the hardening steps on 2026-12-23. Step A is done. Steps B and C follow the lead's local,
gitignored runbook (`logs/lead/security-bc-runbook-1223.md`), which holds the details; none are repeated here
because this repository is public.

Gate: the 442 counted result is read (owner 2026-12-24, relayed by the chief: "ok keep pushing", to moving the whole
security window after it); then a quiet window between heavy runs.

- [ ] Run the first window and verify each step.
- [ ] Run the deferred parts after the 442 read, with their code change.
- [ ] Owner steps listed in the runbook confirmed done.
- [ ] Owner step on the standby: create its host settings file before the next hand install of `production/standby` (commands in `logs/lead/handoff-744284-1223c.md`).

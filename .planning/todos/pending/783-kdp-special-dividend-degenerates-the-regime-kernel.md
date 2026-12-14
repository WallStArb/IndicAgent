---
objective: O2
status: pending
priority: P2
filed: 2026-12-14
source: todo 754 diagnosis and its review (logs/lead/754-review-1214.md)
claimable: false
claimable_after: the scope-all pin (the fix moves the kernel's inputs)
---

# A large special dividend leaves the trend regime degenerate (KDP)

## What

`dividend_events` records 103.75 on a 123.66 prior close for KDP on 2018-07-10 (IBKR and Yahoo). The regime kernel
reads price returns, so it sees -1.72 and 9 of 9 trend segments are degenerate; with that one return neutralised 5 of 9
label. Any name with a large special dividend is exposed. KDP has no exception in migration 681, so the regime coverage
auditor stays red on it.

## Done when

- The kernel's return across an ex-date is a total return, or a written ruling says why price returns stay.
- KDP labels, or holds an exception with its reason, and the auditor passes on it.
- The change carries the determinism proof if it edits research code.

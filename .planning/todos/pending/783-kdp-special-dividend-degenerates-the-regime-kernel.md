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

## 2026-12-17: AAOX, an unrecorded ~1:16 reverse split around 12-02

Massive raw 5m close 1.0997 on 11-30, 1.225 on 12-01 and 19.17 on 12-03; Alpaca bars asked on 12-17 with `adjustment="split"` are exactly 16x the Massive raw for 11-16 to 11-30. `corporate_action_current` holds no split or reverse split for AAOX. Found by the close comparison of the Class A fill smoke (ledger 2026-12-17a); AAOX 5m 11-16..11-30 is held as a hole by a source-policy row to close once the split is recorded. AAOX is inactive; the split feed and detectors did not record it.

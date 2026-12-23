---
objective: O1
status: pending
priority: P3
filed: 2026-12-23
source: senior dev 744284 finding (logs/lead/handoff-744284-1223b.md), scoped by senior dev 332de5 for lead 46f045
claimable: true
claimed_by: indicagent-744284
claimed_at: 2026-12-23T11:28:01+00:00
---

# Massive 5m reader raises on minute files with overnight rows (from 2026-12-07)

End state: `src/intelligence/bars/massive_flat.read_minute_file` reads a minute file from 2026-12-07 on, keeping only
the rows its session rules allow, with any excluded rows counted and logged, never silently dropped.

Why: the reader raises `rows outside the New York calendar day` on those files, which now hold an overnight session
(744284's finding; not re-read here). The guard exists to catch a mis-dated file, so the fix must keep that: decide
which out-of-day stamps are the overnight session and which mean a wrong file.

What reads these files (checked 2026-12-23 on the host): no timer. The callers are `ops_massive_load`
(`--timeframe 5m`), `vendor_ingress` (`MASSIVE_5M`, so `ops_bar_load --vendor massive`), and `ops_massive_nightly`
through the loader; no Massive unit is installed, and the installed nightly is Alpaca, which reads no Massive file.
So nothing fails today. It blocks any 5m load of December 2026 files and installing the Massive nightly. The files
are past the canonical Massive seam (2026-11-16), so their use is raw completeness and a second witness, and the
Massive plan ends 2027-01-09.

Scope, checkable:

- [x] Read one affected file (2026-12-07): 29,611 rows from the previous evening and 34,997 from 00:00 to 04:00, none other.
- [x] Fix the reader with a fixture test for an overnight row and for a mis-dated file.
- [ ] Independent review (a raw writer imports it); not while a run that imports `massive_flat` is live.

---
objective: O2
status: pending
priority: P3
filed: 2026-09-23
source: /simplify altitude review of the Phase 174 code review fix branch (fix/174-code-review)
---

# Boundary test on raw `instruments` reads

## What

Each eligibility universe has one definition (`settings.dimension_where_clause`), but nothing forces a new reader to use
it: `FROM instruments WHERE is_active = true` can silently mean the wrong universe. Nine readers in `src/` and
`services/` still filter on `is_active` or eligibility by hand (about 56 raw reads in 35 files in all).

Scope: one CI test in the style of `tests/unit/test_market_data_ohlcv_boundary.py`, aware of multi-line SQL (a line grep
misses `research/snapshot.py`), with a shrink-only allow-list and a reason per entry. No database views. Do it after
[650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) part C, which changes these readers.

## Done when

The test is on main and a new unlisted raw read fails it.

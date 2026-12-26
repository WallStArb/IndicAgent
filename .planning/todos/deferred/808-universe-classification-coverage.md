---
objective: O1
gate: "a counted test needs it"
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# Universe classification coverage: 1,509 of 12,857 universe symbols are classified

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `universe_membership` holds 12,857 distinct symbols; 1,509 have an `instrument_classification` row and 42 classified symbols are outside the universe. At the 2026-10-30 month-end: 6,013 members, 1,500 classified (24.9 percent of names, 78.6 percent of dollar volume); the 5m tier has 2,755 names, 1,284 classified (46.6 percent). Instrument onboarding enforces classification only for `is_active` names, so 'in the universe' means two things. Change: audit the universe against the classification (which members lack a row and why), then rule whether onboarding must classify every member or the research rules state the coverage they assume. Done when the audit table is written and the lead has ruled.

## Audit result (2026-12-19, read only; report `logs/lead/universe-classification-coverage-1219.md` is session scratch, numbers below)

Classified symbols are exactly the 1,529 active instruments (1,509 in the universe, 20 outside plus 22 other). Unclassified universe names: 11,348, in two groups: A, names that left before 2026-09-25 (6,733 names, 11.2 percent of dollar volume); B, inactive names still in the stage 2 membership (4,615 names, 15.7 percent); a third group, active names missing a row, is empty. Strict point-in-time SCH is 0 percent of rows before 2026-09-25 for every name (the 1,551 rows all start 2026-09-25 to 2026-10-03); the current-classification view covers 24.8 to 29.1 percent of name-months and 58 to 80 percent of dollar volume by year, 40 to 54 percent of tier_5m name-months. `sector_pit` fails loudly on any uncovered traded session; `us_session_equity` silently shrinks to the classified names (todo 809). Applying migration 678 (listing_end, 9 rows today) is needed before relying on the A split. Stays parked; the ruling still open is whether onboarding must classify every universe name or only active ones.

---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# Universe classification coverage: 1,509 of 12,857 universe symbols are classified

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `universe_membership` holds 12,857 distinct symbols; 1,509 have an `instrument_classification` row and 42 classified symbols are outside the universe. At the 2026-10-30 month-end: 6,013 members, 1,500 classified (24.9 percent of names, 78.6 percent of dollar volume); the 5m tier has 2,755 names, 1,284 classified (46.6 percent). Instrument onboarding enforces classification only for `is_active` names, so 'in the universe' means two things. Change: audit the universe against the classification (which members lack a row and why), then rule whether onboarding must classify every member or the research rules state the coverage they assume. Done when the audit table is written and the lead has ruled.

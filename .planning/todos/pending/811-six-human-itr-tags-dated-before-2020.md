---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# Six human ITR tags carry a valid_from before 2020 (backdated claims)

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `instrument_tags` has 2,556 human rows (valid_from 2000-01-01 to 2026-10-03) and 2,317 empirical rows; 6 human rows have `valid_from` before 2020-01-01. A tag is a hypothesis dated when it was asserted; a backdated human claim reads as history it was not. Change: list the 6 rows, rule whether each is a real dated fact or a backdated assertion, and re-date or document each (human rows are never overwritten by `TagCalibrator`, so the fix is a dated new row or a note, not an edit). Done when the 6 are listed and ruled.

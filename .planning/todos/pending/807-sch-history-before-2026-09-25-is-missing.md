---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# SCH history: classification rows all date from 2026-09-25 to 2026-10-03

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `instrument_classification` holds 1,551 rows, all open (`valid_to` null), `valid_from` between 2026-09-25 and 2026-10-03. A point-in-time sector read before that date has no history, so `ClassificationService` and the research `sector_pit` panel (`src/intelligence/research/dividends.py` reads `panel.sector_pit`) disagree before it. Change: make the spec validator refuse `sector_pit` spans before the first classification date, and source dated history later from SIC as filed (a design question for the lead). Done when a spec that asks for sector_pit before the date is refused loudly and a unit test pins it. Estimate 1 h (not measured); `spec.py` is in the pinned closure, so the edit waits for the key-move batch.

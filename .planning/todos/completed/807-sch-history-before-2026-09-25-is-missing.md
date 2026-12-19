---
objective: O1
status: completed
completed: 2026-12-19
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
---

# SCH history: classification rows all date from 2026-09-25 to 2026-10-03

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `instrument_classification` holds 1,551 rows, all open (`valid_to` null), `valid_from` between 2026-09-25 and 2026-10-03. A point-in-time sector read before that date has no history, so `ClassificationService` and the research `sector_pit` panel (`src/intelligence/research/dividends.py` reads `panel.sector_pit`) disagree before it. Change: make the spec validator refuse `sector_pit` spans before the first classification date, and source dated history later from SIC as filed (a design question for the lead). Done when a spec that asks for sector_pit before the date is refused loudly and a unit test pins it. Estimate 1 h (not measured); `spec.py` is in the pinned closure, so the edit waits for the key-move batch.

## Design finding (2026-12-19, read only)

The refusal this todo asks for already exists at S0: `snapshot.sector_grid` raises `ValueError` ("sector_pit: N traded (session, name) cells without exactly one SCH classification, first SYM on DATE") for any traded session without exactly one classification, and `test_a_traded_session_without_a_classification_refuses` (`tests/unit/research/test_panel_optional_fields.py`) pins it. A spec asking for `sector_pit` before 2026-09-25 therefore cannot produce a silent wrong sector; it fails loudly, after the bar read and before any result. Not gaps: no silent path was found.

What a spec-load validator would add is only an earlier failure, and it cannot be built as a spec validator: `spec.py` is a pure model with no database read, so the first classification date would have to be a pinned constant that goes stale at the first dated SCH history load. Recommendation: no validator and no edit to `spec.py` or `snapshot.py` (both in the pinned closure and under the determinism proof). Close the refusal half as already satisfied by the S0 check. If an earlier failure is wanted later, the place is a preflight in the launcher that reads `min(valid_from)` from `instrument_classification` for the requested names and refuses before the bar read; that is outside `src/intelligence/research`. The open design question is the dated history source (SIC as filed), tied to todo 810, not to this todo's validator. Not checked: whether any committed spec asks for `sector_pit` before the date (a grep of `research/specs` is the first step if the lead wants this todo kept).

Grep result (2026-12-19, lead ruling same day): `sector_pit` appears in no committed spec (`research/specs`), in no draft under `docs/`, and in no script except the synthetic determinism workload (`scripts/research/determinism/workloads.py`), so no spec asks for it before 2026-09-25 today. Closed: the S0 refusal is the guard, no validator and no edit under `src/intelligence/research`. Note only: a launcher preflight reading `min(valid_from)` from `instrument_classification` would fail earlier than S0; build it only if a spec asks for `sector_pit` over the pre-classification span. The dated-history source question moves to todo 810.

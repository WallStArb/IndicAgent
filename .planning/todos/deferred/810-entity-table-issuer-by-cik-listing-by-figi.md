---
objective: O1
gate: "a preregistration names a filing field as a member input"
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# Entity table: an issuer keyed by CIK linked to listings by composite FIGI

Claimable for the design only (lead ruling 2026-12-19); the build stays parked until a preregistration names a filing field as a member input. Design: section "Entity table design" of `docs/plans/2026-12-19-data-dictionary-plan.md`. Correction: the 27 and 73 percent are disjoint keys, not a CIK coverage gap; the current-issuer CIK is in `reference_raw` for 94.1 percent of the universe names, but the vendor CIK is not point in time (DIS carries its 2019 holding company CIK in 2003), so a dated predecessor source (EDGAR as-filed, recorded closed) is the blocker for a filing join. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `security_identifier` holds cik_ticker 18,245 rows, composite_figi 17,111, share_class_figi 15,263, isin 1,519, with `valid_from` and `valid_to`; over the 12,857 universe symbols, 3,492 (27 percent) carry a cik_ticker and 9,365 (73 percent) a composite FIGI. Change: an entity table (issuer by CIK, linked to listings by composite FIGI, with validity from `security_identifier` and `ticker_event`), CIK split out of `cik_ticker`. A migration (number checked at write time). Trigger: not before a preregistration names a filing field as a member input; the design stays in the idea doc until then.

## Merged from todo 817 (2026-12-23): EDGAR filing header pull: a dated CIK history for the entity table

EDGAR header-only ruling 2026-12-19

Full text: `git show 204020db2:.planning/todos/pending/817-edgar-filing-header-pull-for-dated-cik-history.md`.

---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
claimable: false
---

# Entity table: an issuer keyed by CIK linked to listings by composite FIGI

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `security_identifier` holds cik_ticker 18,245 rows, composite_figi 17,111, share_class_figi 15,263, isin 1,519, with `valid_from` and `valid_to`; over the 12,857 universe symbols, 3,492 (27 percent) carry a cik_ticker and 9,365 (73 percent) a composite FIGI. Change: an entity table (issuer by CIK, linked to listings by composite FIGI, with validity from `security_identifier` and `ticker_event`), CIK split out of `cik_ticker`. A migration (number checked at write time). Trigger: not before a preregistration names a filing field as a member input; the design stays in the idea doc until then.

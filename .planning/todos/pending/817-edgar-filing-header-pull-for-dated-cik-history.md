---
objective: O1
status: pending
priority: P3
filed: 2026-12-19
source: entity table design review (todo 810, opus check 2026-12-19); lead ruling 2026-12-19 reopens EDGAR as-filed headers as the dated CIK source, design only
claimable: false
---

# EDGAR filing header pull: a dated CIK history for the entity table

Parked, not claimable. Needed only when todo 810's trigger fires (a preregistration names an XBRL field or filing section as a member input). Why: the vendor CIK in `reference_raw` is the current issuer stamped on every month-end (DIS carries its 2019 holding-company CIK from 2003), so a filing under a predecessor CIK has no listing span. Each filing header names its filer CIK, company name and filing date; that is the dated witness.

Question first: todo 735 (EDGAR FSDS raw capture and PIT loader, filed 2026-12-04) was closed 2026-12-05 when the owner retired fundamentals and earnings surprise as not core (commit `fa2f031bf`); its file was deleted by the B1 trim (`c2711a70b`) and is recoverable with `git show 5988faef5:.planning/todos/pending/735-edgar-fsds-raw-capture-and-pit-loader.md`. That scope was financial statement data sets; a header-only pull (CIK, name, filing date, form type per accession) is smaller and different, and the owner's retirement was of fundamentals as a feature input, not of identity data. Confirm with the lead whether that reading holds before any capture.

Design to do first: which EDGAR index (daily or quarterly form index, or per-company submissions) gives the header fields; capture into a raw table under the raw-capture rules (every answer stored, last-wins with a revision log); fair-access rate limits and a contact header (a generic client name, never personal details); size estimate; how a header row becomes a `listing_issuer` span (`as_filed_header` evidence class); and the earnings events table (todo 742), which already keys by CIK and would use the same capture. Done when the design is in the data dictionary plan section "Entity table design" and the lead rules.

Ruled 2026-12-19 (lead): the header-only reading holds. Scope is the filing index and the submission headers as filed (CIK, form type, filing date, period, filer name and former names); no financial statement data sets. Still parked and not claimable until todo 810's trigger fires.

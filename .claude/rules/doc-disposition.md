---
paths:
  - "docs/**"
  - ".planning/**"
---

# Doc disposition

Moved from the root `CLAUDE.md`; same authority. Loads when a matching file is read.

**Doc disposition (owner 2026-10-31):** root `docs/plans/` holds only operative and canonical documents. An old plan keeps only the good info, ideas and context that might add value in future: write a short archive stub in `docs/plans/archive/` (title, date, the ideas/hypotheses worth keeping, outcome pointer, git-history pointer) and delete the full text; full text survives in archive only where the detail itself is the value. A stale-but-live doc is condensed to status + decision + the numbers a disclosure requires (confirm the linked doc holds the detail before cutting; frozen sections stay verbatim). Pure garbage (deleted-system era, no live reference, no rationale value) deletes outright with no stub. Protected: `docs/plans/methodology-change-ledger.md` (append-only), `docs/plans/OOS-EVAL-PROTOCOL.md`, `docs/plans/SHADOW-REVIEW.md`, frozen preregs, canonical designs. Repair or remove every reference to a deleted path (CI-enforced).

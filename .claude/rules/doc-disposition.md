---
paths:
  - "docs/**"
  - ".planning/**"
---

# Doc disposition

Moved from the root `CLAUDE.md`; same authority. Loads when a matching file is read.

**Doc disposition (owner 2026-10-31, 2026-12-23, 2026-12-24, 2026-12-26):** keep ideas, delete plans.

1. Harvest first: every idea worth keeping is in its queue row or the blueprint, improved there, and every binding rule in
   `docs/foundation/` or a rule file. An independent reviewer confirms nothing was lost before a deletion lands.
2. Then, by who cites it. Search the file name, its date and topic, and `concept_registry` source paths:
   - code, a migration, a spec, a ledger, a summary card, a filed or voided preregistration or an adopted amendment: cut to a
     stub at the same path (status, outcome, where the
     ideas went, `git show <sha>:<path>`). Never move or rename it. In a live run's closure, wait until it is quiet.
   - only live docs: repair the citation, then delete.
   - nothing: delete. Git is the archive.
3. `docs/plans/archive/` takes only parked preregistration drafts that nothing in the first group cites. Its other files
   shrink under rule 2.

Never cut: `docs/plans/methodology-change-ledger.md` (append-only), `OOS-EVAL-PROTOCOL.md`, `SHADOW-REVIEW.md`,
filed or voided preregistrations, amendments, declared constants, adopted designs, summary cards. Frozen sections stay
verbatim. Before cutting a number a disclosure needs, confirm the linked doc holds it.
`tests/unit/test_no_dangling_references.py` fails on a new citation of a deleted path.

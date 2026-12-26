---
objective: O2
status: pending
priority: P2
filed: 2026-12-23
source: ledger 2026-12-19a (owner's go relayed); draft in logs/lead/tier-floor-amendment-DRAFT-1219.md
claimable: false
---

# 5m tier floors to $10M enter and $5M exit, with a $25M book floor

Declared in `docs/plans/methodology-change-ledger.md` entry 2026-12-19a, not built: `MembershipSpec.tier_entry_floor`
and `tier_exit_floor` in `src/intelligence/universe_membership.py` are still 25,000,000 and 12,500,000. The entry is
the specification for the tier floors; its declarations 1, 8 and 9 carry the build. Ledger 2026-12-26b voided the
`book_eligible` column and the $25M promotion floor (the file name keeps the old title).

Gate: the 442 counted read and every replay of it are done (the rebuild moves the membership snapshot hashes of the
442 book). The entry placed the edit in the key-move batch, which has landed without it, so it needs a later landing.
The lead orders this against the intraday 5m pin (todo 770) and the intraday rerun (todo 584) before it starts: the
rebuild changes the `tier_5m` row set both of them read.

- [ ] Both rule ids bumped with the tier floors.
- [ ] Test pins updated.
- [ ] Reset migration on the 605 pattern, applied under its own go, then the full membership rebuild.
- [ ] Before the backfill: Massive minute-file presence for each added name, and the thin-trading slot-coverage sample.
- [ ] Heavy backfill of the added names.
- [ ] Data gate at scope B (`corpus_rerun_data_gate.py`) last.

## Note 2026-12-24

A route to a tradeable daily book, not the only one: ledger 2026-12-19a says `book_eligible` reproduces today's tier rule,
so the $25M set exists as today's `tier_5m`, but `spec.py` refuses a tier universe on a daily panel. A daily $25M book
needs that spec change with or without this todo ([847](847-next-tradeable-daily-book.md)). The code still reads 25M and
12.5M (`universe_membership.py`).

## Proposed 2026-12-26: universe chosen per strategy

[Design](../../../docs/plans/2026-12-26-per-strategy-universe-design.md), predicate adopted 2026-12-26 (ledger 2026-12-26b), the rest open. It
replaces the `book_eligible` column with a predicate in the spec: walking the stored dollar volumes at $25M and
$12.5M reproduces `tier_5m` on all 404,814 rows. The tier floors above and the rebuild stay; the rebuild would also drop
the dollar and price floors from the table and keep today's rule as a flag.

- [x] Decision 1 (names under $25M): owner yes 2026-12-26, ledger 2026-12-26b.
- [ ] Owner rules on decisions 2 (broad table) and 3 (later listings).
- [ ] After the 442 read: the spec predicate (no rebuild), then the broad table inside this todo's rebuild.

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
the specification; its declarations 1, 2, 8 and 9 carry the build.

Gate: the 442 counted read and every replay of it are done (the rebuild moves the membership snapshot hashes of the
442 book). The entry placed the edit in the key-move batch, which has landed without it, so it needs a later landing.
The lead orders this against the intraday 5m pin (todo 770) and the intraday rerun (todo 584) before it starts: the
rebuild changes the `tier_5m` row set both of them read.

- [ ] Migration adding `book_eligible` beside `tier_5m`; `decide`, the writer's resume path and both rule ids.
- [ ] Test that no promoted-book reader selects on `tier_5m` alone; test pins updated.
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

[Design](../../../docs/plans/2026-12-26-per-strategy-universe-design.md), not adopted (owner direction 2026-12-26). It
would replace the `book_eligible` column with a predicate in the spec: walking the stored dollar volumes at $25M and
$12.5M reproduces `tier_5m` on all 404,814 rows. The tier floors above and the rebuild stay; the rebuild would also drop
the dollar and price floors from the table and keep today's rule as a flag.

- [ ] Owner rules on the design's three decisions; then the ledger amendment to 2026-12-19a declaration 2.
- [ ] After the 442 read: the spec predicate (no rebuild), then the broad table inside this todo's rebuild.

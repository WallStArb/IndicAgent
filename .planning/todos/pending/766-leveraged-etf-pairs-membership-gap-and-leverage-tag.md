---
objective: O1
status: pending
priority: P3
filed: 2026-12-10
source: owner question 2026-12-10 (a daily-rebalanced short of leveraged ETFs and their inverse mirrors); idea doc docs/ideas/leveraged-etf-pair-decay.md
claimable: true
---

# Leveraged and inverse ETF pairs: diagnose the membership gaps, add a leverage tag

## What

Part 1 is a read-only diagnosis and is claimable now. Part 2 writes a migration and waits for the scope-all pin.

1. In `universe_membership` several pair legs stop before the fund did (SQQQ at 2021-12-31, SPXU and SPXS at 2020-12, TMV at 2020-03, SOXS at 2022-02), and SDS and TZA show only `CS` rows for 2003 to 2005 although the ETFs exist from 2006 and 2009. Find out whether each case is the liquidity rule working as designed, a bar-data gap, or a symbol reuse, and report counts. Do not change membership.
2. Add `leveraged` and `inverse` entries to `tag_vocabulary` and human-set `instrument_tags` rows with the leverage factor and the partner instrument, from the fund's prospectus facts, for the pairs listed in the idea doc. Hand-written rows only through the tag registry path; no ticker lists in code.

## Done when

- Part 1: a table of every pair leg with its first and last membership date, last bar date and the cause of any early exit, in the todo's closure note.
- Part 2: the tag rows exist with a stated source per row, `is_materiality_eligible()` unaffected, an independent review passed.

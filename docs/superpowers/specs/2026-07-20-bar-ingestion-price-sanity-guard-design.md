# Bar-ingestion price-sanity guard (todo 149)

**Status:** design record. The classifier lives in `src/intelligence/statistics/price_sanity.py`.
**Condensed:** 2026-12-13 (todo 568); full text: `git show 76f865987:docs/superpowers/specs/2026-07-20-bar-ingestion-price-sanity-guard-design.md`

## Decisions

- Protect at the bar, upstream of every consumer, not per derived table.
- Sanity status has four states, not a boolean: an ambiguous verdict is terminal and visible for review, never collapsed into "fine" and never re-scanned.
- Readers exclude only confirmed-corrupt bars.

# Per-timeframe active-scale set for the lookahead grid

**Status:** closed. Built for `ic_engine` (migration `production/migrations/271_ic_active_scales.sql`), now deleted.
**Condensed:** 2026-12-13 (todo 568); full text: `git show 76f865987:docs/superpowers/specs/2026-07-30-per-tf-active-scale-set-design.md`

## Decision worth keeping

Which horizons a timeframe measures is configuration: a tier with zero completeness is switched off by key, and switching it back on needs no code.

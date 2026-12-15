---
objective: O1
status: pending
priority: P3
filed: 2026-12-15
source: independent review of todo 780 (opus, 2026-12-15), finding 4
claimable: false
---

# alpha.commodity_regime.ts_proxy_threshold is seeded in the catalog but missing live, and the code falls back to 0.25

Not claimable (lead, 2026-12-15): low priority, and it waits for migration 676 and the counted read so the APR key set is
not edited twice.

## What

Migration 320 seeds `alpha.commodity_regime.ts_proxy_threshold` (float, 0.25) in `config_schema` and `config_state`. The
live database holds neither row (read 2026-12-15), so the migration catalog and the live state disagree.
`src/intelligence/regime_signals/commodity_momentum_ts.py:115` reads `params.get("ts_proxy_threshold", 0.25)`: a
hardcoded fallback that breaks the APR rule (`.claude/rules/apr.md`: no hard-coded thresholds in `src/`) and hides the
missing row. The key sits in `_KEEP_KEYS` of `tests/unit/test_table_and_apr_key_readers.py` as read by prefix, so the
reader test does not see it either.

## Scope

1. Find why the live row is absent (a reset, a later retirement, or a migration that never applied) before re-seeding.
2. Decide: re-seed the key by a new migration and read it without a default (a missing key then fails loudly), or retire
   the key and the 0.25 literal if the commodity regime group is not used. The commodity group is only live if
   `alpha.regime.groups` lists it.
3. Remove the `.get(..., 0.25)` fallback in either case; add a test that the signal refuses a missing threshold.

## Gates

Done-Coding SOP; the change is under `src/intelligence/regime_signals/`, outside the research closure, but check the
import closure of any pinned run before an edit.

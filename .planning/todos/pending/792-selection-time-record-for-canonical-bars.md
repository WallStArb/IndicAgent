---
objective: O1
status: pending
priority: P3
filed: 2026-12-17
source: todo 770 raw-kind stack, slice 4 review (opus, 2026-12-17); lead ruling 2026-12-17
claimable: false
---

# A selection-time record, so a split recorded after the last selection is detectable

Not claimable until the 442 read. The canonical switch it waited for
([650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md)) ran 2026-12-28, but this changes a canonical writer,
so it falls under the landing window rule in `PRIORITIES.md`.

No table records when a series was last selected. `bar_session_choice` holds only non-plain sessions and its `decided_at`
changes only when a choice changes; `bar_content_digest.computed_at` tracks derivation writes, and a re-select that
changes nothing writes no digest. Measured read-only on 2026-12-17: a digest-based "split recorded after the last
selection" check gave 87 findings across 10,911 (series, split) pairs on live data, almost all splits the stored bars
already reflect, so the check was dropped from the stack. SITM's 5m stayed on a 3x step for eight days (split rows
recorded 2026-12-09, re-selected 2026-12-17) for want of exactly this signal.

Done when: `select_and_write` and the 1d derivation append one row per (symbol, timeframe, run) with the horizon, the
split rows known at it and the time, and the reconciliation audit discloses a series whose latest record predates a
market split row it covers (disclosed verdict, not a gate). Migration, writer and audit check; reviewed as a shared write.
The split landing step already re-selects in the same transaction, so this covers the other paths (nightly, manual).

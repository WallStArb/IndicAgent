---
objective: O1
status: completed
completed: 2026-12-19
priority: P2
filed: 2026-12-19
source: opus review of the semantic and entity layer (2026-12-19), numbers re-verified by query the same day; lead ruling pending
---

# Six human ITR tags carry a valid_from before 2020 (backdated claims)

Parked, not claimable until the lead rules. Context: `docs/plans/2026-12-19-data-dictionary-plan.md` and `docs/ideas/platform-semantic-and-entity-layer.md`.

Measured 2026-12-19: `instrument_tags` has 2,556 human rows (valid_from 2000-01-01 to 2026-10-03) and 2,317 empirical rows; 6 human rows have `valid_from` before 2020-01-01. A tag is a hypothesis dated when it was asserted; a backdated human claim reads as history it was not. Change: list the 6 rows, rule whether each is a real dated fact or a backdated assertion, and re-date or document each (human rows are never overwritten by `TagCalibrator`, so the fix is a dated new row or a note, not an edit). Done when the 6 are listed and ruled.

## Listing and recommendation (2026-12-19, read only, no write)

The six rows (all `source = 'human'`, `weight` 1, `evidence` null, `assigned_at` 2026-12-09 12:32:31 UTC, `valid_from` 2000-01-01 00:00 UTC, open): SPY `macro_basket_equity`, TLT `macro_basket_long_rate`, SHY `macro_basket_short_rate`, TIP `macro_basket_inflation_linked`, HYG `macro_basket_high_yield`, LQD `macro_basket_investment_grade`. Writer: migration 641 (todo 475), which seeds them with `valid_from` 2000-01-01 on purpose, "not now(): the reader is point in time, and a run horizon before the migration date would otherwise see no member". They are definitional role tags (`tag_vocabulary.measurement_type = 'definitional'`, never measured by `TagCalibrator`), a design choice of which instrument holds a role, not a measured claim.

Evidence: `read_macro_basket` selects rows with `valid_from <= as_of`, then refuses a member with fewer than `min_bars` daily bars before `as_of`. First 1d bars (tradeable view): SPY, TLT, SHY, LQD 2003-09-10, TIP 2003-12-05, HYG 2007-04-11. So the 2000 date is earlier than the archive and than any bar; a horizon before a member's first bars fails loudly on the bar count, never silently.

Recommendation: keep, do not re-date and do not retire. A re-date to a 2026 date would make every run horizon before it refuse (no active member), which re-keys or breaks the runs the 641 header protects. The fix is a note: state in `docs/foundation/instrument-tag-registry.md` that a definitional role tag carries a design `valid_from` (the floor of the reader's horizons), not a dated assertion, so a human row dated before 2020 is expected for role tags only; any other human row before 2020 is a finding. Done when that note lands (a docs edit, no migration). Not checked: whether the registry doc already says this (grep it first).

Closed 2026-12-19 (lead ruling): keep the six rows; the one-line note landed in `docs/foundation/instrument-tag-registry.md` (role tags carry a design `valid_from`, 2000-01-01 deliberate). No table write.

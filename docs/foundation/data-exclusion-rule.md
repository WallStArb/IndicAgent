# Data-exclusion rule

**Status:** current (owner decision 2026-10-08)

The scoped exception to "raw market data is permanent". Owner decision 2026-10-08, moved from todo 512 (closed) with its words unchanged (owner yes 2026-12-31).

Owner decision: "Junk symbols (no depth, not useful, failing the written data-quality rule) carry no useful information: delete their bar data and everything derived from it (D1 raw, observations, D2 canonical, lineage, features, ctx, caches, partial compute). Keep the instrument information and metadata, plus a tombstone (is_active false, reason code, date, plan id) and the per-table deleted row counts in the plan summary, so the SOP cannot re-onboard the name unseen. Reason: old junk data for avoided instruments is clutter in a clean data layer. No archive dump required. Still required: the rule written and dated before it is applied, never on returns, the dry-run list (name, reason code, row counts per table) before the delete, one transaction per name, the effort rule (fix by existing rules where cheap, 508 stale heads stay), and no name used by a recorded research run (reproducibility). CLAUDE.md Data line carries the scoped exception. Applied after Task 1b and 185-47."

The guardrails it was given with, still in force:

- The test is data quality only, by a rule written and dated before it is applied. Never exclude on returns, Sharpe or how a name behaved in any screen.
- Effort rule: a fix that is a rule already built is applied, not skipped. Exclude only names that need per-name hand work.
- Dead or delisted names with a clean series stay in; the test is data quality only. The tombstone's `is_active false` is the one exception to "never deactivate a dead name".
- A replacement goes through the instrument onboarding SOP with a rule fixed beforehand (next name by liquidity rank in the same SCH classification node), never hand-picked, and enters with no look at its history or returns. It stays out of any look count that already used the old name.
- A name a recorded research run used is excluded from compute only, never deleted.
- The plan that applies the rule names the single writer.
- A delete under the 2026-11-14 identity-residue rule also needs a per-name row-count and content-hash manifest first.

A new use writes its rule and dry-run list in the todo or migration that applies it. Applied so far: migration 488 (IBKR 4h series, 2026-10-15). No tombstone has been written for a name; the eight `identity_unresolved` names (BWXT, EXP, HWM, PIPR, RGA, SPXC, UHAL, USAU) stay in the 1d compute set (ledger 2026-11-24f) and out of 5m (`compute_eligible` false). Old text and the 14 undecided names of 2026-10-08 (overruled): `git show 138153a43:.planning/todos/pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md`.

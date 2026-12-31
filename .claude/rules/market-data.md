---
paths:
  - "src/providers/**"
  - "src/intelligence/bars/**"
  - "src/intelligence/research/**"
  - "scripts/research/**"
  - "scripts/ops/bars/**"
  - "scripts/infrastructure/**"
  - "services/**"
  - "production/migrations/**"
---

# Market data

Moved from the root `CLAUDE.md`; same authority. Loads when a matching file is read.

- **Dividends:** bars are price-only; specs that hold across a session boundary declare `panel.total_return`; outside `dividend_event_coverage` dividends are unknown, never zero.
- **IBKR (removed, owner 2026-11-13):** canonical does not select IBKR. What remains: the vendor-label logic (arbitration, daily rule), the `vendor = 'ibkr'` raw rows before 2003-09-10 (672,245 1d rows, ledger E22) and the `infra.ibkr.venue_fallback.*` APR keys. Capture today is the Alpaca nightly: `scripts/ops/bars/ops_bar_nightly.py` (raw only, through the load engine); gotchas: `docs/reference/gotchas.md`.
- **Instrument onboarding:** `docs/foundation/instrument-onboarding-sop.md`. Never screen names on history or returns, never hand-write `instruments`, never deactivate a dead name.
- **Raw capture (528): every vendor answer is stored in `ohlcv_raw` under (vendor, kind), last-wins with a revision log; nothing a vendor serves is dropped.** Canonical `market_data_ohlcv` is a rebuildable selection from raw plus `bar_source_policy` (read `bar_source_policy_current`); `ops_selection_gate.py --compare` proves it is a pure function of raw. Per-timeframe sources and rules (canonical 1d is Massive from 2003-09-10 on, rule d2-v6; canonical 5m is Massive to the archive end, 2026-11-16, then Alpaca SIP; dated symbol rows give some names to Alpaca; no fallback and no IBKR; 1m and 4h are not canonical): provider matrix in `docs/foundation/canonical-truth-registry.md`. Vendor onboarding: one `history_leaf` + one `VendorIngress` row + APR seeds.
- **Data layers (843), one direction, each rebuildable from the one before: served files, raw tables, selected tables, compute.** (1) Served files (the vendor's answer byte for byte plus a manifest line) are never limited by `instruments.is_active`, by membership or by what a test needs today. (2) Nothing is parsed before it is stored; an API served without a ticker filter is pulled whole, so a row whose ticker we do not know is kept. (3) A new capture gets a new date and never overwrites an old one; the vendor overwrites restated values, so dated captures are the only record of what was known when.

## Data-exclusion rule

The scoped exception to "raw market data is permanent". Owner decision 2026-10-08, moved here from todo 512 (closed) with its words unchanged (owner yes 2026-12-31).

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

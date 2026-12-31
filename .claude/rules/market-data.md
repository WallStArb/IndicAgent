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

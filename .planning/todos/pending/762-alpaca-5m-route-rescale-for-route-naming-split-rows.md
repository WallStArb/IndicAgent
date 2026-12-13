---
objective: O1
status: pending
priority: P3
filed: 2026-12-09
source: SITM 3-for-1 split, lead 3e ruling 2026-12-09 (indicagent-0f measurement)
claimable: false
claimable_after: the scope-all pin (it edits the selection module ingress uses; needs an independent review)
---

# Rescale Alpaca 5m bars by route-naming split rows

## What

The 5m selection rescales only Massive's unadjusted raw kinds (`split_rescale.py`, `_UNADJUSTED_RAW_KINDS`), by market splits. A calendar_audit row naming `alpaca/sip_rth` rescales the 1d route (daily rule) but nothing at 5m. SITM's 3-for-1 split (feed ex-date 2026-12-07, last old-scale session 2026-12-01, Alpaca restated 2026-12-02 on) left canonical 5m with a 3x step at 2026-12-02 (78 bars), and the 1h and 15m bars derived from it carry the same step. Disclosed as an exception to the materiality rule (ledger 2026-12-09c): one name, a few sessions, absorbed by the per-session rank IC.

Extend the selection so an Alpaca 5m bar on or before a route-naming row's effective date is divided by its factor (volume multiplied), the same arithmetic as the 1d rule, then reselect the symbol (todo 761 is the single-name reselect tool).

## Done when

- SITM canonical 5m is continuous across 2026-12-01 to 2026-12-02 and at the Massive seam (2026-11-13 to 2026-11-16), proven in a rolled-back run.
- The exception is closed by a dated ledger entry; `ops_selection_gate --compare --symbols SITM --timeframes 5m` passes.
- The selection change has an independent review and a test on the disposable cluster; the 1h and 15m derivations of SITM are recomputed.

## Merged from todo 761 (triage 2026-12-13)

- [ ] (761) Build first: one CLI to reselect a single name after an operator split row (`--reselect-name SYMBOL --timeframes ...` on `write_and_reselect`), exit on `ops_selection_gate --compare --symbols`, refused while a corpus run or `ic_measure` is live; test, independent review; name it in the todo 649 runbook route.

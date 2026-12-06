---
objective: O1
status: pending
priority: P2
filed: 2026-12-06
source: opus design review of the HMM state definition (indicagent-53, lead 1f ruling 2026-12-06)
claimable: false
---

# Test the volatility HMM against a per-name percentile state

## What

A per-name, causal, expanding percentile of log 60-day realized volatility, cut at the HMM's turbulent share and held for a minimum number of bars, agrees with the volatility HMM on 76 percent of days and equalizes the per-name turbulent share (9 to 69 percent today). If the HMM does not beat it on return-free criteria, the simpler state replaces it as the state axis of 747.

## Scope

- [ ] Acceptance criteria, fixed before any read, return-free: median dwell at least twice the longest forward horizon; at least 20 percent occupancy per state per name; a stable state meaning across refits; the Phase 171 null-arm block-reliability check on scrambled data (standing HMM rule: null arm first).
- [ ] Fit the volatility HMM on log realized vol rather than its level, as a second arm.
- [ ] Read-only; no feature-versus-return test (that is a counted look).

## Gates

- Not claimable: a new kernel or an `_hmm.py` change moves the rebuild and `ic_measure` keys, so it waits for a re-pin; the measurement itself is read-only and can run in a quiet window.
- Registering a regime-conditioned family may fire todo 108's trigger.

## Done when

A record states which state definition meets the criteria, and 747's Task 6 reads that one.

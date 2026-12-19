---
objective: O1
status: pending
priority: P2
filed: 2026-12-19
source: second opus review of todo 803 (2026-12-19): a missed nightly 5m session passes every `run_all` gate; lead ruling 2026-12-19
claimable: false
---

# Intraday freshness gate: the latest 5m session is the latest NYSE session expected by now

Not claimable until the quiet window: a gate in `services/rebuild_preconditions.py` `run_all` (imported by `services/corpus_rerun.py`) or in the research precheck, so no edit while a corpus run is live or resumable. File it with, or after, todo 803.

Gap: `freshness_1d` covers 1d only, `bar_coverage` covers the 15m and 1h derivation against 5m, and `slot_coverage` scores the worst year's share of slots, so a name or a whole nightly session missing from 5m (about 1/252 of a year) is caught by no gate. A silent wrong answer: a rebuild or a read starts on intraday data that stops a session early.

Change: one measured check through the passed connection, read only on `market_data_ohlcv_tradeable` with a 60 s timeout reset in a `finally`: the latest 5m session (`max(timestamp)::date` over the last 14 days, the window logic of `fetch_derived_grid_state`) equals the latest NYSE session expected by now (`src/intelligence/bars/sessions.py` `nyse_sessions`, holidays and early closes included, with the nightly load's completion time as the cut so the check does not fail before the load has run). The detail names both dates. A name-level floor (symbols on the latest session against the previous session) is a second check, only if the first leaves a gap in practice.

Done when the gate passes on the live database today, fails on a fake connection one session behind and on a holiday boundary, a unit test pins each, it is wired into `run_all` for intraday stages only (a 1d stage stays unaffected), and an independent opus review (a run-start guard) is clear. Estimate 1 h (not measured).

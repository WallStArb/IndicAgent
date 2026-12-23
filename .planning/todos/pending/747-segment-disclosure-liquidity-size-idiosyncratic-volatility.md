---
objective: O1
status: pending
priority: P1
filed: 2026-12-05
source: owner decision 2026-12-05 (item 3 of the edge-finding walkthrough, indicagent-3b session); rule in docs/plans/2026-11-24-family-order-after-1d-corpus.md
claimable: false
---

# Segment disclosure: every family and book test reports by liquidity, size and idiosyncratic volatility

## What

The owner decided on 2026-12-05 that every family and book test reports its result by liquidity, size and idiosyncratic-volatility segment, and that the search steers toward the segments where effects are strongest. Published anomalies concentrate in smaller, less liquid, higher-idiosyncratic-volatility names, and personal capital does not need capacity. No new data is needed: the stage 2 universe holds these names.

## Scope

- [ ] Read `docs/research/stratification-dimension-unification.md` and the runner's disclosure tables, and reuse the parked StratificationDimension design (phase 145) where it fits rather than building a second mechanism.
- [ ] Three bucket definitions fixed before any return is read: dollar-volume liquidity, market size and trailing idiosyncratic volatility, each a point-in-time tercile or quartile column on the panel.
- [ ] The disclosure table: per segment, the member count, the mean IC or book return and its t, beside the pooled figure. The pooled statistic stays the test statistic, so no segment becomes a new look unless one is registered as a member.
- [ ] First use: the books from the selection set and the combined-feature book (todo 442).

## Gates

- Not claimable: the code sits in the research closures; build ahead on a `wip/` branch and land in the re-pin window after the scope-all stage's compute.
- Edits under `src/intelligence/research/` take the determinism proof that replaces the frozen verdicts (todo 746).
- A segment chosen for promotion is declared before the read that chose it, or it is a counted member.

## Plan and checkable scope (2026-12-06)

Design `docs/plans/2026-12-06-segment-disclosure-design.md`; plan `docs/plans/2026-12-06-segment-disclosure-plan.md`. Built ahead on a `wip/` branch, landed in the re-pin window.

- [ ] Task 1: the labels (`segments.py`: liquidity, idiosyncratic volatility, terciles, point in time)
- [ ] Task 2: the per-name timing terms, summing exactly to the pooled series
- [ ] Task 3: the table, the overlap matrix, the HAC t at the pooled bandwidth
- [ ] Task 4: the evidence record to schema v5, and the APR keys in one migration
- [x] Tasks 5 and 6 are done on wip/747-build-t56 and held for the re-pin window (two reviews clean, job keys unchanged; the runner.py edit moves the pin_drift closure)
- [x] Task 5 (built on wip, 2026-12-09): the runner wiring; `RunContext.segments`, `_segments_block`, `run_spec` reads the APR keys
- [ ] Review findings 3, 8, 9 (2026-12-09): time the table at 1d scope once the scope-all records exist; report the unclassified share on intraday panels (full 60-session finite window; position-flag lag)
- [ ] Task 5 smoke: one read-only re-score of a finished attempt after the scope-all records exist
- [x] Task 6 pure part (built on wip, 2026-12-09): `state_codes`, the `states=` argument, the state note
- [ ] Task 6 gate on wiring (lead ruling 2026-12-09, option 1): after the scope-all 1d rebuild refills `feature_vectors`, run the saved label check (200 names by md5(symbol), 1d, every year, two stored columns only, no returns): `regime_volatility='turbulent'` versus `hmm_vol_prob_turbulent > 0.5`; report the mismatch count; nonzero means the state is the probability rule and the plan says so. Then wire `hmm_vol_prob_turbulent` through the existing S0 feature path as a conditioner, never a sweep member (ledger 2026-11-25c); `refuse_regime_columns` stays unweakened, and a block there holds Task 6 and files a guard todo. Query: `logs/lead/747-task7-todo-drafts-0f.md`
- [ ] Task 7: the feature-by-state view (declared first) and the regime family todo draft
- [ ] The ledger entry registering the bucket definitions, before the first record that carries the table

## Done when

Every family and book test's record carries the segment table, and a reader can see which segment carries each effect.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-05, P1, owner decision: every family and book test reports by liquidity, size and idiosyncratic-volatility segment, and the search steers toward the segments where effects are strongest. Reuse the parked StratificationDimension design where it fits; the pooled statistic stays the test statistic. First use: the books from the selection set and the combined-feature book (442). Not claimable (research closures).

## Merged from todo 767 (triage 2026-12-13)

- [ ] (767) Per-volatility-state IC beside the pooled IC for counted attempts only (`segments.state_labels`; regime columns only through S0). Declare attempts x states in a ledger entry before the first read (lead ruling owed); a state chosen from results is a new look; additivity test; no runner statistic changes.

## Merged from todo 784 (2026-12-23): S0 read for disclosure-only conditioners

S0 disclosure-only read with its refusal test

Full text: `git show 204020db2:.planning/todos/pending/747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md`.

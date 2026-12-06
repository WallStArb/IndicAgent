---
objective: O1
status: pending
priority: P1
filed: 2026-12-05
source: owner decision 2026-12-05 (item 4 of the edge-finding walkthrough, indicagent-3b session): features and families include daily and intraday bars by default
claimable: true
claimed_by: indicagent-61
claimed_at: 2026-12-06T12:01:14+00:00
---

# 15m and 5m book certificates: families run on every stored intraday clock

## What

The owner decided on 2026-12-05 that features and families include daily and intraday bars by default. The runner certifies only 60-minute books at a one-bar horizon with equal weight; 15m and 5m books are refused at spec load until E17 battery cells certify those routes. Without them an intraday finding on those clocks cannot become a tested strategy.

## Scope

- [ ] Battery cells for the 15m book (15m source, 15m clock) and the 5m book (5m source, 5m clock), at the horizons the sweep declares for each (15m: 2, 5 and 10 bars; 5m: 6, 12 and 39 bars), equal weight first.
- [ ] The route admitted in the runner once its cells pass, one horizon at a time.
- [ ] The daily horizon from a 5m source (the slow route), beside the existing 1h and 15m to daily routes.
- [ ] Each certificate's seed bases declared before its block runs; the records bound in the same commit.

## Gates

- The design lane is claimed (indicagent-61, lead 45's assignment 2026-12-06); the runner and battery code sit in pinned closures: the build lands in the re-pin window after the scope-all stage's compute.
- The battery runs take the heavy slot after the counted answer.
- A 15m or 5m book's promotion needs positive net expectation; gross intraday results are not a promotion case.

## Done when

A family can be registered on 15m and 5m clocks without a spec-load refusal, and on the daily horizon from a 5m source.

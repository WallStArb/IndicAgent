---
objective: O1
gate: "the 442 read is done (pinned closures); then with the intraday run (todo 584)"
priority: P1
filed: 2026-12-05
source: owner decision 2026-12-05 (item 4 of the edge-finding walkthrough, indicagent-3b session): features and families include daily and intraday bars by default
claimable: false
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

- Not claimable: the runner and battery code sit in pinned closures; build ahead on a `wip/` branch, land in the re-pin window after the scope-all stage's compute.
- The battery runs take the heavy slot after the counted answer.
- A 15m or 5m book's promotion needs positive net expectation; gross intraday results are not a promotion case.

## Done when

A family can be registered on 15m and 5m clocks without a spec-load refusal, and on the daily horizon from a 5m source.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-05, P1, owner decision (features and families include daily and intraday bars by default): battery cells so families can run on 15m and 5m clocks, and on the daily horizon from a 5m source. Build ahead on a wip branch; lands in the re-pin window after the scope-all stage's compute. Not claimable (pinned closures).

## Owner wish, 2026-12-22

Relayed by the chief before 23:58Z, typed with the 442 all-timeframe waiver: "but we should look forvedge later at other tf if the concept applies". When the 442 book is read, test its concept on the intraday clocks where it applies, as a new counted preregistration.

## Intraday preregistrations: the stored open (added 2026-12-23)

The stored 15m open is not the opening auction print: on the 2026 sample (33 sessions, 233 names) the pooled 90th percentile gap is 18.26 bp against a 1.0 bp rule, with a pooled median of 0.0 bp (step 1 of todo 801; `logs/lead/auction-hold-followon-1222.md`). Every intraday preregistration states this in its forward section, with the by-vendor read of that scan.

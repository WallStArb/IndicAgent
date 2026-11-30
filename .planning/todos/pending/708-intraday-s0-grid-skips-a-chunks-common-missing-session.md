---
status: pending
objective: O3
priority: P2
filed: 2026-11-30
source: indicagent-e0 review of the 1d grid fix (nit 2); lead indicagent-ea ruling 2026-11-30
claimable: true
---

# The intraday S0 grid skips a session no name of a chunk traded

## What

`snapshot.build_grid` makes the intraday session axis from the dates on which any symbol of the panel has a bar. The 1d axis was the same until the 1d grid fix of 2026-11-30, which made it every trading day of the panel's data span, after dry run A of the first 1d IC sweep died on it: the 7-name tail chunk (ZY ... ZZ) had no bar from 2013-03-18 to 2015-08-28, and `stack_grid` (`src/intelligence/measure/targets.py`) refused the chunk. A 5m or 15m IC measure stacks chunks of `infra.ic_measure.symbol_chunk_size` names the same way, so a sparse chunk whose names share a missing session is refused there too, and the run dies after its whole panel build. It cannot stretch a target, because intraday horizons stay inside a session, but it stops the measure.

## Done when

Before the first intraday IC measure: either the intraday session axis is every trading day of the data span (with no-data sessions as NaN rows, the slot-majority rule still counting only sessions with data, so slot selection does not move), or a measured check shows no 5m chunk of the intraday universe has a common missing session. A unit test reproduces a sparse intraday chunk with a common missing session. No intraday IC run happens before this lands.

## Notes

The 1d fix kept intraday unchanged on purpose (lead ruling 2026-11-30, no intraday IC runs then). Change the slot rule's denominator with care: adding no-data sessions to `len(sessions)` in the 50 percent rule would drop slots.

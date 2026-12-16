---
objective: O1
status: pending
priority: P2
filed: 2026-12-02
source: independent review of the rp5b branch (todo 475; archived 2026-12-16), lead indicagent-e2 ruling 2026-12-02
claimable: false
---

# Macro basket reader: require history coverage and read membership as of each date, before any member swap

## What

`read_macro_basket` (`src/intelligence/features/macro_basket.py`, todo 475) reads each role's member once, as of the stage horizon, and the builders apply that one member to the whole history. Today the six members are the seeded rows and have not changed, so no value is wrong. If a member were ever swapped (SPY to VOO, say), dates before the new member existed would be computed from it, which breaks the `point_in_time` invariant, and the reader's only history check is a total daily bar count (`min_bars`) before the horizon, not coverage of each date the units read.

The `(symbol, tag)` primary key of `instrument_tags` also means one symbol cannot hold the same role in two separate periods.

## Scope

1. Read membership by date: a role's member is the tag row valid at each bar date, not at the horizon, and the series builders stitch the members with the swap date recorded; or refuse a basket whose role has more than one member over the history the units read (loud, and the swap is then a new run).
2. The reader requires each member's daily bars over the full span the stage reads, not a count.
3. The basket's per-date membership enters the input digest, so a swap re-keys the units that read it.
4. Tests: a swapped member refuses or stitches as designed; a member with a gap in coverage is refused; the seeded basket gives bit-identical output.

## Boundaries

A basket member swap is forbidden until this lands (owner of the lane: lead ruling 2026-12-02). It edits the writer closure (`macro_basket.py`, the macro kernels), so it rides a later re-pin after todo 475 lands, never during a counted sweep.

## Done when

Per the scope; the unit suite and lint_env_check exit 0; an independent review converges.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-02, P2, not claimable (lead indicagent-e2 ruling, from the review of the 475 build): `read_macro_basket` reads membership once as of the horizon and applies it to all history, which breaks `point_in_time` if a member is ever swapped; the reader also checks only a total bar count. A member swap is forbidden until it lands; it rides a re-pin after 475.

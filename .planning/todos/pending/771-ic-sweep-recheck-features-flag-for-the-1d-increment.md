---
objective: O1
status: pending
priority: P2
filed: 2026-12-12
source: ledger 2026-12-12a (lead a6fb49)
claimable: false
claimable_after: the scope-1d run's 1d record completes
---

# Add --features to ic_sweep_recheck for the 1d increment

## What

Ledger 2026-12-12a declares a 1d increment of 336 looks (42 columns with no recorded 1d cell, measured with `--features`, horizons 1, 5, 21, 63) on run 1680b3ed-f749-4a11-83f3-0a6db3cbae4c. `scripts/research/determinism/ic_sweep_recheck.py` has no `--features` option, so those cells cannot be rechecked bit for bit. The old 1,624 record (run 0380ad27) cannot be rechecked either once `stage_1d` rewrites its rows; its last recheck is a PASS on 2026-12-08 (648 cells, 0 mismatches).

## Done when

- `ic_sweep_recheck.py` accepts `--features` and recomputes the increment's cells against the recorded values.
- A recheck of the increment reports its cell count and 0 mismatches, quoted in the landing commit.
- A test covers the option; research-code edits carry the determinism proof (CLAUDE.md, Key rules).

2026-12-13: run 1680b3ed is superseded; the record is on run 8432096a-08f9-45b7-8679-8b644afd5e53 with 272 attempts (ledger 2026-12-13a, eight market-wide columns unmeasured). The flag is built; owed: the live recheck of that record (command in logs/lead/handoff-a6fb49-1212.md).

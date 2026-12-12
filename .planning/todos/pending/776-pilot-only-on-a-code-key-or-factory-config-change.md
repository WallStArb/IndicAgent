---
objective: O1
status: pending
priority: P2
filed: 2026-12-12
source: speed plan draft 2026-12-12 (logs/lead/speed-plan-draft-1212.md, git-ignored; figures below are copied from it and were not re-measured)
claimable: false
---

# Pilot only when the code key or factory config changes

## End state

A run at a code key and feature factory config that an earlier pilot already measured cites that pilot's `measured` figures by run id and does not recompute it. feature_complete's full column screen stays.

## Scope

- [ ] `corpus_pilot.sh` adoption path: same code key and factory config cites the source run; anything else pilots
- [ ] Today the pilot refuses adopted units, so a same-key run must supersede and recompute; remove that need
- [ ] A test for both branches
- [ ] Update `docs/foundation/corpus-run-lifecycle.md`, which says no flag skips a step
- [ ] Ledger line recording the ruling

## Gates

Lead ruling and ledger line before the code. Done-Coding SOP with independent review. Lands between runs.

## Expected hours saved

About 1 h per same-key run (4.0 h over four repeat pilots at 48 to 93 min).

## Risk

Lineage: the run must cite the source run. A change that moves bytes per row or the G4 to G5 results without moving the key or config would go unmeasured.

## Owner ruling

Yes: lead ruling with a ledger line, owner veto.

## Signal and check date

On the first same-key run after landing the pilot step takes at most 5 min and the feature_complete pass rate is unchanged. Check 2026-12-26.

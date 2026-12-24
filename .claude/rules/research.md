---
paths:
  - "src/intelligence/**"
  - "services/**"
  - "scripts/research/**"
  - "scripts/ops/alpha/**"
  - "docs/plans/**"
---

# Research invariants (unified design section 12, E15-E18)

Moved from the root `CLAUDE.md`; same authority. Loads when a matching file is read.

`temporal_integrity` (a read for t sees only facts knowable by t, by availability time) · `determinism` (bit-exact from snapshot hash + code key + spec hash) · `single_writer` (one writer per table, one direction) · `no_fill` (missing is NaN, warmup masked by declared memory, no placeholders reach compute) · `point_in_time` (universe, classification, tags, APR as of t) · `lineage` (every output traces to its recipe and run) · `asset_agnostic` (asset class is data, not a code branch) · `pure_compute` (pure functions over arrays, state at the edges).
**Executable returns only:** IC targets come from the kernel `panel.forward_returns` (`src/intelligence/research/panel.py`), `ln(open[T+N+1] / open[T+1])`: market-on-open entry and exit. `ln(close[T+N] / close[T])` captures untradeable overnight gaps and overstates IC. Intraday horizons stay in-session. New code computes targets with the kernel and never reads a target table.
**Controls are never members:** a column `concept_registry` flags `is_control` (the canaries; the positive control leaks by design) is refused as a book member, stays in the StepM correction universe and never enters the selection set (lead ruling 2026-12-06). Read the flag from the registry, never from a name list.

A confirmed causal or lookahead defect is fixed regardless of measured benefit; evidence gates apply to new capability, not to this repair.

**Rehearse before certifying (owner 2026-12-24, ledger 2026-12-24e):** nothing is certified until a rehearsal with no real results passes on that code (`scripts/research/rehearse_book.py`, record under `research/rehearsals/`). Data rules fixed beforehand apply without asking. A fix that loosens a rule after a number was seen still comes to the owner.

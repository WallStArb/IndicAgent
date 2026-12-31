---
paths:
  - "src/intelligence/**"
  - "services/**"
  - "scripts/research/**"
  - "scripts/ops/alpha/**"
  - "docs/plans/**"
  - "scripts/ops/bars/**"
  - "config/corporate_actions/**"
  - "tools/gate.py"
  - "docs/operations/split-sweep-gate.md"
---

# Research invariants (unified design section 12, E15-E18)

Moved from the root `CLAUDE.md`; same authority. Loads when a matching file is read.

`temporal_integrity` (a read for t sees only facts knowable by t, by availability time) · `determinism` (bit-exact from snapshot hash + code key + spec hash) · `single_writer` (one writer per table, one direction) · `no_fill` (missing is NaN, warmup masked by declared memory, no placeholders reach compute) · `point_in_time` (universe, classification, tags, APR as of t) · `lineage` (every output traces to its recipe and run) · `asset_agnostic` (asset class is data, not a code branch) · `pure_compute` (pure functions over arrays, state at the edges).
**Executable returns only:** IC targets come from the kernel `panel.forward_returns` (`src/intelligence/research/panel.py`), `ln(open[T+N+1] / open[T+1])`: market-on-open entry and exit. `ln(close[T+N] / close[T])` captures untradeable overnight gaps and overstates IC. Intraday horizons stay in-session. A book may instead declare the session window price, entry at T+1 and exit by the fixed rule of ledger 2026-12-31c; IC targets never do. New code computes targets with the kernel and never reads a target table.
**Controls are never members:** a column `concept_registry` flags `is_control` (the canaries; the positive control leaks by design) is refused as a book member, stays in the StepM correction universe and never enters the selection set (lead ruling 2026-12-06). Read the flag from the registry, never from a name list.

A confirmed causal or lookahead defect is fixed regardless of measured benefit; evidence gates apply to new capability, not to this repair.

**Rehearse before certifying (owner 2026-12-24, ledger 2026-12-24e):** nothing is certified until a rehearsal with no real results passes on that code (`scripts/research/rehearse_book.py`, record under `research/rehearsals/`). Data rules fixed beforehand apply without asking. A fix that loosens a rule after a number was seen still comes to the owner.

**Data gates are by materiality, not completeness (owner 2026-11-20):** a data-integrity gate (the A3 strict sweep and the like) blocks only defects that can move a counted test: witnessed breaks that are split-shaped or wrong-scale (a scale error across more than one bar or a span) in the name-years the compute reads (1d: any `universe_membership` year of the name, scope C; 5m: a year with `tier_5m` true, scope B). Isolated single-bar breaks and breaks left undecided with a witness are disclosed with class counts, neither gated nor chased, and never counted as confirmed. Stop polishing where the remaining defects cannot move a counted test materially; do not hold a pin for them. Weigh each fix first: benefit is the observations it contaminates (one return vs a span), the name-years in scope and whether a robust statistic already absorbs it, estimated as a share of the panel; cost is hours, a tool change and any heavy job it blocks. Fix a cheap span or split-shaped error; disclose a one-observation, out-of-scope or new-tool-path case. Time-box a batch and send the numbers if it has not converged. The witness rule is unchanged (Yahoo only; a second witness is tape plus a vendor agreeing).

**Determinism proof:** after any edit under `src/intelligence/research/` or `src/intelligence/statistics/`, run `.venv/bin/python tools/gate.py`. It replays every committed capture in `research/captures/` with the merge base's `scripts/research/determinism/replay.py` (each must report bit-identical), fails when a changed line was executed by no capture (unless disclosed with `--waive path:lines`), and refuses a modified or deleted capture. A change to `panel.py`, `snapshot.py` or `feature_inputs.py` also needs an Arm 1 `ic_sweep_recheck --replay-head` report taken at that head (`--arm1-report PATH`). The gate no longer runs `repro_frozen` (its frozen artifacts were voided 2026-12-05, so it proves nothing). New optional spec fields go in `spec.py`'s `_OPTIONAL_*_FIELDS` or every recorded spec hash moves.

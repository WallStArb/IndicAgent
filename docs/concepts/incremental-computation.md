# Incremental Computation

**Version:** 2.0
**Status:** current
**Last Updated:** 2026-12-12
**Tags:** bounded-state, incremental-updates, computational-efficiency, streaming

> Per-bar compute must be bounded work, not O(full history) — either by capping the window that gets reprocessed, or by carrying genuinely incremental state across calls.

## The Problem It Solves

298 features × full-history recomputation per bar, across dozens of contracts and multiple timeframes, is unbounded work per tick that grows with how much history has accumulated. A naive implementation reloads and reprocesses the entire bar history for every feature on every bar — redundant work that scales with corpus age and creates a processing backlog under live market conditions. The system needs per-bar cost to stay flat regardless of how many months of history exist upstream.

## The Principle

There are two legitimate ways to keep per-bar cost bounded, and a real system uses both:

1. **Bounded-window recompute.** Cap the input to a fixed-size window (not the full history) and recompute over just that window each bar. Cost is O(window size), which is small and constant — it does not grow as history accumulates, even though it is not O(1) in the strict sense.
2. **True incremental state.** Maintain a running summary (a few floats, a counter) and update it O(1) per bar without ever touching the window at all — e.g. an EMA's running value, or a duration counter that increments or resets.

Both satisfy the same invariant: per-bar cost must not scale with total history length. Which one applies depends on whether the calculation is genuinely re-derivable from a small window (most technical features) or requires carrying forward a value that a window recompute would have to reconstruct expensively (regime state, session counters).

## How IndicAgent Applies It

The feature kernels (`src/intelligence/features/kernels/`) are pure functions over arrays: no I/O, no stored configuration, deterministic given their inputs. The batch rebuild (`services/backfill_feature_factory.py`) runs them over stored history, so no streaming window or per-key state exists today. The boundary survives as each kernel's declared memory (`feature_memory_bars()` and `effective_memory_bars` in `src/intelligence/features/contract/registry.py`), which sets warmup masking. The streaming pipeline, its bar window and its checkpoints were deleted in R2 item 5.

## Invariants

- A kernel is a pure function: no I/O, no `ConfigService.get()`, no Kafka, no `async`.
- Every kernel declares its memory; warmup is masked by it.
- Window sizes come from `FeatureFactoryConfig`, sourced from APR (`feature.*`), with no inline numbers.

## Recipe

When designing a bounded per-bar computation system:

1. **Default to bounded-window recompute.** It's simpler, stateless, and easy to test — most technical features fit this.
2. **Reserve true incremental state for what a window genuinely can't reconstruct.** A duration counter or a regime label refreshed on its own cadence are legitimate; don't build incremental state machines for things a window recompute already handles correctly.
3. **Size the window to the slowest feature's requirement**, and make sure the window cap is large enough that no feature silently truncates.
4. **Checkpoint only what's expensive to rebuild** (stream offsets), and let bounded, cheap-to-rebuild state (bar windows) repopulate from source on restart rather than round-tripping it through a state file.
5. **Test window-boundary correctness**, not incremental/full-recompute parity — since there's no separate incremental code path to diverge from the window path in this design.

## See Also

- Related concept: `docs/concepts/dag-execution.md`, how kernels are ordered
- Related concept: `docs/concepts/hot-path-isolation.md` — why hot-path state must be local, not DB-backed

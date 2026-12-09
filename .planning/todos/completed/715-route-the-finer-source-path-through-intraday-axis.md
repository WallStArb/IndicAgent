---
status: completed
objective: O3
priority: P3
filed: 2026-11-30
source: todo 708 simplify review (indicagent-de), review of 708r2 by indicagent-21 (findings 4 and 5); lead indicagent-ea ruling 2026-11-30, lead indicagent-e6 2026-11-30
---

# Route the finer-source path through IntradayAxis

## What

Todo 708 added `snapshot.IntradayAxis`, one intraday grid axis for a universe built in symbol chunks: sessions are every trading day of the data span, and slots are the times of day on at least half of the days with data. `build_target_panels` derives it once with `snapshot.intraday_axis` and passes it to every chunk. The finer-source path (`snapshot._finer_source`, plan 184-08) builds its own shared axis a second way. Its pass 1 reads every symbol's timestamps and closes (`_AXIS_SQL`) and keeps all of them in memory. `_chunk_grid` then builds each chunk with the `_AXIS` pseudo-symbol joined in and drops it afterwards. That leaves two mechanisms that both define the axis of a chunked build and have to agree.

## Scope

1. (708r2 review, finding 5: the two mechanisms agree today, same first and last day, so this is a simplification, not a fix.) `_finer_source` gets its axis from `snapshot.intraday_axis` (or the same keys pass over its own symbols and window), and each chunk is built with `build_grid(..., axis=...)`.
2. Delete `_AXIS`, `_AXIS_SQL` and `_chunk_grid` once nothing reads them.
3. One window object, not two `warmup_sessions` arguments (708r2 review, finding 4). `intraday_axis` and `build_panel` each take their own `warmup_sessions`, and nothing ties them together: `targets.build_target_panels` passes neither, so both are 0 today, but a caller who adds warmup to `build_panel` alone gets "a bar on ... lies outside the given intraday axis". Pass one window (scored start, end, warmup sessions) that both read, or derive the axis inside the call that fetches.
4. Keep the source grid's `valid` semantics. `_chunk_grid` takes `valid` from the full axis (any finite close across the universe), while `build_grid(axis=)` takes it from the chunk's own names. Decide which one `src_valid` and `closes_at` need, and keep that.

## Done when

- One axis mechanism serves both the target chunks and the finer sources.
- This changes finer-source bytes, so it needs its own repro run: `scripts.research.determinism.repro_frozen` bit-identical, or a methodology-change ledger entry naming the moved bytes and why.
- The unit suite exits 0, and an independent review converges.
- It runs when the heavy slot is free; it is not tied to any IC measure.

## Built (indicagent-21, 2026-12-01, wip/715; not landed)

- `_finer_source` takes its axis from `snapshot._universe_axis`, the pass `intraday_axis` now also uses (one `ANY($1)` DISTINCT read per chunk, each time with a finite-close flag). `IntradayAxis` gains `live` (keys with a finite close in some name: the source clock's `valid`, also taken by every chunk panel, as `_chunk_grid` did) and `window` (the fetch window the keys were read over). `_AXIS`, `_AXIS_SQL` and `_chunk_grid` are deleted. Scope 4: `src_valid` and the chunk panels' `valid` stay universe level, as before.
- Scope 3: `build_panel` refuses an axis read over another window ("the intraday axis was read over ..."), so the two `warmup_sessions` can no longer drift apart silently.
- Evidence of unchanged bytes: `tests/unit/research/test_finer_source_axis.py` compares the new grid with the old pseudo-symbol construction kept as an oracle (chunk sizes 1, 2, 5; a NaN close; an off-grid bar; the empty Wednesday; a row only NaN closes traded). Independent review: no material findings; its notes (the high/low `fields` path is not pinned by that test; an empty universe now gets a clear error) are addressed or accepted. `repro_frozen` covers 1d only, which this change cannot reach (the `IntradayAxis` code runs only for intraday), so it is owed as a gate, not as the proof.
- Landing constraint: `snapshot.py` is in the `ic_measure` job keys, so this lands only when no IC measure is running or resumable (after the new run's IC measure), then `repro_frozen` bit-identical on the landing head.

## Closed 2026-12-09 (indicagent-0f for lead 3e)

Landed in the 723 window (4a3a43525): `_finer_source` rides `IntradayAxis`, `_AXIS`, `_AXIS_SQL` and `_chunk_grid` are gone (grep of src and services empty on main 1282a6788), the new grid equals the old construction in `tests/unit/research/test_finer_source_axis.py`, the bytes move is in the methodology ledger, CI green. `repro_frozen` is vacuous while the frozen artifacts stay deleted (todo 746). The stale claim by indicagent-21 is released with the move.

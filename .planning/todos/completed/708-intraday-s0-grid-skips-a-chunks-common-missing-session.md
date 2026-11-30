---
status: completed
objective: O3
priority: P2
filed: 2026-11-30
source: indicagent-e0 review of the 1d grid fix (nit 2); lead indicagent-ea ruling 2026-11-30
---

# The intraday S0 grid skips a session no name of a chunk traded

## What

`snapshot.build_grid` makes the intraday session axis from the dates on which any symbol of the panel has a bar. The 1d axis was the same until the 1d grid fix of 2026-11-30, which made it every trading day of the panel's data span, after dry run A of the first 1d IC sweep died on it: the 7-name tail chunk (ZY ... ZZ) had no bar from 2013-03-18 to 2015-08-28, and `stack_grid` (`src/intelligence/measure/targets.py`) refused the chunk. A 5m or 15m IC measure stacks chunks of `infra.ic_measure.symbol_chunk_size` names the same way, so a sparse chunk whose names share a missing session is refused there too, and the run dies after its whole panel build. It cannot stretch a target, because intraday horizons stay inside a session, but it stops the measure.

## Done when

Before the first intraday IC measure: either the intraday session axis is every trading day of the data span (with no-data sessions as NaN rows, the slot-majority rule still counting only sessions with data, so slot selection does not move), or a measured check shows no 5m chunk of the intraday universe has a common missing session. A unit test reproduces a sparse intraday chunk with a common missing session. No intraday IC run happens before this lands.

## Notes

The 1d fix kept intraday unchanged on purpose (lead ruling 2026-11-30, no intraday IC runs then). Change the slot rule's denominator with care: adding no-data sessions to `len(sessions)` in the 50 percent rule would drop slots.

## Findings

- The fix took the first branch of the done-when: the intraday session axis is every trading day of the data span. `snapshot.IntradayAxis.from_keys` makes the sessions calendar-complete and keeps the slot rule's denominator at the days with data, so slot selection does not move. `build_target_panels` derives one axis per universe (`snapshot.intraday_axis`, a DISTINCT-timestamp pass read `symbol_chunk_size` names at a time) and builds every chunk on it, so `stack_grid` never meets a chunk that skipped a session or chose other slots. A day with no bar for any name of a chunk is a row of NaN.
- Tests: `tests/unit/measure/test_targets.py::test_a_sparse_intraday_chunk_stacks_with_the_missing_session_as_nan_rows` reproduces the sparse chunk. `tests/unit/measure/test_intraday_axis.py` covers the axis, the empty chunk (an all-NaN panel), no bars at all (a clear refusal, not a ZeroDivisionError in Panel), the refusal of an axis on a 1d grid, the universe pass, and its one log line.
- Lineage: a chunk panel's manifest records the axis it was built on (span, slots, sha256).
- Observability: `intraday_axis` logs one `snapshot.intraday_axis_built` line (timeframe, names, chunks, sessions, slots, wall seconds), none per chunk.
- Code keys: `targets.py` and `snapshot.py` are in ic_measure's job keys, so this lands after the IC measure on run 903dd334 and after the re-pin batch (landing runbook, flag 1).

Independent review of 708r2 fa2d40c8b by indicagent-21 (2026-11-30, `logs/lead/review-708r2-fa2d40c8b-by-21.md`; no correctness blocker; routing by lead e6):

1. The no-axis default of `build_grid` makes every intraday grid calendar-complete, including the research runner's panels and the finer sources, not only IC-measure chunks. A frozen book whose names have a day with no bar gains NaN rows there, which moves its bytes. Lead e6 runs `repro_frozen` on 708 alone before the combined head. If it is not bit-identical, the ruling (e6, 2026-11-30) is that the no-axis default keeps the pre-708 rows and calendar-complete applies only where an axis is passed (the IC-measure chunks). Outcome (lead e6, 2026-11-30): `repro_frozen` on bfde51be2 is bit-identical in 3 of 3 phases, but it covers 1d only. The check that settles it is the research_run spec_paths (checked 2026-11-30 22:15Z): all 16 completed and 8 failed specs are tf 1d and none has a finer source, so no recorded result sits on an intraday grid and calendar-complete moves no counted verdict. The no-axis default stays calendar-complete, the correct no_fill behavior for every intraday spec declared from now on, and the variant is dropped.
2. The branch carried no planning change: this section, the closure and todo 715 close it.
3. `intraday_axis` is a second full pass over the 5m bars before any panel is built, with no measured cost. It is measured under todo 709 before the first intraday IC measure.
4. The window is defined twice (`warmup_sessions` on `intraday_axis` and on `build_panel`). It is latent, since both are 0 today, and fails loudly if they differ. Folded into todo 715.
5. Two mechanisms build a shared intraday axis (`IntradayAxis` and `_finer_source`'s `_AXIS` pseudo-symbol). They agree today. Folded into todo 715.

## Closure 2026-11-30

Landed: <sha, filled at landing>. The follow-up is todo 715 (route the finer-source path through `IntradayAxis`, one window object), P3.

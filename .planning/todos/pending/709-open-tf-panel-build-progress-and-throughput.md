---
status: pending
objective: O3
priority: P2
filed: 2026-11-30
source: indicagent-3b, timing of 1d dry run A; lead indicagent-ea ruling 2026-11-30
claimable: true
claimed_by: indicagent-61
claimed_at: 2026-12-03T16:56:12+00:00
---

# open_tf builds its panels silently, and its throughput is unmeasured

## What

`services/ic_measure.py` `open_tf` builds every symbol chunk's panel (`build_target_panels`, chunks of `infra.ic_measure.symbol_chunk_size`) before the first cell is measured, and logs nothing while it does. Dry run A of the first 1d IC sweep (run be3a2921, 2026-11-29 14:40Z to 2026-11-30 00:30Z) wrote `config_service_loaded` and then nothing for 9 h 50 m until its fatal error, and its first attempt was silent for 9 h 47 m. Nobody watching could tell a slow read from a wedge, or say how far the build had got. Most of A's time was the lineage read that todo 701 fixed (pg_stat_statements on A: 208 calls, mean 131 s), but the build's throughput at the fixed code is not recorded anywhere, and every 1d sweep block and IC measure pays it in full before measuring.

## Done when

- DONE (2f24dbac1, 2026-11-30): `open_tf` logs one progress line per phase and `build_target_panels` one per panel: chunk index of total, first symbol, wall seconds and peak RSS. These lines go through structlog, never per row. The recorder's measure logs one line per feature block.
- The per-panel wall time at the current code is measured on the full 1d universe and recorded here. The 25-name RSS check of 2026-11-30 is the first data point.
- If the build is still a material share of a sweep block's wall time, the next cut is named with its measured cost: the build shared across blocks of one sweep, or the chunk reads parallelized.

## Measured 2026-12-03 (run 0380ad27, 1d recorder segment from 19:19Z; indicagent-61, `tools/ic_build_share.py --since 2026-12-03T19:19:00Z`, timing lines only)

Read at 21:2xZ with 8 of 15 blocks measured (the segment is unfinished; nothing below is extrapolated except the two labelled estimates).

- Panels: 258 of 258 built; per panel median 3.2 s, p90 3.6 s, sum 822.7 s; peak RSS 1,105 MB.
- Build total: 1,011.0 s (setup 50.6, target_panels 822.7, after_digests 14.1, feature_keys 112.4, tf_context 11.2). It runs once per recorder segment, so every block of the sweep shares it already.
- Measure: 5,655.0 s over 8 blocks, a mean of 707 s per block (block fetch sum 2,132.7 s of it).
- Share so far: 1,011 / (1,011 + 5,655) = 15.2% of the segment's wall time.
- Estimate, 1d at 15 blocks: 1,011 / (1,011 + 15 x 707) = 8.7%. Not material: the build is already shared across blocks, so the remaining cut (parallel chunk reads) saves at most about 14 min per 1d sweep.
- Estimate, 5m (not measured; linear in rows): the 5m tier holds 38.8% of universe name-dates (404,814 of 1,042,561 `universe_membership` rows; 5,192 of 12,857 names) at about 78 bars per session, so about 30 times the 1d rows: a panel build near 30 x 823 s = about 6.9 h, before the `snapshot.intraday_axis` pass, which may roughly double the read (708r2 finding 3). If that holds, the 5m build is material and the cut to measure first is the intraday axis from min/max plus the calendar; the real number comes from the first 5m segment's `snapshot.intraday_axis_built` and `measure.panel_built` lines.

## Notes

`services/ic_measure.py` is in the writer and re-pin closures. Edit it only when no run that imports it is live or resumable. The logging change landed on main with 2f24dbac1 (job keys moved, `rebuild_code_key` unchanged); it must stay frozen from dry run A through the recording. What is left is the measurement, which reads the new lines in dry run A's log: no code edit, so nothing else here waits on a re-pin.
- Todo 708 adds a second pre-build pass (`snapshot.intraday_axis`, SELECT DISTINCT timestamp per chunk over `market_data_ohlcv_tradeable`). On the compressed 5m hypertable it decompresses the rows `build_panel` reads again, so it may roughly double the 5m read (708r2 review by indicagent-21, finding 3; lead e6 ruling 2026-11-30). Its wall time on the 5m tier is measured here, from its `snapshot.intraday_axis_built` line, before the first intraday IC measure. A cheaper path if it is material: sessions from min/max plus the calendar, with only the slots needing the scan.

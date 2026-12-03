---
status: completed
objective: O3
priority: P2
filed: 2026-11-30
source: indicagent-3b, timing of 1d dry run A; lead indicagent-ea ruling 2026-11-30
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

## Measured 2026-12-03, 5m (indicagent-61, lead e2 lane; code a51cca9b8, read-only, statement_timeout 120 s)

The 5m estimate above was far too high. One median-sized 50-name chunk of the 5,192-name tier (chunk 60 of 104, MQ, chosen by history length), full window 2003-09-10 to oos_start:

- `snapshot.intraday_axis` scan: 7.8 s cold (chunk 60); 5.7 s after its panel (chunk 59). The SQL is most of it (3.7 s cold on chunk 58), the Python key merge about 1.3 s.
- `build_panel`: 17.4 s after the axis read (chunk 60), 14.9 s cold (chunk 59); cache moves it little.
- Axis share 31 to 36 percent of the build. Scaled over 102 chunk-equivalents: axis about 13 min, panels about 23 to 30 min, so a 5m build is about 40 min, not 6.9 h.

Cut: parked, not stacked (lead e2 ruling 2026-12-03). `calendar_axis` (sessions from two one-day edge probes, slots from the regular-session grid) is commit c3c163c84 on `wip/709-calendar-axis`, off a51cca9b8. It equals the scanned axis on chunks 60 and 6 and builds a byte-identical panel (content hash d1a443d92fb4e5a6), at 0.2 to 0.7 s for the whole axis. The absolute saving is about 13 min per 5m build, under an hour across the intraday record and measures, against an 8-day intraday stage; carrying a new code path, a second repro and a review cycle onto the critical path for it fails materiality. It lands in a later key move only if the real intraday runs show the build is material, judged from their `snapshot.intraday_axis_built` and `measure.panel_built` lines.

Off-grid drop (lead e2 ruling 2026-12-03): `build_grid` keeps an intraday bar only when its New York time of day is an axis slot and counts the rest in the manifest's `dropped_off_grid_bars`, which nothing reads, at the scanned axis too (a51cca9b8), not only under the parked calendar axis. Measured before the tier load: 0 of 8,119,219 5m bars on chunks 60 and 6. Gate: runbook B1d sweeps all 104 chunks after the tier load (`logs/lead/offgrid-sweep-a51cca9b8.py`, pass rule zero dropped, a STOP holds the scope-all arm). The loud refusal in `build_panel` (dropped > 0 on the intraday target path) lands with `wip/709-calendar-axis` in a later key move, not in batch 723.

## Notes

`services/ic_measure.py` is in the writer and re-pin closures. Edit it only when no run that imports it is live or resumable. The logging change landed on main with 2f24dbac1 (job keys moved, `rebuild_code_key` unchanged); it must stay frozen from dry run A through the recording. What is left is the measurement, which reads the new lines in dry run A's log: no code edit, so nothing else here waits on a re-pin.
- Todo 708 adds a second pre-build pass (`snapshot.intraday_axis`, SELECT DISTINCT timestamp per chunk over `market_data_ohlcv_tradeable`). On the compressed 5m hypertable it decompresses the rows `build_panel` reads again, so it may roughly double the 5m read (708r2 review by indicagent-21, finding 3; lead e6 ruling 2026-11-30). Its wall time on the 5m tier is measured here, from its `snapshot.intraday_axis_built` line, before the first intraday IC measure. A cheaper path if it is material: sessions from min/max plus the calendar, with only the slots needing the scan.

## Closed 2026-12-03 (indicagent-61)

Every done-when item is met. The progress lines are on main (2f24dbac1). The full-universe 1d per-panel time is measured above: median 3.2 s, build 8.7 percent of a 15-block sweep, not material. The 5m build is measured at about 40 min. The next cut is named and parked by ruling. The parked calendar axis and the off-grid refusal are now checklist lines in todo 723, under "Deferred past the batch". Runbook step B1d gates the off-grid drop until that refusal lands.

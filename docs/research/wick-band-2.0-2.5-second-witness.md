# The 2.0-2.5x wick band has no second witness in the vendor's own tape (stub)

Status: stub 2026-12-18. Measurement complete 2026-11-09 (todo 595 lane, `.planning/todos/completed/595-wide-wicks-2x-to-2-5x-need-a-second-witness.md`); no rule landed and the scripts stayed in scratch. The full prior text is in git history: `git log --follow -- docs/research/wick-band-2.0-2.5-second-witness.md`; last full commit `09885c4d3`. Related: todo 594 (`isolated_wick` rule, commit `aff4f022c`).

## Measured

- Band: the larger of `high / max(open, close)` and `min(open, close) / low` in [2.0, 2.5] with neighbourhood span under 1.5, on `market_data_ohlcv_tradeable` 1d: 60 bars, matching the todo 595 table exactly. Labels from that todo: 29 bad prints, 15 market-event bars, 7 flash-crash bars, 9 low-priced or fallback rows unlabeled. Three named bad prints sit below the 2.0 floor (IWM 2009-12-23 at 1.774, CSCO 2007-02-14 at 1.968, LNG 2005-09-01 at 1.957).
- Witness A, the day's 5m path: 34 of 60 band days have 5m bars. On every covered day, both classes, the 5m path contains the 1d extreme exactly, in one bar (33 of 34 at run 1, SIRI 2008-12-04 at run 2). Real crash extremes look as much like one-bar spikes as bad prints. Fake extremes are real rows in `ohlcv_raw` (IWM 2006-06-15 20:05 UTC 5m low 33.36), because 1d, 5m and raw all derive from the same vendor tape. A second vendor exists only from 2016 and aggregates the same consolidated tape (DFTX 2019-04-22: two vendors agree on a questionable print).
- Witness B, next-day confirmation: no bar in any class trades back through its wick extreme (0 of 29 bad, 0 of 15 event, 0 of 7 flash, 0 of 9 low-priced), and nearly all trade through the day's close (28, 14, 7, 7). No cut separates the classes.
- Confusion matrix: witness A as specified clears every covered bad print (18 of 18) and tightening to run 2 or more fires on nothing; witness B's rejection arm is empty and its continuation arm does not separate. No threshold gives a usable quadrant.

## Proposal

No scrub rule for the 2.0 to 2.5 band; keep the 2.5 floor of `isolated_wick`. Doing nothing leaves 32 known bad prints served (29 in the band plus the three below the floor) and quarantines no real bar. Extending the floor to 1.75 adds 44 rows, captures the three named bads, and also flags 4 known real event-date bars (IWM and TRMB 2008-09-19, ERIE 2008-10-10, HCA 2015-08-24); rejected. A real second witness needs an independent tape (a second vendor's consolidated 1d before 2016, or sub-5m granularity; neither was held), and second-vendor agreement is necessary, never sufficient. `busted_trade_window` and the known-event labels remain the only handles for the 2008-09-19 and 2010-05-06 extremes.

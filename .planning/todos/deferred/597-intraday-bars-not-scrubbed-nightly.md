---
status: deferred
gate: "the first forward-span read (todo 650); the 770 loads are scrubbed there"
priority: P2
filed: 2026-11-05
source: lead (indicagent-4d), from the todo 594 landing (aff4f022c)
---

# New intraday bars are not scrubbed nightly; quarantine rules only reach them on a manual pass

## What

The `isolated_wick` and `busted_trade_window` rules (migration 580) and the older scrub rules run
on 1d through the nightly daily derivation, but nothing runs the scrub on new 5m/15m/1h bars:
the 594 flags came from a manual `ops_scrub_historical_pass.py` run. A bad intraday print
captured tonight is served by `market_data_ohlcv_tradeable` until someone runs the pass. D7's
`isolated_wick` count reports it, but D7 is detection, not prevention.

Also open from 594: two adjacent bad prints widen each other's neighbour span, so both stay
served (CORT 2007-09-11). Measure how many such pairs exist before deciding whether the rule
needs a pairwise form.

## Decision (lead)

The grid derivation timer (`indicagent-bar-derivation-grid`, after the Alpaca nightly) runs the
scrub on the 5m bars it touched and the 15m/1h bars it derived, through the same bar_scrub path,
before the tradeable view serves them. One code path for every timeframe; no second scrub
service.

## Done when

A bad intraday print inserted into a test fixture is flagged by the nightly path in the
integration test; the adjacent-pair count is measured and either handled or recorded with its
number.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-05, P1. The 594 rules reach 1d nightly but new 5m/15m/1h bars are scrubbed only by a manual pass, so a bad intraday print is served until someone runs it; the grid derivation timer runs the scrub on what it touched. Also measure adjacent bad-print pairs (CORT 2007-09-11).

## The 2.0 to 2.5 wick band: measured, no rule (2026-11-09, todo 595 lane)

1d bars on `market_data_ohlcv_tradeable` whose larger of `high / max(open, close)` and `min(open, close) / low` is in [2.0, 2.5] with neighbourhood span under 1.5: 60 bars (29 bad prints, 15 market-event, 7 flash-crash, 9 low-priced or fallback unlabeled). Proposal taken: no scrub rule for the band; `isolated_wick` keeps its 2.5 floor.

- The day's 5m path is no second witness: 34 of 60 days have 5m bars and on every one, bad and real alike, the path contains the 1d extreme exactly, in one bar. 1d, 5m and raw derive from one vendor tape (the fake IWM 2006-06-15 low is a real `ohlcv_raw` row); the second vendor starts in 2016 and aggregates the same consolidated tape.
- Next-day confirmation separates nothing: no bar in any class trades back through its wick extreme (0 of 29, 15, 7, 9) and nearly all trade through the day's close (28, 14, 7, 7).
- A 1.75 floor was rejected: it adds 44 rows, catches the three known bad prints below 2.0 (IWM 2009-12-23 1.774, CSCO 2007-02-14 1.968, LNG 2005-09-01 1.957) but flags 4 real event-date bars (IWM and TRMB 2008-09-19, ERIE 2008-10-10, HCA 2015-08-24).
- Left standing: 32 known bad prints are served (29 in the band, 3 below it). `busted_trade_window` and known-event labels are the only handles for the 2008-09-19 and 2010-05-06 extremes. Reopens with an independent tape (a second vendor's consolidated 1d before 2016, or sub-5m data); vendor agreement is necessary, never sufficient.

Full text: `git show 9bc8020be:docs/research/wick-band-2.0-2.5-second-witness.md`.

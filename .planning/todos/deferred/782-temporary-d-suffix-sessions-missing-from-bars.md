---
objective: O1
gate: "todo 650's identity work is done"
priority: P2
filed: 2026-12-14
source: todo 770 32-name checks, senior dev 0f15f1
claimable: false
---

# Sessions traded under Nasdaq's temporary D suffix are missing from the bars

## What

After some reverse splits and reorganizations a name trades for about 20 sessions as TICKER+D. No
`ticker_event` span covers that ticker, so the loader skips those sessions and canonical 1d has a
hole. ASML 2007-10-01 to 10-26 (20 sessions, ASMLD) and GPRE 2008-10-15 to 11-07 (18, GPRED) are
two of them.

A scan of the Massive day files (runs of 9 to 25 sessions, base ticker absent, 1d present on both
sides) finds 44 runs and 847 missing sessions; 10 runs (9 names, 193 sessions) fall in universe
member years: PEIX, IAC, ETFC, CTIC (two), CRAY, BANR, ATVI, ASML, AMCC. Shorter, longer and edge
runs are not counted, and a D ticker that is a different security is not excluded name by name.

## Materiality

A 20-session hole is small against the panel, so P2. Several of these names also carry the
unrecorded split at the same date (todo 781), which is the material part. 5m: ASML 2007 is a tier
month and is expected to keep failing slot_coverage after the 32-name load (inferred).

## Next

With todo 781: add the D-ticker spans for the member-year runs and load them. A 1d write moves the
inputs of run 8432096a, so it waits for the 771 recheck and the slot K replays.

Todo 781's pin check needs five of these loaded: ETFC 2010, CTIC 2007 and 2011, FNSR 2009 and ROSG 2011. The last
two are outside the member-year list above: ROSG's run has no member year, and the scan missed FNSR because its
FNSR span already stops at 2009-09-30, so only three D sessions fell inside a span.

## Merged from todo 793 (2026-12-23): Rename-month holes: trace the predecessor tickers into the 1d identity chain

rename-month list (WYND, DAY, XIFR) and predecessor-ticker load

Full text: `git show 204020db2:.planning/todos/pending/793-rename-month-tracing-from-predecessor-tickers.md`.

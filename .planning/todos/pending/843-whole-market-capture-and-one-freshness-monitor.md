---
objective: O2
status: pending
priority: P1
filed: 2026-12-24
source: owner requirement 2026-12-24, relayed by the lead; design from a read-only check of disk, database, units and vendor pages the same day
owner: lead
claimable: false
---

# Capture every listed security, and one monitor that says when a dataset is late

Owner 2026-12-24: "we should have as part of the data layer retrieval - making sure its up to date - and we should be
getting data for all valid securities at the time not just 1500"; "data should be pulled and stored for all valid
securities that are listed/traded during that period". Compute may run on a subset.

This todo owns the capture rule, the reference cadence and the monitor. The bar feed stays in
[650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md), splits in
[649](649-splits-after-the-massive-seam-need-a-detector.md), the dated pulls in
[836](836-dated-massive-pulls-before-the-plan-ends.md), the tapes in
[830](830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md).

## Capture rule

1. Whole market: every security the vendor lists or prints on a date is captured for that date, dead names included.
   `instruments.is_active` never limits a capture. It stays a compute and trading flag.
2. Raw first: the vendor's answer is stored as served, dated, with its sha256, before anything parses it. For bars
   that store is the day and minute files; for reference data the dated capture directories, then `reference_raw`.
3. Point in time: a new capture gets a new date and never overwrites an old one. Tickers map to securities by the
   ticker list and `ticker_event` span of that date, never by today's list.
4. Compute is a separate selection: `ohlcv_raw` holds the names the identity map places, 5m in the database stays
   `tier_5m` (ruling 2026-12-23), and `universe_membership` picks what is tested. The minute files already hold every
   name, so this meets the requirement without loading whole-market 5m.
5. A name that cannot be mapped is counted and listed, never dropped quietly. An absent answer is unknown, never zero.

## State on 2026-12-24

| Dataset | Source and universe | Cadence wanted | Freshness check | What exists | Gap |
|---|---|---|---|---|---|
| Bars 1d | Massive day files, whole market (12,614 rows on 12-22) | nightly | file for each NYSE session; loaded names against file tickers | files through 12-22; nightly built | no scheduled feed: Alpaca timer disabled, Massive units not installed. Newest Massive raw 1d is 11-30; Alpaca raw ends 12-23, active names only |
| Bars 5m | Massive minute files, whole market on disk; `tier_5m` in the database | nightly | same, against the tier list | files through 12-22 | newest Massive raw 5m is 12-03; 5m catch-up is 650 part C |
| Ticker identity | Massive tickers active and delisted, details, events | list daily; details and events weekly | capture age; unmapped tickers in the day file | six dated captures on disk, 11-10 to 12-19 | `reference_raw` holds only 11-10; no schedule; new listings and renames get no span; 13 active names have none (650) |
| Splits | Massive splits, whole market | daily | capture age; ex-dates with no `corporate_action` row | same captures; `ops_massive_split_gap`; the split auditor | the auditor reads the Alpaca feed and active names only; 215 splits since 11-16 unrecorded (650) |
| Dividends | Massive dividends, whole market; Yahoo as witness | daily | capture age; claim end per payer | same captures; Massive coverage claims for 14,295 symbols, last run 11-21; Yahoo nightly for 1,529 | Massive writer is run by hand on the 11-10 capture; a name with no event has no claim, so a non-payer reads unknown |
| Statements, ratios | Massive, per ticker | weekly while entitled | capture age; tickers answered against tickers asked | captures through 12-19, raw files only | no schedule; not in the Starter plan |
| Float, short interest, short volume | Massive, per ticker | float weekly; short interest every two weeks; short volume weekly | same | same | no schedule |
| Filings text | Massive 8-K text, 10-K sections | weekly | capture age; newest filing date | 11-26, 12-08 and 12-19 captures | no schedule |
| Earnings dates | derived from 8-K item 2.02 | after filings | none yet | parser and table are deferred (742) | text covers 2010 to 2012 and 2020 on only; stays deferred, the raw text is what must not be missed |

## What the plan change means

The vendor's pages, read 2026-12-24:

- [Day](https://massive.com/docs/flat-files/stocks/day-aggregates) and
  [minute](https://massive.com/docs/flat-files/stocks/minute-aggregates) flat files: Starter included, 5 years of
  history, end of day, updated at 11:00 New York for the previous day. Advanced serves all history from 2003-09-10.
- [Tickers](https://massive.com/docs/rest/stocks/tickers/all-tickers),
  [splits](https://massive.com/docs/rest/stocks/corporate-actions/splits),
  [dividends](https://massive.com/docs/rest/stocks/corporate-actions/dividends),
  [short interest](https://massive.com/docs/rest/stocks/fundamentals/short-interest),
  [float](https://massive.com/docs/rest/stocks/fundamentals/float) and
  [8-K text](https://massive.com/docs/rest/stocks/filings/8-k-text): Starter included.
- [Income statements](https://massive.com/docs/rest/stocks/fundamentals/income-statements): Starter not included;
  Advanced or the Financials & Ratios add-on ([29 dollars a month](https://massive.com/pricing)).
- Not checked: balance sheets, cash flow, ratios, short volume, ticker events, 10-K sections. Probe them on the first
  day of the new plan.

So a move to Starter keeps bars, identity, splits and dividends alive, and the statement in the 650 plan that no new
spans arrive after 2027-01-09 holds only if the plan is cancelled. Day files older than five years can no longer be
fetched again on Starter, so the copy on disk becomes the only source.

## Freshness monitor

One check in `services/bar_reconciliation_audit.py`, which already runs on a timer apart from any capture job. A check
inside the capture job stops reporting when the job stops, which is today's state: `DataCaptureBehind` reads a 26 h
window and goes silent.

- Input: one APR JSON list of datasets, each with source, cadence and allowed lateness. No table, no new service.
- Bars, per session and timeframe: file present, then `file tickers = loaded + out of tier + identity-excluded +
  unmapped + failed`. Every term is reported and a remainder is a failure. The denominator is the day file, not the
  active names. A session is late only after 11:00 New York the next day plus the allowed lateness.
- Reference, per endpoint: age of the newest complete capture against its cadence; units asked against units answered
  (from the capture manifest); newest capture on disk against newest in `reference_raw`.
- Missing is a failure, never a zero or a skipped series.
- Output: `data_capture_sessions_behind` and `data_capture_coverage_ratio` for bars, moved here from the Alpaca nightly,
  and one new gauge, capture age per endpoint. A structured log line names what is missing.
- Alerts: the existing `DataCaptureBehind` and `DataCaptureCoverageLow`, one rule for reference age, and an
  `absent_over_time` rule on the audit's own completion, as `SplitFeedAuditorMissed` does.
- Delete first: the Alpaca nightly's units, gauges and missed-run alert, once 650 part C retires that feed.

## Steps, by deadline

Before 2027-01-09, files only, no database writes:

1. Disk floor, now. The commands in 836 pass `--min-free-gb 700` and the disk has 682 GiB free with a tape pull still
   running, so the weekly pulls and the January capture refuse to start. Free space or set a lower floor with its
   reason; the tool's default is 100.
2. Weekly day and minute pulls with `--verify` (836), the last one close to the deadline.
3. Owner decision by 2027-01-06: move to Starter, and with or without the financials add-on.
4. Second reference capture 2027-01-06 and filings (836), complete for statements above all.
5. Full `--verify` of the day and minute archive back to 2003, and a checked second copy, before the old years stop
   being downloadable.

Then, with no vendor deadline:

6. Build the monitor. Files and existing tables only; it can run in report mode before the nightly is installed.
7. Schedule the reference captures through the existing capture tool: list endpoints daily, per-ticker endpoints
   weekly (333,560 pages in the 12-19 capture, so not nightly). Files only until step 8.

After the 442 counted run is read:

8. Load the captures since 11-10 into `reference_raw` with `services/reference_raw_writer.py`, in date order, then
   extend `ticker_event`.
9. 650 part C: splits, source policy, derivation, 5m catch-up, install the Massive nightly.
10. Point the split auditor at the Massive split captures and every mapped name.
11. Run the Massive dividend writer nightly on the newest capture, for every mapped name.
12. Non-payers: propose a rule, with a review, that a name in the ticker list on both ends of a span and with no event
    in a complete dividend capture is a known non-payer for it. Test it on the names Yahoo also covers. Until it is
    adopted they stay unknown.

## Waits for the 442 read

- Every canonical `market_data_ohlcv` write, the source policy, split rows, and the timer changes around derivation.
- `ticker_event`, `reference_raw`, `dividend_events` and `dividend_event_coverage` writes. Whether the pinned run reads
  each of these was not traced, so they wait; an earlier load needs that trace first.
- One exception already ruled: the 1d raw catch-up (650 part B), only on a dry run that shows zero change before 11-16.

## Done when

- [ ] The archive to the last served session is verified, with a checked second copy.
- [ ] Every row in the state table has a schedule and a passing check, or a written reason it has none.
- [ ] A session with a missing file, and a stopped capture timer, each raise an alert in a test.
- [ ] The nightly report shows the bar identity adding up with no remainder.

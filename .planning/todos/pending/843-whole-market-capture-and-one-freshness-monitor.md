---
objective: O2
status: pending
priority: P0
filed: 2026-12-24
source: owner requirements 2026-12-24, relayed by the lead and the chief of staff; read-only check of disk, database, units and vendor pages the same day
owner: lead
claimable: false
---

# Capture everything Massive serves for every symbol, and one monitor that says when a dataset is late

Owner 2026-12-24, relayed by the chief of staff: "data should be pulled and stored for all valid securities that are
listed/traded during that period"; "we want complete data across all symbols" we have from Massive, not just the ones
we care about now; "we should make sure our massive data is up to date"; "we need 10q". Compute may run on a subset.

This todo owns the capture rule, the gap table, the reference cadence and the monitor. The bar feed stays in
[650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) (splits included), the dated pulls under "Dated pulls before the plan ends" below, the tapes in
[830](830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md), dividend repair in the
[dividend plan](../../../docs/plans/2026-12-24-dividend-data-fix.md).

## Short answers to the owner's questions

- Do we have all symbols? For bars and the per-ticker reference data, yes: every ticker Massive lists, dead ones
  included. The 1,500 is what the database and compute use, not what is on disk.
- Dividends? The raw Massive feed is saved for the whole market. The open problem is unknown dividends on names marked
  inactive, which another copy of the same feed does not fix (dividend plan).
- Earnings? No earnings calendar: that feed answers 403 on our plan. Statements are saved. Earnings dates can be
  derived from 8-K item 2.02, but Massive's 8-K text has a hole from 2013 to 2019.
- Why no 10-Q? Massive serves 10-K sections only. It lists 10-Q filings, with SEC links, in an index we never pulled.
  The text has to come from the SEC. Numbers from 10-Qs are already in the quarterly statements where Massive has them.
- Do SEC pulls save to file, in the same format? No SEC pull is built. When it is, it must save files first, with the
  same manifest (design below).
- Do rules, plans or code need to change? Yes, a small set, listed under "What changes".

## Data layers

One direction, each layer rebuildable from the one before ([layer map](../../../docs/foundation/layer-map.md)):

| Layer | Holds | Scope |
|---|---|---|
| 1. Served files | the vendor's answer byte for byte, plus a manifest line: url without the key, status, bytes, sha256, fetch time | every symbol the vendor serves |
| 2. Raw tables | `ohlcv_raw`, `reference_raw`: the same answers, queryable, with revisions | names the identity map places; the rest counted |
| 3. Selected tables | `market_data_ohlcv`, `corporate_action`, `dividend_events`, `ticker_event` | one chosen value per fact, with its rule |
| 4. Compute | `universe_membership`, `tier_5m`, features | the tested subset |

Rules:

1. Layer 1 is never limited by `instruments.is_active`, by membership or by what a test needs today.
2. Nothing is parsed before it is stored. An API that Massive serves without a ticker filter is pulled whole, so a row
   whose ticker we do not know is kept too.
3. A new capture gets a new date and never overwrites an old one. This matters most for statements: Massive overwrites
   restated values without notice, so dated captures are the only record of what was known when.
4. Tickers map to securities by the ticker list and `ticker_event` span of that date, never by today's list.
5. Raw 5m, and canonical 5m, 15m and 1h, hold every name the identity map places (owner 2026-12-26 and 2026-12-31, STATE
   "Load all names"; replaces the 2026-12-23 `tier_5m` limit). 15m and 1h are derived from the stored 5m. Features and
   quality gates may stay on `tier_5m`; loading and derivation may not. The load still owed is [857](857-load-all-names-and-keep-the-identity-map-current.md)'s.
6. A name that cannot be mapped is counted and listed. An absent answer is unknown, never zero.
7. File format follows the source: Massive flat files stay `csv.gz`, REST pages `json.gz`, SEC bodies as the SEC sends
   them, gzipped. The manifest is the same for all of them. SEC files go under `data/sec/`, beside `data/massive/`.

## Gap table, 2026-12-24

Counts are read from the files and manifests on disk. "Est." is an estimate, not a measurement. Plan facts are from the
vendor's pages, not probed. Sizes are compressed. Ticker keys are ticker plus delisting date, 37,104 in the 12-24 capture.

### Saved

| Data | Symbols served and saved | Newest | One more capture | Gap |
|---|---|---|---|---|
| Day and minute bars | whole market, 5,860 sessions from 2003-09-10 | 12-23 | 85 GB held; under 1 GB a week | no scheduled feed; Massive rows in `ohlcv_raw` stop at 12-23 (1d) and 12-03 (5m), and the Alpaca nightly covers active names only (650) |
| Ticker lists, overview, events, IPOs | all 37,104 keys asked; events answers for 13,864, overview 36,602 | 12-24 | with the row below | no schedule; `reference_raw` holds only 11-10 |
| Splits, dividends | whole market, unfiltered | 12-24 | about 0.1 GB, minutes | no schedule; 216 splits unrecorded in the database (650) |
| Statements (income, balance, cash flow) | all keys asked; 10,377, 10,343 and 10,325 answer | 12-24 | about 0.5 GB | asked by ticker only, so rows under an unknown ticker are missed; see below |
| Ratios, float | 5,024 and 6,114 answer | 12-24 | small | ratios start 2026-11-24 and float is current only: no history unless we keep capturing |
| Short interest, short volume | 24,388 and 17,704 answer | 12-24 | about 0.5 GB | vendor history starts 2017-12-29 and 2024-02-06 |
| All per-ticker reference together | | 12-24 | est. 1 to 1.5 GB, 47 to 94 min | 12-24 `--verify`: 0 defects |
| 10-K sections, risk factors, 8-K text | whole market by filing month | 12-19 | 6.7 GB, 46 min | 8-K text has nothing for 2013 to 2019 |
| News | whole market, from 2016-06 | 12-19 | 0.24 GB, 2 min | none |
| Treasury yields, inflation, labor market; conditions, exchanges, ticker types, holidays | not per symbol | 12-08 | tiny | one refresh |
| Related companies | 13,781 active tickers | 12-08 | tiny, 10 min | one refresh |
| Options contract list | whole market, no prices | 12-08 | 0.5 GB, 14 h | one refresh, lowest priority |

### Not saved, or only in part

| Data | Saved | Size and time to close | Plan that serves it |
|---|---|---|---|
| Statements as one whole table, no ticker filter | none | est. under 1 GB, under 1 h: about 425,000 income rows at up to 50,000 a page | Advanced or the financials add-on |
| SEC filing index: every form type, 10-Q included, with links | none | unknown; est. 1 to 3 GB, hours | all |
| Form 3 and Form 4 insider filings | none | unknown; est. 1 to 3 GB, hours | all |
| Insider activity and insider holdings | none | unknown; est. under 1 GB, hours | all |
| 8-K disclosures by category; disclosure and risk category lists | none | unknown; est. under 1 GB, hours. May fill part of the 2013 to 2019 hole | all |
| 13-F institutional holdings | none | unknown, likely the largest: est. 5 to 30 GB, up to a day or more at 1,000 rows a page | all |
| Funding conditions (economy) | none | tiny | not checked |
| Forex daily bars | 139 of 1,305 pairs | tiny, 4.2 h at the vendor's 13 s spacing | two-year window that rolls, so early days are lost daily |
| Crypto daily bars | 0 of 625 pairs | tiny, 2.3 h | same |
| Open and close trades, every name | 132 of 402 planned sessions | 220 to 320 GB more, ends about 12-26 (830) | Developer or Advanced |
| Full trades | 93 session files | whole history 4.1 TB: does not fit | Developer or Advanced |
| Full quotes | 33 session files, to be replaced by a per-minute summary (830) | none: no new quote pull or storage unless a named cost check needs one (owner and lead 2027-01-01) | Advanced |
| 10-Q text | none | not from Massive; SEC section below | n/a |

Not available to us: the Benzinga feeds, indices and options snapshots answer 403, and so did TMX corporate events. ETF
Global and Fable were not probed. Live snapshots, last trade and technical indicators are not pulled: they are current
views or arithmetic on bars. Options price history needs millions of requests.

### Missing quarterly statements

In the 12-24 capture 9,258 of 37,104 keys have quarterly income, 6,362 of them matching a ticker on the 13,274-name
active list. Funds, warrants and units file no 10-Q, so the rest is not all gap. An approximate ticker match on our universe
found any quarterly row for 1,286 of 1,509 active and 3,983 of 11,348 inactive names (unverified). The whole-table pull
settles it: a missing name that appears there is a matching fault of ours, one that does not is a vendor gap. Statements
start in 2009, so earlier deaths have none.

### Disk

683 GB free at 14:20. The tape pull needs 222 GB more at its measured rate, 317 GB on the 830 projection, so it ends
with 366 to 461 GB free. The low end touches its own 370 GB floor. Pulls then stop at 300 GB (dated pulls below), which leaves 66 to
161 GB. Known repeats take about 10 GB and the new Massive families an estimated 10 to 40 GB. They fit on those
estimates, and the budget cap below holds if they are wrong. The old narrow tape windows free 39 GB once 830 verifies
the wide copy. ubuntu2's free space was not checked; check it first.

## What the plan change means

Per the vendor's pages, read 2026-12-24:

- Lost without Advanced: statements (unless the [29 dollar add-on](https://massive.com/pricing)), quotes, and trades
  below Developer. Starter keeps [day](https://massive.com/docs/flat-files/stocks/day-aggregates) and
  [minute](https://massive.com/docs/flat-files/stocks/minute-aggregates) files for five years only, so for older ones
  the copy on disk becomes the only source.
- Kept on every Stocks plan: short volume, the filing texts, and all the uncaptured filing families, for example the
  [index](https://massive.com/docs/rest/stocks/filings/index),
  [Form 4](https://massive.com/docs/rest/stocks/filings/form-4) and
  [13-F](https://massive.com/docs/rest/stocks/filings/13-f-filings). Starter also keeps tickers, splits, dividends,
  short interest and float.
- Not checked: ratios, ticker events, funding conditions.

Owner 2026-12-26 (relayed by the chief): "we have the cheap 29 data plan still", and to which plan it is, "stocks".
So plan on a Stocks Starter feed after 01-09 (news included, per the vendor's news page); neither the date of the change nor
our key's entitlement is verified. Probe both after the change. Statements, quotes and trades still end with Advanced.

So the filing families are not strictly lost on 01-09. Capture them before it anyway: the Starter entitlement is unverified,
our entitlement is not probed, and a lower plan may be slower.

## 10-Q and the SEC

Source order: the Massive index first (which 10-Qs exist, filed when, at which link), then the SEC for the content.
The SEC is free and has no deadline, so it must not compete with the Massive pulls.

1. Two SEC bulk files, rebuilt nightly: [company facts and submissions](https://www.sec.gov/search-filings/edgar-application-programming-interfaces).
   They hold every reported number with its filing, and each filer's history. Est. a few GB. This also fills
   quarterly numbers Massive lacks, and shows the value as first filed.
2. The 10-Q documents, from the index links. Est. 60 to 150 GB compressed, so not before the tape space is settled.
   Size one quarter first.

The owner approved the SEC source on 2026-12-24 ([845](../deferred/845-10q-text-from-the-sec.md)). Still needed: a contact email for
the request header. Never use a personal address found in the repo or git config.

## What changes

- `massive_final_capture.py`: add families for the index, Forms 3 and 4, insider activity and holdings, 8-K disclosures,
  category lists, 13-F, funding conditions and the whole-table statements. Same manifest, budget and verify code.
- Ruling: the lead's 2026-11-15 "no filings capture from Massive" (todo 600) gives way to the owner's words today.
- No schema change is needed for files. Loading any new family into the database waits for a consumer.

## Freshness monitor

One check in `services/bar_reconciliation_audit.py`, which already runs on a timer apart from any capture job. A check
inside the capture job stops reporting when the job stops, which is today's state: `DataCaptureBehind` reads a 26 h
window and goes silent.

- Cadence wanted: bars nightly; ticker lists, splits and dividends daily; overview, events, statements, ratios, float,
  short interest, short volume, news and filings weekly; the small lists monthly.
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
- Keep the Alpaca nightly (owner 2026-12-25, both feeds); move only its two gauges to this check.

## Steps, by deadline

Before 2027-01-09, files only, no database writes. One stream at a time, `--min-free-gb 300`, and a `--budget-gb` on
every new family (the final capture tool defaults to a 400 GB floor and a 250 GB budget, both wrong here).

1. Now, while the tape runs: add the new families with tests and a review. Then, once the tape ends (about 12-26), probe
   one page of each and size one month.
2. Statements as whole tables, all three. First, because they are what the plan change takes away.
3. Forex and crypto daily bars, 6.5 h. The early days roll off daily.
4. Filing index, Forms 3 and 4, insider activity and holdings, 8-K disclosures, category lists, funding conditions.
5. 13-F last, budget 40 GB. If the one-month size says it will not fit, take the newest years first and record the cut.
6. Owner by 2027-01-06: the plan is Stocks Starter (above); still open is the financials add-on.
7. 2027-01-06: the full reference capture, news and filings (dated pulls below), and the whole-table statements again. Refresh related
   companies, the economy series and the small lists. Refresh the options contract list only if time remains.
8. Weekly day and minute pulls with `--verify` (dated pulls below), the last one close to the deadline.
9. `--verify` on every capture, the bar archive back to 2003 included, and the same check on the ubuntu2 copy after the
   last pull. On 2026-12-24 the bars passed through 12-23 here and through 12-22 there (dated pulls below).

Then, with no vendor deadline (SEC work starts when the owner has given the contact email):

10. Build the monitor. Files and existing tables only; it can run in report mode before the nightly is installed.
11. Schedule the reference captures through the existing capture tool: list endpoints daily, per-ticker endpoints
   weekly (333,560 pages in the 12-19 capture, so not nightly). Files only until step 12.

After the 442 counted run is read:

12. Load the captures since 11-10 into `reference_raw` with `services/reference_raw_writer.py`, in date order, then
   extend `ticker_event`.
13. (Moved: feed part C and the split auditor are [650](650-forward-feed-covers-a-quarter-of-the-stage-2-members.md)'s,
   and follow the landing window rule, not this list.)
14. Run the Massive dividend writer nightly on the newest capture, for every mapped name.
15. Non-payers stay unknown. Reading silence as "no dividend" failed the pre-written bar in the 2026-12-24 dividend
    plan; that plan owns any new rule.

## Waits for the 442 read

Exception: 650's canonical writes, split rows, policy and timers may land before 442's final dry S0 (landing window rule in
`PRIORITIES.md`). Dividend writes belong to [846](846-dividend-data-fix.md).

- Every canonical `market_data_ohlcv` write, the source policy, split rows, and the timer changes around derivation.
- `ticker_event`, `reference_raw`, `dividend_events` and `dividend_event_coverage` writes. Whether the pinned run reads
  each of these was not traced, so they wait; an earlier load needs that trace first.

## Done when

- [ ] The archive to the last served session is verified, with a checked second copy.
- [ ] Before 2027-01-09: every "not saved" row Massive serves us, except full trades and quotes, is captured
      and verified on both hosts, or has a written reason.
- [ ] The quarterly statement gap is split into our matching faults and vendor gaps, with counts.
- [ ] Every row in the "Saved" table has a schedule and a passing check, or a written reason it has none.
- [ ] A session with a missing file, and a stopped capture timer, each raise an alert in a test.
- [ ] Standing unloaded-days check: count, per name, sessions that traded in the vendor day files and have no canonical
  bar, and fail loudly on a rise. Nothing compares files with what got loaded today (the 851 holes went unseen).
  Owner 2026-12-25 09:48 EST, relayed by the chief: "add it and use opus to refine". A first version lands without
  Opus; an Opus pass refines it after 2026-12-28 20:00 ET. First version landed 2026-12-25
  (`scripts/ops/bars/ops_unloaded_days.py`, no timer yet; exits 1 while unexplained sessions remain, about 297k of 303k
  after the archive end where only the 1,510 active names get bars). The one-off count script is deleted.
  Shape (chief review 2026-12-25, adopted by the lead): start from the files, not the map, so every (ticker, day)
  traded in the day files is a canonical bar or counted under a written reason (no span, held, excluded), and any
  unexplained day fails; cover days before the first span, between spans, and tickers with no span (848); first confirm
  no existing check does this; reuse the count script's logic here or in the D7 audit, then delete the script; nightly
  checks the new day only, with the full pass on a slower cadence so the 650 audit stays inside its timer gap.
- [ ] The monitor covers what the regime layer reads ([858](858-macro-and-sector-regime-layer.md)): the group members' daily
  bars, the reference funds and the economic series. (`market_regimes` itself is empty by design since 2026-12-26.)
- [ ] The nightly report shows the bar identity adding up with no remainder.
- [x] The 5,648 daily files Massive republished on 2026-12-14 (2003-09-10 to 2026-02-20) are held on both hosts: verified
  2026-12-31, sha256 equal to `data/massive/files_repost/manifest.jsonl` here and on ubuntu2, md5 equal to the vendor's etag of
  12-31. Counting what changed is [846](846-dividend-data-fix.md)'s.

## Owner 2026-12-25: capture for all securities

Owner 2026-12-25 about 10:59 EST, relayed by the chief, exact (as typed): "we shpuld be getting prices for all securuties which are not just our active compute - we will want all sec data and all financials etc as well so we can use thatvdata across securities down the riad"

## Capture gaps probed 2026-12-25 (read only)

- 13F: served back to at least 2001. The capture of 20261225 holds only filing days 11-10 to 11-19 so far; the full
  `holdings_13f` pull (about 10 GB, 6 h) runs after the tape pull ends, before 01-09.
- Form 4, April to June 2014: Massive answers zero rows, the only empty months after 2006-09. SEC's insider data set
  2014 Q2 holds them; not pulled now (lead: SEC has no 01-09 deadline).
- Dated share counts of living names: held only for today (inactive names: one date). Pull one date a year (June 30),
  names above $25M, about 23,000 requests, files only, after the 13F pull (lead agreed). Quality caveat:
  `weighted_shares_outstanding` is today's value served for old dates (MSFT, XOM, GE the same 2008 to 2020), and
  `share_class_shares_outstanding` is absent or wrong in places before about 2017 (GE 2012: 595M). Check against the
  filed share counts in the statement capture before any use.

## Dated pulls before the plan ends (merged from todo 836)

Deadline: 2027-01-09. The Advanced plan ends then; the Stocks Starter feed expected after it serves fewer years of
files. The lead assigned this to session indicagent-7ad43e, beside todo 830. Files only under `data/massive`, no
database load. Run with nice 19, one stream at a time, not beside another tape stream or heavy job. The floor is 300 GB,
not 700 (7ad43e, 2026-12-24): the tape pull leaves about 405 GB free, so 700 refuses every pull; these pulls are small
(under 1 GB a week of bars, about 20 GB for a reference capture) and 300 GB stays above the book run's 200 GiB floor.

Weekly day and minute aggregates: every NYSE session from 2003-09-10 through 2026-12-23 is on disk, verified on ubuntu1
and, through 12-22, on ubuntu2 (2026-12-24).

1. `PYTHONPATH=. nice -n 19 .venv/bin/python scripts/infrastructure/massive/massive_download.py --datasets day_aggs_v1,minute_aggs_v1 --date-from <last session + 1> --date-to <today> --inventory-only --refresh-inventory`
2. The same without `--inventory-only` and with `--min-free-gb 300`.
3. The same script with `--verify`.

- [ ] Weekly pulls through the last session the plan serves, each verified, the last one close to the deadline.

Daily pulls while 442 keeps the writing timers stopped (lead 2026-12-31; owner session 059cd5). No quotes (830). From runbook step 13 until the plan
lapses, the nightly neither downloads nor loads, so each day by hand, files only:

1. Steps 1 and 2 above, from the session after the newest day file. The vendor posts a session's files the next calendar day.
2. `massive_reference_capture --only tickers_active,tickers_delisted,splits,dividends --captured-at <today> --min-free-gb 300`, after
   step 1 so the lists are newer than the newest day file. If the 06:00 capture timer still runs (it writes files only), ask for
   `tickers_delisted,dividends` under a `--captured-at` of its own.
3. Check: the manifest holds a day and a minute file for every NYSE session through the last one posted, and both tools' `--verify`
   exits 0. A day that fails is asked again the same day.

The first nightly after the timers return loads the months these files touch by itself: it compares the archive with its load record.

- [ ] Every session through the last one served before the lapse is on disk here and on ubuntu2, with that day's lists.

Second REST reference capture, 2027-01-06 (step 7 above is the same list: run it once). The first dated captures are
20261219 and 20261224 (the latter verifies: 334,136 records, 0 defects); two dated captures give the restatement
record. Never reuse a `--captured-at`.

- [ ] `massive_reference_capture --captured-at 20270106 --concurrency 4 --min-free-gb 300`, then `--verify`.
- [ ] `massive_final_capture --captured-at 20270106 --only news,filings --concurrency 2 --min-free-gb 300`, then `--verify`.
- [ ] Ask once more for 2014-04 to 06 (filing index, Forms 3 and 4, 10-K sections), which answered empty or thin, to
      tell a vendor hole from a capture fault (`docs/ideas/platform-new-data-layer.md`; Form 4 probe: see "Capture gaps
      probed" above).

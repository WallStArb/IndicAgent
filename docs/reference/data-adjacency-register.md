# Data adjacency register

**Status:** active reference, seeded 2026-11-09 (todo 603, rung 0), refreshed 2026-11-28 against
the database and the disk. Refreshed at each quarterly scouting pass. A row changes only with a
verified source finding or a capture decision.
**Author:** Claude worker sessions: the 2026-11-09 seed (todo 603 step 1) and the 2026-11-28
verified refresh (lead brief, before the then-expected Massive lapse).
**Informed by:**
- `docs/ideas/base-feature-scouting-and-the-research-ladder.md` (rung 0)
- todo 603: source findings and owner rulings
- `docs/reference/massive-plan-entitlements.md` (entitlements measured 2026-11-10)
- `docs/plans/archive/2026-12-12-retired-reference-docs.md` (the 2026-11-26 capture and the final pass)
- `docs/foundation/canonical-truth-registry.md`
- `docs/foundation/glossary.md` (`data adjacency register`, `base feature`, `admission gate`)

One row per field a source serves or could serve, diffed against what we hold. The rows that
are not stored make up the scouting list.

## What the Massive plan does not give (plan live to 2027-01-09)

The plan is live to 2027-01-09 (owner correction 2026-12-19; the tape listing returns sessions to
2026-12-17), so the earlier belief that it lapsed about 2026-12-10 was wrong. Captured so far
(todo 600): the final pass of 2026-12-02, the reference capture of 2026-12-08, the filings, news,
options contracts, economy and related-companies families again on 2026-12-09, and the flat files
refreshed and verified the same day.

Not captured; the sweep question is open again while the plan is live (the sweep was not run and no run is decided):

- **Dated ticker overview for living names** (shares outstanding, and from 2022 market cap, as of
  a past date). The captures ask `date=` only for delisted names, so every other name has current
  snapshots only. The sweep was estimated at 362,010 requests (one per universe name-quarter).
  In the 23,123 dated snapshots held for delisted names, `share_class_shares_outstanding` is filled
  for 14 to 71 percent of names in 2004 to 2016, 93 to 94 percent in 2017 to 2020 and 73 to 87
  percent in 2021 to 2026; `market_cap` and `weighted_shares_outstanding` are empty through 2021
  and 41 to 48 percent filled from 2022. Point in time is unverified.
- Options daily aggregates (millions of requests at about 5 a minute).
- Full trades and quotes tapes (19.3 TB; the 33-session slice is on disk).
- fx and crypto (owner ruling 2026-11-26).
- Benzinga earnings, partner corporate events and indices (403 on our plan, 2026-11-26).

## How to read a row

- **Availability time:** when the value is knowable, not when the event happened. A value read
  for t must be knowable by t.
- **Stored:** marked from evidence (a database read or a code path on 2026-11-28), never from
  docs. One of four values:
  - `yes` names the typed table and column.
  - `raw` means the as-served JSON is in `reference_raw` with no typed table.
  - `disk` means as-served files under `data/massive/` only.
  - `no` means not held.
- **Status:**
  - `stored`
  - `captured-not-used`: held, but no base feature reads it.
  - `worth-capturing`
  - `rejected-with-reason`
  - `unseeded`
- **(unverified):** a claim not confirmed against the vendor's answer. Verify before capture or
  use.

IBKR was removed 2026-11-13: only the vendor-label logic and its raw rows remain (1d bars before
2003-09-10, the frozen `borrow_availability_snapshots` and the derived `dividend_events` source
`ibkr_adjusted_last_ratio`), and it is no source for anything new.

The derived `ibkr_adjusted_last_ratio` rows were not usable alone for research: low-yield ETFs carry sub-cent ADJUSTED_LAST re-basing artifacts that are indistinguishable from tiny real distributions at cent quoting precision (XLU: 20 of 59 events over ten years), and one real quarterly (XLU 2020-03-23) was missed. Read them only beside the Yahoo reference source (validation report: `483a90e2a:docs/research/ibkr-dividend-route-validation.md`).

## Bars

Canonical 1d comes from Massive from 2003-09-10 on. Canonical 5m comes from Massive to the 2026-11-16 seam
and from Alpaca SIP after it. Dated symbol rows give some names to Alpaca (`canonical-truth-registry.md`).

### Massive flat files (`minute_aggs_v1`, `day_aggs_v1`)

On disk: 5,841 files of each kind, 2003-09-10 to 2026-11-25; minute files are 87 GB and day files
0.96 GB. File columns are `ticker, volume, open, close, high, low, window_start, transactions`.

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| open, high, low, close (per-minute) | bar close; the file is published the next day | 2003-09-10 | files on disk; the final pass adds the tail | yes: `ohlcv_raw` vendor `massive`, kind `sip_flat_agg` (5m, regular session, was loaded to 2026-11-13) and `sip_flat` (1d, was loaded to 2026-11-18); later files are on disk, and `indicagent-massive-nightly.timer` loads what raw lacks (first timer run 2026-12-26, which exited 1: todo 857) | every price-derived base feature | stored (canonical to the seam) |
| volume (per-minute) | as above | 2003-09-10 | as above | yes: `ohlcv_raw.volume` | volume and turnover features | stored |
| transactions (trade count) | as above | 2003-09-10 | free: already on disk | disk: `massive_flat.py` does not load it (module docstring, item 5) | activity, average trade size, a bar-quality witness | captured-not-used: loading needs a raw column and the parser |
| window_start (bar timestamp) | as above | 2003-09-10 | free | yes: `ohlcv_raw.timestamp` (served as UTC nanoseconds, stored as `timestamptz`) | the join key | stored |
| extended-hours rows (04:00 to 20:00 ET minutes) | bar close | 2003-09-10 | free: already on disk | disk: the loader cuts minutes to the NYSE regular session (`massive_flat.py`, step 1). AAPL on 2020-01-02 has 78 raw 5m bars, 14:30 to 20:55 UTC | pre-market return, range, volume share, after-hours return | captured-not-used (on disk, never in `ohlcv_raw`). Open question below |
| listing_end | only after the name stops trading (a later session goes missing or a delisting is announced), never at the last session itself | recorded by migration, not served | free | yes: `listing_end.last_session`, 8 names recorded by hand (latest 2026-11-20) | survivorship witness, universe spans | stored (a recorded fact, not a feature input) |

### Alpaca

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| open, high, low, close, volume (SIP 5m, 1d) | bar close; the nightly window ends 20 minutes back | 2016-01-04 | nightly timer, running | yes: `ohlcv_raw` vendor `alpaca`, kind `sip_rth`. The 5m rows include pre-market and after-hours bars (AAPL on 2020-01-02: 172 bars from 09:00 UTC) | the bar kernels; canonical after the seam | stored |
| vwap (`vw` bar field) | bar close (unverified) | unverified | free: served with every bar we pull | no: `src/providers/alpaca.py` maps only `o, h, l, c, v` | VWAP deviation without our own estimate | worth-capturing (not lapse-bound) |
| trade count (`n` bar field) | bar close (unverified) | unverified | free: served with every bar we pull | no: same parser | activity, average trade size after the seam (continues Massive `transactions`) | worth-capturing (not lapse-bound) |
| extended-hours bars | bar close | 2016-01-04 | free | yes: in `ohlcv_raw`, never selected (owner ruling 2026-11-09) | extended-hours summaries | stored |
| quote fields (NBBO and the rest) | not seeded | not seeded | not assessed | no | scout from the vendor schema | unseeded |

### Massive trades and quotes

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| trades and quotes tapes, 33-session slice | end of session | 33 session-days: 2026-03-11 to 2026-09-16 monthly, 2026-10-14 and two more to 2026-10-30, all 20 of November, 2026-12-01 to 12-03 | slice done; more sessions are served while the plan is live (to 2027-01-09) | disk: `data/massive/tapes/` (`quotes_v1` 350 GB, `trades_v1` 102 GB; manifest `data/massive/tapes/manifest.jsonl`; tool `scripts/infrastructure/massive/massive_tape_slice.py`, todo 600), ubuntu1 only, excluded from the nightly mirror | spread and impact calibration for the promotion cost gate (not a base feature) | captured-not-used |

## Reference, corporate actions and events (Massive REST)

Typed tables are rebuilt from `reference_raw`. That table holds the 2026-11-10 capture
(`manifest/20261110.jsonl`, 36,869 tickers per per-ticker endpoint) and the 2026-11-13 month-end
lists. The 2026-11-26 reference capture and the final-capture families are on disk only.

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| splits | execution date; there is no announcement date, and rows run out to 2027-01-13, so a join gates on capture time | raw from 1978-10-25; typed rows 2003-09-15 to 2026-11-09 | final pass | yes: `corporate_action` (`inferred_by = massive_reference`, 3,680 rows); raw `splits` | split-adjusted spans; witness for todo 592 | stored |
| dividends: ex date, amount | the ex date, unless declared after it: then the session is unknown (`research/dividends.py` reads `declared_on`) | 2003-09-11 (stored) | final pass | yes: `dividend_events` source `massive`, 473,012 rows to 2026-11-10 | `dividend_yield`, total return | stored |
| dividends: declaration date | `declaration_date` where served. One capture, no revision log, so a missing date cannot be told from one not yet declared | absent for 2003 to 2011 (0.0 to 0.1 percent), 26.5 percent in 2012, 93 to 99 percent from 2013 | final pass | yes: `dividend_events.declared_on` (migration 608), 355,229 of 473,012 rows | the availability guard above; `days_to_ex_dividend` (deferred, idea doc) | stored (read by the dividend reader; no base feature yet) |
| dividends: record and pay dates | record date (unverified) | as above | final pass | raw: `dividends`; no typed column | settlement-timing features | captured-not-used |
| ticker events (ticker changes) | event date (the change's effective date; unverified) | unverified | final pass | yes: `ticker_event` (vendor `massive`, 38,278 rows) | the entity map | stored |
| identifiers: CIK, composite and share-class FIGI | capture time; the typed rows carry `valid_from` 2003-09-10, which treats a static identifier as known from the archive start | current | final pass | yes: `security_identifier` (52,138 rows, 1,519 of them OpenFIGI ISINs) | the entity map, joins to EDGAR | stored |
| ticker type (`type`) | capture time | current, plus month-end lists | final pass | yes: `security_type` (source `pit_snapshots`, 29,325 rows) | universe rules, never a feature | stored |
| month-end ticker lists (`date=` list) | the list date | 2003-09-30 | final pass adds 2026-11-30 | raw: `pit_snapshots`, 6,132 pages to 2026-11-09 | universe identity evidence | captured-not-used |
| ticker overview, current: market cap, shares outstanding, SIC, list date, employees | capture time; no history | snapshot 2026-11-10 (raw) and 2026-11-26 (disk) | final pass | raw: `overview` | size and turnover for live use only; SIC is a witness against SCH, never a replacement | captured-not-used |
| ticker overview, dated: shares outstanding, market cap | the `date` asked (unverified that it is point in time) | shares from 2004 (sparse before 2017), market cap from 2022 | 362,010 requests per universe name-quarter (estimate) | no for living names; raw for delisted names only (23,123 `overview` pages dated the last active day) | dated size, turnover and float-style ratios | rejected-with-reason: the sweep for living names was not run (whether to run it is open, section above) |
| short interest | FINRA publication, not `settlement_date`. Massive serves no publication date, so using the settlement date is a lookahead trap; the FINRA calendar below supplies it | 2017-12-29 | final pass | raw: `short_interest`. Four captures 2026-11-10 to 12-04 show 0 value changes on 2,259,557 shared keys. Loader: `short_interest` (migration 660, applied; the table is empty on 2026-12-26) | crowding, days to cover | captured; loader built (queue family 1) |
| short volume (by venue) | after FINRA's daily file for `date` (unverified) | 2024-02-06; a fixed start, not a rolling window (two captures agree) | final pass | raw: `short_volume` | short-volume ratio, crowding | captured-not-used |
| float | none: latest-known, overwritten without notice; `effective_date` is the vendor's, not an availability time | none | final pass | raw: `float` | none. Never a point-in-time source for features | captured-not-used (live display only) |
| ratios (P/E, EV/EBITDA and the rest) | none: latest-known, overwritten without notice | none | final pass | raw: `ratios` | none. Built on the restated statements below; never a point-in-time source for features | rejected-with-reason |
| income statements, balance sheets, cash flow | none: latest-known, overwritten without notice. `filing_date` is the latest filing covering the period, with no as-of parameter. Restatement probe, captures 20261110 against 20261204 (24 days, read-only): income statements 136,721 of 424,592 rows changed; 4,416 moved `filing_date` to a later filing with the old value gone; 8,173 changed a value with `filing_date` unchanged (a revised value shown as available at the original date: lookahead); 124,132 re-derived share counts or EPS back to 2010. Balance sheets 1,820 of 242,856 changed, cash flow 11,851 of 415,827 | 2010 | final pass | raw: three endpoints | none. Never a point-in-time source for features; fundamentals come from EDGAR FSDS as filed, available at the `accepted` timestamp (todo 735, closed) | rejected-with-reason: not point in time |
| IPOs | listing date; the other fields are one revised snapshot (`last_updated` up to 2024), not point in time | unverified | final pass | raw: `ipos` | IPO-age features, universe entry | captured-not-used |
| market holidays | forward-looking only | none | one-off probe (2026-11-10); not in the capture's endpoint list | raw: `/v1/marketstatus/upcoming`; disk `market_holidays/upcoming.json` | none | rejected-with-reason: cannot reconstruct past sessions |
| news (`published_utc`, tickers, title, description) | `published_utc` (unverified as the first-publication time) | 2016-06-22 | captured 2026-11-26 and 2026-12-09, 0.24 GB | disk: `reference/news/` | news-count and attention features | captured-not-used |
| filings text: 8-K items, 10-K sections, risk factors | `filing_date` (a date, not the acceptance time) | 10-K sections from 2013 or earlier | captured 2026-11-26 and 2026-12-09, 7.0 GB | disk: `reference/filings_*` | text features; event timing needs EDGAR's acceptance time | captured-not-used |
| related companies | capture time; snapshot | none | captured 2026-11-26 and 2026-12-09 | disk | peer sets (snapshot, so not point in time) | captured-not-used |
| options contracts (strike, expiry, type, underlying) | listing (unverified) | 2010-02, partial before 2015-06 | captured 2026-11-26 and 2026-12-09, 0.49 GB | disk | optionability flags, expiry calendar | captured-not-used |
| options daily aggregates | bar close | unverified | millions of requests at about 5 a minute | no | implied-volatility proxies | rejected-with-reason: cannot finish before the plan ends |
| earnings (Benzinga partner feed) | `date` plus `time` EST; projected dates are not point in time | 2010-04-30 | 403 on our plan (2026-11-26) | no | event windows, post-announcement drift | rejected-with-reason: not entitled; EDGAR 8-K Item 2.02 is the clean source |
| corporate events (TMX / Wall Street Horizon) | unverified | 2018 | 403 on our plan | no | corporate-event features | rejected-with-reason: not entitled |
| economy: treasury yields, inflation, inflation expectations, labor market | the observation `date` (unverified as the release time) | treasury yields: 16,209 daily rows | captured 2026-11-26 and 2026-12-09 | disk | none beyond FRED; a FRED cross-check | captured-not-used |

## SEC EDGAR (direct)

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| 8-K Item 2.02 acceptance timestamp (earnings release) | the acceptance timestamp | unverified | free, self-serve | no | post-announcement drift, event windows | worth-capturing (the point-in-time earnings source; not lapse-bound) |
| filing index (accession number, original filing date) | the acceptance timestamp | unverified | free, self-serve | no (Massive filings text carries `accession_number` for 8-Ks, on disk) | filing timing; original-filing fundamentals | worth-capturing (not lapse-bound) |
| Financial Statement Data Sets (FSDS: `sub`, `num`, `tag`, `pre`, quarterly) | `sub.accepted`, the acceptance timestamp of each filing; values are as filed, and a restatement arrives as a later filing with a later `accepted` | 2009 Q2 (XBRL phase-in; all filers from 2011) | free, self-serve quarterly zips | no | fundamentals and EPS as first filed (queue families 2 and 3) | retired: todo 735 closed 2026-12-05 (owner: fundamentals not core) |

## Yahoo

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| dividend dates (ex date) and amounts | ex date | 1962-01-16 | free scrape (todo 428) | yes: `dividend_events` source `yahoo`, 103,082 rows to 2026-11-27; `declared_on` never filled | total return outside Massive coverage | stored |
| index closes (S&P 500, Nasdaq 100) | `available_at`, basis `assumed_lag` (at least a day after the close) | 1927-12-30 | free | yes: `economic_series_observation` source `yahoo` (2 series); last fetch 2026-10-01 | market-level regime inputs | stored (capture stalled) |

## Macro, index and calendar series

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| economic series (FRED 13, NY Fed 39) | `available_at` on every row, basis `assumed_lag` (14 NY Fed rows `fetch`); values are the latest vintage, not ALFRED, so a revised series carries revision lookahead | FRED from 1962-01-02, NY Fed from 2000-07-03 | free API (FRED key held) | yes: `economic_series_observation`. The last fetch was 2026-10-01; `indicagent-economic-series-writer` service and timer are installed but disabled (open question below) | regime inputs, macro conditioners | stored (capture stalled) |
| index and volatility series (VIX family, term structure) | end of session (unverified) | unverified | Cboe direct or FRED `VIXCLS` | no: the 54 loaded series include no VIX | regime inputs | worth-capturing (verify terms) |
| index rebalances, option expiry calendar | calendar publication (unverified) | unverified | the calendar kernel derives expiry flags | no: rebalance dates are not held (the kernel computes the opex and quad-witching flags from the timestamp) | calendar primitives | worth-capturing (scope against the kernel first) |

## FINRA (direct)

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| short volume (daily files) | the file's publication | unverified (deeper than Massive's 2024-02-06) | free download (unverified terms) | no | crowding before 2024 | worth-capturing (not lapse-bound) |
| short interest publication calendar (settlement, due and publication dates) | the schedule page's capture | 2015 (archived schedule pages); 312 settlement dates 2015-01-15 to 2027-12-31 parse from 96 pages | free: the live schedule page plus its Internet Archive captures | raw: `data/finra/short_interest_schedule/` (pages and a sha256 manifest, `finra_schedule_capture.py`); `short_interest_publication` (migration 660, not applied) | the availability clock for Massive's `short_interest`: the end of the publication date. Not derivable: 2018-12-11 and 2025-01-10 are not the 7th NYSE session, and FINRA moved 2021-12-15's date (12-24 to 12-27) after first listing it, so a date counts as confirmed only from a capture taken after it; an unconfirmed one gets a one-session buffer (APR). Before 2022 the column is the exchange receipt date (public that day: an assumption). The printed weekdays carry typos | stored (raw); table pending the lead's ruling |
| short interest with publication dates (FINRA's own files) | the publication date | unverified | free (unverified terms) | no | a second source and the forward feed after the Massive plan ends (2027-01-09) | worth-capturing |

## Open questions only a data read or a ruling can settle

1. Extended hours: the owner ruled on 2026-11-09 that extended-hours bars are "stored, never
   selected". The Massive extended-hours minutes are on disk but never reached `ohlcv_raw`, while
   the Alpaca ones did. Is disk enough, or does capture law 528 need them in `ohlcv_raw`?
2. Dated overview: does a `date=` answer give the share count knowable on that date? Only the
   delisted-name snapshots on disk can be checked now, against their 10-Q filings.
3. Short interest publication lag: settle it from FINRA's published schedule before any feature
   reads Massive's `short_interest`.
4. The economic series capture (FRED, NY Fed and the Yahoo index closes) stopped on 2026-10-01:
   the `indicagent-economic-series-writer` timer is installed but disabled. Was that deliberate?

## The diff script

`scripts/ops/ops_adjacency_diff.py` holds the same rows as a literal mapping. It diffs them against
the columns in `information_schema` (schema `public`) and the endpoints in `reference_raw`, and it
cannot see `disk` rows, which this doc records. It is read-only: SELECTs on a read-only session.

```
.venv/bin/python scripts/ops/ops_adjacency_diff.py
```

The mapping and this doc move together: `tests/unit/test_ops_adjacency_diff.py` asserts that every
script field appears in a table row here.

## Composition vocabulary (adopted 2026-11-09)

One code, `external` (migration 584): a feature computed from a dated external-source observation
joined to the name, where every input carries its availability time. A second code, `calendar`, was
rejected for two reasons:
- It collides with the legacy `calendar` feature group.
- A published calendar is still an external observation with a publication date.

The admission gate checks `external` uniformly. Every feature from the dated overview, short
interest, short volume, EDGAR or VIX rows above is `external`. Bar-derived fields (`transactions`,
`vw`, `n`, extended-hours summaries) stay `base`.

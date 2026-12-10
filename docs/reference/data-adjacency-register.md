# Data adjacency register

**Status:** active reference, seeded 2026-11-09 (todo 603, rung 0), refreshed 2026-11-28 against
the database and the disk. Refreshed at each quarterly scouting pass. A row changes only with a
verified source finding or a capture decision.
**Author:** Claude worker sessions: the 2026-11-09 seed (todo 603 step 1) and the 2026-11-28
verified refresh (lead brief, before the Massive lapse).
**Informed by:**
- `docs/ideas/base-feature-scouting-and-the-research-ladder.md` (rung 0)
- todo 603: source findings and owner rulings
- `docs/reference/massive-plan-entitlements.md` (entitlements measured 2026-11-10)
- `docs/operations/massive-final-capture.md` (the 2026-11-26 capture and the final pass)
- `docs/foundation/canonical-truth-registry.md`
- `docs/foundation/glossary.md` (`data adjacency register`, `base feature`, `admission gate`)

One row per field a source serves or could serve, diffed against what we hold. The rows that
are not stored make up the scouting list.

## Capture before the Massive lapse (about 2026-12-10)

Massive is the only source on this list, so it is the only one where a missed capture is
permanent. Each line below states what is not covered yet. The final pass (2026-12-01 or 12-02,
`massive-final-capture.md`, "Remaining order" step 3) already covers the following:

| Covered by the final pass | Size |
|---|---|
| Minute and day flat files from 2026-11-26 to the pass day (they hold `transactions` and the extended-hours minutes) | about 30 MB a session (recent minute files); 87 GB for the 5,841 sessions on disk |
| The reference capture: overview (current), events, short interest, short volume, financials, ratios, float, splits, dividends, IPOs, ticker lists | 46 minutes and 0.53 GB (the 2026-11-26 run); the whole reference tree is 9.4 GB |
| The 2026-11-30 month-end ticker list | one date |

That leaves two items that are entitled, cheap and not covered:

1. **Dated ticker overview** (`/v3/reference/tickers/{ticker}?date=`): the shares outstanding,
   and from 2022 on the market cap, as of a past date.
   - What we hold: the reference capture asks for overview at a date only for a delisted name
     (as of its last active day). Every other name has a current snapshot only.
   - Proposed sweep: every universe name-quarter, 362,010 requests (195,388 from 2017 on). Measured
     body is 641 bytes on average, so about 0.2 GB as served. The 2026-11-26 reference capture
     sustained 122 requests per second on the same endpoint with no 429
     (`logs/massive_reference_capture.log`), so the sweep takes about 50 minutes and fits the final
     pass. No tool runs it today: `massive_reference_capture.py` asks `date=` only for delisted
     names. It needs a unit source of member name-quarters (one quarter-end session each) with a
     `<ticker>@<date>` key that cannot collide with the delisted keys, built before the probe. Every
     `universe_membership` row is a member (`entered` only marks the month a name crossed in), so
     the count is member name-quarters.
   - Coverage, measured on the 23,123 dated snapshots we already hold (all of them delisted names
     at their last active day, so living names may differ):
     - `share_class_shares_outstanding` is filled for 14 to 71 percent of names in 2004 to 2016,
       93 to 94 percent in 2017 to 2020 and 73 to 87 percent in 2021 to 2026.
     - `market_cap` and `weighted_shares_outstanding` are empty through 2021 and 41 to 48 percent
       filled from 2022.
   - Point in time is unverified: we do not know whether a dated answer is the count that was
     knowable on that date or a later restatement.
   - Recommendation: add the unit source, run a probe of about 20 requests first (5 names at 4 dates, compared with the
     share counts in their 10-Q filings), then the sweep. A sweep is a Massive download, so the
     lead decides on both.

2. **Tail of the 2026-11-26 families** (news, filings text, options contracts, related companies,
   economy): `massive_final_capture.py` captured them once on 2026-11-26 and the final pass does not
   rerun them, so news and filings published after 2026-11-26 and contracts listed after it are
   lost at the lapse.
   - The tool has no date-range flag; a rerun under the pass date is a full re-capture of the
     family. Sizes from the 2026-11-26 capture: news 0.24 GB, options contracts 0.49 GB, related
     companies and economy under 0.01 GB, filings text 7.0 GB (10-K sections 6.3, 8-K text 0.63,
     risk factors 0.04).
   - Recommendation: add `--only news,options_contracts` to the final pass (about 0.7 GB). Filings
     text adds 7 GB for about two weeks of filings; take it only if a text feature is planned, or
     add a month slice to the tool first. A rerun is a Massive download, so the lead decides.

Not capturable before the lapse, with the reason:
- Options daily aggregates: millions of requests, and the aggregate endpoints answer about 5 a
  minute.
- Full trades and quotes tapes: 19.3 TB. The 28-session slice is on disk.
- fx and crypto: owner ruling 2026-11-26.
- Benzinga earnings, partner corporate events and indices: 403 on our plan, measured 2026-11-26.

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

## Bars

Canonical 5m and 1d come from Massive between 2003-09-10 and the 2026-11-16 seam, and from Alpaca
SIP after it (`canonical-truth-registry.md`).

### Massive flat files (`minute_aggs_v1`, `day_aggs_v1`)

On disk: 5,841 files of each kind, 2003-09-10 to 2026-11-25; minute files are 87 GB and day files
0.96 GB. File columns are `ticker, volume, open, close, high, low, window_start, transactions`.

| Field | Availability time | History start | Retrieval cost | Stored | Base features enabled | Status |
|---|---|---|---|---|---|---|
| open, high, low, close (per-minute) | bar close; the file is published the next day | 2003-09-10 | files on disk; the final pass adds the tail | yes: `ohlcv_raw` vendor `massive`, kind `sip_flat_agg` (5m, regular session, loaded to 2026-11-13) and `sip_flat` (1d, loaded to 2026-11-18); later files are on disk only | every price-derived base feature | stored (canonical to the seam) |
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
| trades and quotes tapes, 28-session slice | end of session | 8 sessions in 2026, plus 2026-10-29 to 2026-11-25 | done; nothing is served after the lapse | disk: `data/massive/tapes/`, 425 GB, ubuntu1 only | spread and impact calibration for the promotion cost gate (not a base feature) | captured-not-used |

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
| ticker overview, dated: shares outstanding, market cap | the `date` asked (unverified that it is point in time) | shares from 2004 (sparse before 2017), market cap from 2022 | 362,010 requests per universe name-quarter (lead list above) | no for living names; raw for delisted names only (23,123 `overview` pages dated the last active day) | dated size, turnover and float-style ratios | worth-capturing before the lapse |
| short interest | FINRA publication, not `settlement_date`. Massive serves no publication date, so using the settlement date is a lookahead trap | 2017-12-29 | final pass | raw: `short_interest` | crowding, days to cover | captured-not-used |
| short volume (by venue) | after FINRA's daily file for `date` (unverified) | 2024-02-06; a fixed start, not a rolling window (two captures agree) | final pass | raw: `short_volume` | short-volume ratio, crowding | captured-not-used |
| float | none: latest-known, overwritten without notice; `effective_date` is the vendor's, not an availability time | none | final pass | raw: `float` | none. Never a point-in-time source for features | captured-not-used (live display only) |
| ratios (P/E, EV/EBITDA and the rest) | none: latest-known, overwritten without notice | none | final pass | raw: `ratios` | none. Built on the restated statements below; never a point-in-time source for features | rejected-with-reason |
| income statements, balance sheets, cash flow | none: latest-known, overwritten without notice. `filing_date` is the latest filing covering the period, with no as-of parameter. Restatement probe, captures 20261110 against 20261204 (24 days, read-only): income statements 136,721 of 424,592 rows changed; 4,416 moved `filing_date` to a later filing with the old value gone; 8,173 changed a value with `filing_date` unchanged (a revised value shown as available at the original date: lookahead); 124,132 re-derived share counts or EPS back to 2010. Balance sheets 1,820 of 242,856 changed, cash flow 11,851 of 415,827 | 2010 | final pass | raw: three endpoints | none. Never a point-in-time source for features; fundamentals come from EDGAR FSDS as filed, available at the `accepted` timestamp (todo 735, closed) | rejected-with-reason: not point in time |
| IPOs | listing date; the other fields are one revised snapshot (`last_updated` up to 2024), not point in time | unverified | final pass | raw: `ipos` | IPO-age features, universe entry | captured-not-used |
| market holidays | forward-looking only | none | one-off probe (2026-11-10); not in the capture's endpoint list | raw: `/v1/marketstatus/upcoming`; disk `market_holidays/upcoming.json` | none | rejected-with-reason: cannot reconstruct past sessions |
| news (`published_utc`, tickers, title, description) | `published_utc` (unverified as the first-publication time) | 2016-06-22 | done 2026-11-26, 0.24 GB; the final pass does not refresh it | disk: `reference/news/` | news-count and attention features | captured-not-used |
| filings text: 8-K items, 10-K sections, risk factors | `filing_date` (a date, not the acceptance time) | 10-K sections from 2013 or earlier | done 2026-11-26, 7.0 GB; the final pass does not refresh it | disk: `reference/filings_*` | text features; event timing needs EDGAR's acceptance time | captured-not-used |
| related companies | capture time; snapshot | none | done 2026-11-26 | disk | peer sets (snapshot, so not point in time) | captured-not-used |
| options contracts (strike, expiry, type, underlying) | listing (unverified) | 2010-02, partial before 2015-06 | done 2026-11-26, 0.49 GB; the final pass does not refresh it | disk | optionability flags, expiry calendar | captured-not-used |
| options daily aggregates | bar close | unverified | millions of requests at about 5 a minute | no | implied-volatility proxies | rejected-with-reason: cannot finish before the lapse |
| earnings (Benzinga partner feed) | `date` plus `time` EST; projected dates are not point in time | 2010-04-30 | 403 on our plan (2026-11-26) | no | event windows, post-announcement drift | rejected-with-reason: not entitled; EDGAR 8-K Item 2.02 is the clean source |
| corporate events (TMX / Wall Street Horizon) | unverified | 2018 | 403 on our plan | no | corporate-event features | rejected-with-reason: not entitled |
| economy: treasury yields, inflation, inflation expectations, labor market | the observation `date` (unverified as the release time) | treasury yields: 16,209 daily rows | done 2026-11-26 | disk | none beyond FRED; a FRED cross-check | captured-not-used |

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
| short interest with publication dates | the publication date | unverified | free (unverified terms) | no | the availability clock that Massive's `short_interest` lacks | worth-capturing (it unlocks the Massive copy) |

## Open questions only a data read or a ruling can settle

1. Extended hours: the owner ruled on 2026-11-09 that extended-hours bars are "stored, never
   selected". The Massive extended-hours minutes are on disk but never reached `ohlcv_raw`, while
   the Alpaca ones did. Is disk enough, or does capture law 528 need them in `ohlcv_raw`?
2. Dated overview: does a `date=` answer give the share count knowable on that date? The 20-request
   probe above settles this.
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

## Key-change month holes (disclosed 2026-12-09, lead ruling)

When the vendor's composite FIGI for a security changes, the point-in-time map ends the old span at a month-end and starts the successor `SYM~<key>` at the next month-end, so the ticker's archive rows between them (about one month) belong to no span and are not in `ohlcv_raw`. The Massive day files hold them (SQQQ: a row on every session of 2022-01). Measured 2026-12-09 over 678 continuation joins (same CIK or same name prefix, gap 1 to 70 days; `logs/lead/keychange-month-hole-0f.md` holds the method): 13,961 gap sessions, 12,470 ticker rows in the archive, 17 joins with none (not chased).

- Size: scope C (1d, any membership year of either side) 326 joins and 6,255 name-sessions, 0.026 percent of the member panel; scope B (5m tier years) 142 joins and 2,650 name-sessions, 0.028 percent. Observations are lost, none are contaminated: predecessor and successor are separate instruments and no return spans them.
- Scale break: the two sides sit on different vendor scales. 380 joins are split-shaped (1.5x or more) with no split row between the bars (177 in scope C, 67 in scope B), 280 are under 1.5x, 18 have no bars on one side, none is covered by a split row. The step is inert while the sides stay separate instruments.
- No fix for counted tests. Precondition for any strategy that joins lineages (the leveraged-pair idea, todo 766 part 2): build the join from `security_identifier` (same CIK, adjacent spans), run a per-join level check, and disclose the hole. A span-planner change that places the archive's own ticker rows is re-pin class.

# One data layer for everything that is not price

**Where it lands (lead 2026-12-26):** a phase after the four in PRIORITIES "Phases after the blend's read"; only the
capture part has a date (todos 836, 843). Its dated identity table (810) comes earlier, with the data rebuild.

**Status:** idea, design only; nothing is built (owner 2026-12-25: design now, execute later; price and time first). One research agent's draft, not independently reviewed; vendor and SEC figures marked unverified in the text stay unverified.

Design only, 2026-12-25. Nothing is built, no database was queried, no return was read. Labels: [M] measured on this host, [S] stated by the source page linked at the end, [E] estimate with its basis given.

## Answer

1. Extend what exists; add no parallel platform. Five shared pieces serve every source: three times on every row, one dated listing-to-issuer table (todo 810), one small capture contract, files as served with a manifest, and one freshness check (todo 843).
2. SEC history comes from the SEC's own bulk sets, not from Massive and not filing by filing. Insider trades 2006 to 2026 are 0.89 GB, as-filed financials 5.45 GB, 13F 3.01 GB [S]. Under 15 GB in total against 562 GB free [M].
3. Massive is a cross-check for SEC data, never the list of filings. Its filing index is nearly empty for 2014 Q2 (1,232, 1,645 and 3,598 rows, against 124,987 in May 2024) and its Form 4 table has no rows at all in those three months [M]. The "Massive index first" order in todos 843 and 845 should be reversed.
4. One ingest service per source, one writer per data area. Ingest is split by source because the SEC's limit of 10 requests a second [S] applies to us as a whole; three separate SEC fetchers would need a shared limiter.
5. Everything runs as batch oneshots until a frozen book needs a live input. The live form then adds a daemon on Redpanda around the same record rules.
6. Live bars and corporate actions use the same bus and envelope. History never goes through Kafka.
7. The smallest slice that makes insider data ready to test is Phases 1 and 2: capture and reconcile the SEC sets, then load the history and resolve names through the existing `ticker_event` spans. About 4 to 6 hours of agent time [E], with the load after the 442 read. It does not release the test: no hypothesis is filed and the no-look hold of 2026-12-22 stands.

Price and time research goes first. Only the next section has a date on it.

## What is lost if we do nothing by 2027-01-09

SEC, FINRA and FRED data stay available. Only Massive items are urgent, in this order.

| Item | Why it cannot be rebuilt | Action | Cost |
|---|---|---|---|
| Statements, whole-table and per ticker | Massive restates in place: 136,721 of 424,592 income rows changed in 24 days (845 sizing). Each dated copy is the only record of what was served that day | Final capture 01-06 | whole table 3 min, about 0.1 GB; per ticker 1.2 to 1.3 GB per statement type on disk now [M] |
| News | Dense only from 2021-04 (27 rows 2021-03, 5,430 in 2021-04) [M]; no free archive found | Final capture 01-06 | 244 MB [M] |
| Float, ratios, ticker details, events | Snapshots of a vendor view | Final capture 01-06 | about 1.1 GB each on disk now [M] |
| Short volume and short interest as served | FINRA has both, with different coverage; Massive short interest covers exchange-listed names from 2017-12 | Final capture 01-06 | 2.5 and 1.1 GB on disk now [M] |
| 8-K disclosure labels | Vendor classification, from 2020 only | Captured 12-25; repeat 01-06 | 2 min [M] |
| FX and crypto bars | No other source in hand | Let the running pull finish | running |
| Hole months: index, Form 3, Form 4, 10-K sections, 2014-04 to 06 | Tells us whether the hole is Massive's or our capture's | Ask again once | minutes [E] |
| 13F before 2013-05 | SEC's structured set starts May 2013 [S]; earlier filings are free text on EDGAR | Probe one 2010 filing day. Pull only if rows exist | minutes [E] |

Recommendation for the lead to rule on: drop the full Massive 13F pull. Ten filing days took 145 MB gzipped and 2,068 pages [M], and the SEC set carries the same filings since 2013 in 3.01 GB. If the probe finds pre-2013 rows, pull only those years.

Check that the ubuntu2 mirror verifies before access ends. That check protects more than any new pull.

## The shared layer

### Time: three times on every row

This is the model already in the macro doc and `economic_series_observation`, applied everywhere.

| Column | Meaning |
|---|---|
| `event_time` | When the thing happened: trade date, quarter end, observation date. Never a join key for research |
| `available_at` | Earliest moment the public could have it. The only column a research join may use |
| `availability_basis` | How we know: `accepted`, `filing_date_end`, `published`, `rule`, `captured` |
| `captured_at` | When our file was fetched. Never overwrites `available_at` |
| `source`, `source_file_sha256`, `parser_version` | Trace from any value to the bytes served |

Rules:

- A revision is a new row, never an update. An as-of read takes the newest version with `available_at` at or before the decision time.
- Unknown is not zero. Every table has coverage rows saying which periods were asked and answered. "No insider bought" and "the file is missing" are different answers.
- Each source declares a processing delay as an APR value. Replay uses `available_at` plus that delay, so history never assumes instant receipt.
- For filings, `available_at` is the later of the acceptance time and the start of the filing date, New York. After-hours filings take the next filing date, and the SEC can adjust a filing date to before the real acceptance (Regulation S-T, Rule 13(b)) [S]. Where only the filing date is known, use the end of that day. That is still too early in the rare Rule 13(b) case, until acceptance times are joined.

Checked on real filings: the submissions API's `Z` is true UTC. Summer: 17:23:54Z against 13:23:54 on the filing page. Winter: 2026-02-24T21:31:47Z against 16:31:47. The header inside a filing is New York time with no zone marked, so the parser must attach it.

These are shared columns on separate typed tables. There is no single fact table.

### Identity: todo 810, with a better witness

Build the table already designed in `docs/plans/2026-12-19-data-dictionary-plan.md`: `listing_issuer(listing_key, cik, valid_from, valid_to, evidence_class, ...)`. Todo 810 is blocked because vendor CIKs carry today's issuer. The SEC insider sets help: each filing states issuer CIK, trading symbol and filing date as filed.

Checked example: Massive gives no ticker on 32 rows for the pre-2019 Disney CIK (0001001039) in 2010-02. The filing itself says `DIS`. So the filing dates the old CIK correctly where the vendor drops it.

- The symbol is typed by the filer. Accept a link only when it falls inside a `ticker_event` span, and count what does not match.
- Store the identifier as filed (CIK, CUSIP, symbol) on every row and resolve on read, as `short_interest` does. A better map then never needs a reload.
- Keep rows that do not resolve. In the three months sampled, 9 to 19 percent of purchase rows had no vendor ticker [M]; dropping them could favour survivors.
- CUSIP, for 13F: use the SEC fails-to-deliver files, which list CUSIP and ticker by settlement date since 2004 [S]. They cover only names that had fails, so unmatched CUSIPs are counted.

### Capture contract

`HistoryProvider` is specific to bars, and `EconomicSource` returns parsed values rather than the bytes served. Add one contract beside them:

```
class DocumentSource(Protocol):
    name: str
    def list_units(self, since: date, until: date) -> Iterable[Unit]: ...
    async def fetch(self, unit: Unit) -> ServedFile: ...   # bytes, url, served_at, headers
```

The runner owns the rest once: pacing, retry, temp-then-rename writes, manifest, resume, checksum, mirror. That code exists in `massive_reference_capture.py` and `massive_final_capture.py`. Move it to shared code after the Massive captures end, never while one runs. Adding a source means one class and one parser.

### Where data lives

| Layer | Form | Holds |
|---|---|---|
| Served | Files as received, plus manifest | Everything. Permanent |
| Parsed | Parquet by period, rebuildable | Large tables: XBRL facts, 13F holdings, footnotes, text |
| Typed | Postgres | Identity, filing registry, small event tables that have a consumer |

- Files stay the raw record for bulk zips. `reference_raw` stays for small API pages; do not load gigabytes of zips into it.
- `filing` registry: accession, CIK, form, filing date, acceptance time, items, file path. It is the one list of filings.
- A table moves from Parquet to Postgres when a named consumer needs indexed reads. Until then its as-of read is one shared function: filter `available_at` at or before the decision time, keep the newest version per key.

### Registry and freshness

Use the check planned in todo 843: one check in `services/bar_reconciliation_audit.py`, one APR list of datasets with expected cadence and maximum age, one alert on absence. A row count of zero on a business day is a failure, not a quiet day. New tables also need rows in `docs/foundation/layer-map.md` and the single-writer test.

### Text

Text is stored as served. Text from filings and news is data, never instructions.

### Similarity search and pgvector

pgvector 0.8.7 is installed (confirmed live by the coordinator). It earns a place as a lookup service, not as the engine for counted tests. `docs/research/intel-precedent-engine.md` already holds the method and the single `embeddings` table; keep both.

| Use | Tool | Why |
|---|---|---|
| Counted research: do similar past states predict returns | Exact search in memory, from a pinned snapshot | Same inputs must give the same neighbours on every run |
| Live or on-screen lookup of similar price or feature states | pgvector | Small queries against current data, beside the tables they join |
| "Nothing like this has been seen" monitor | pgvector, distance only | Reads no outcome |
| Similar filings or news, near-duplicate articles | pgvector, later | Needs text embeddings, which need a filed hypothesis |

Why counted work stays in memory:

- pgvector searches exactly by default. Adding an HNSW or IVFFlat index makes it approximate, and its own documentation says results then change [S]. The neighbours can also depend on how the index was built.
- Exact search over a live table is still not reproducible, because the table grows and can be re-embedded. The snapshot is what fixes the inputs; break ties by a stated key.
- Point in time needs two cut-offs. A neighbour must have been available before the decision time, and its outcome window must have closed before it too. A 20-day return that starts 5 days before the decision is a leak. Scaling must also use only past data.

Size [E, arithmetic, not run]: 5,000 names over 5,000 days at 32 numbers each is 25 million states and 3.2 GB in memory. Searching all earlier states for every name-day is roughly 10 hours if the host sustains 500 billion operations a second. Narrow the scope by regime, liquidity or rebalance date before reaching for an approximate index.

Looks: showing what happened after similar past states is a counted look, whether it comes from a test, a query or a screen. The lookup therefore returns names, dates and distances only. Outcomes are joined solely by the research runner, which records the look, and the no-look hold covers this today. Enforce it by keeping outcomes out of the `embeddings` table and out of the lookup's database role.

Live use: start without an index, since a filtered exact scan may be fast enough. Add HNSW only when a measured lookup is too slow, and report its overlap with the exact answer. If a frozen book ever uses neighbours, live must run the same exact search as research, not the indexed one.

Text models carry another trap: a model trained after a filing date may already know the outcome. Any text test states the model's training cutoff.

Order of work: the monitor and a dates-only lookup first, in memory with no table ([precedent design](../research/intel-precedent-engine.md)). Stored state vectors come only when a measured lookup is too slow; they need only price and feature data already here. Text embeddings come after. Neither is part of Phases 1 to 6.

## Services and the bus

### Units

All are `BaseBatch` oneshots today. The last column is what would trigger a live form.

| Ingest (one per source) | Writer (one per area) | Live when |
|---|---|---|
| `sec_filings` | `filing_registry`, `insider_transaction`, `fundamental_fact`, `institutional_holding` | A frozen book uses filings intraday |
| `finra_short` | existing `short_interest_writer`; `short_volume` | Not expected; published once a day or slower |
| existing FRED, NY Fed, Yahoo sources | existing `economic_series_writer` | A book trades on a release |
| `news` (no source after 01-09 without a Stocks plan) | `news_article` | A source is chosen |
| none: derived from filings and releases | `scheduled_event` | With its inputs |
| none: derived | `listing_issuer` | Never; nightly is enough |

Ingest writes files and a manifest, never a table. Writers read the manifest and parse. `fundamental_fact` and `institutional_holding` write Parquet; the others insert into Postgres. A crash in one area cannot stop another, and any writer can be rerun from files.

### One envelope

`src/api/envelope.py` already uses the name `Envelope`, so call this `ObservationEvent`:

`event_id` (hash of kind, natural key and revision), `kind`, `source`, `identity_type`, `identity_value`, `event_time`, `available_at`, `availability_basis`, `received_at`, `revision`, `schema_version`, `payload` or (`file_path`, `sha256`).

- `event_id` makes redelivery harmless: writers insert and ignore duplicates. `source` is left out of the hash on purpose. The same trade arrives first in the nightly filing and again in the quarterly set, and must be stored once.
- For filings the natural key is accession, table and line. Whether line order matches between the quarterly set and the filing's XML is unverified; Phase 1 checks it on a sample.
- Documents travel as path and checksum. The file is on disk before the message is published.
- Topics come from `stream_keys.py`, one per area, keyed by identity so order holds within a name.

### The same code for history and live

SEC history and nightly data arrive in different formats: tab-separated quarterly sets against one XML file per filing. One parser cannot read both, so split it:

- Decoders, one per format, only turn bytes into a common record. They hold no rules.
- One `normalize(record)` per area holds every rule: availability, amendments, owners, codes, units. History, nightly and live all call it. It has no clock, database or network access.

Two tests, both needed:

1. Format parity. Take filings covered by a published quarterly set, run their XML through the filing decoder, and compare field by field. Fields that cannot match are named in the test, such as the financial sets rounding period dates to month end.
2. Path parity. Replay a captured day through the batch writer and through ingest, topic and `BaseWriter`. Rows must be identical apart from `received_at`. This must pass before a live unit is enabled.

Each new quarterly set then reconciles the nightly rows for that quarter. Differences are recorded, not overwritten. Features read the same as-of view either way.

### Where a bus is the wrong tool

- History and backfills: files to database.
- Bulk zips and documents: pass a path.
- Steps between research stages: these run in process (DAG invariant 2).
- As-of questions: ask the database.
- State: a topic is not a store; hot state goes to a local checkpoint file.
- Anything published daily or slower with no live consumer: a timer is simpler.

## Do bars go on the same bus?

Yes. I agree with the coordinator's position: same bus, same envelope, a single writer to the bar topic, history from files to the database, research reads the database. Five refinements:

1. A live bar is a first version, not the final one. Alpaca sends `updatedBars` when a late trade changes a finished minute [S], so bars need `revision` like everything else.
2. The nightly canonical selection remains the record. Live bars are kept as what was known at decision time, and the difference between the two is a measured number. If it is large, research on canonical bars overstates what live trading could do.
3. Start without a merger. With Massive gone there is one live vendor, so its ingest daemon is the single writer of the bar topic and there is no raw topic. When a second vendor exists, each vendor moves to its own raw topic and a selector becomes the single writer, using the rules in `src/intelligence/bars/selection.py` so live and batch choose alike.
4. Corporate actions get their own topic and writer. A split changes how earlier bars are read; it is not a bar.
5. The blueprint's limit holds: the bus starts at the frozen book and runs outward. Build nothing until that book names its inputs and its decision time. A book that trades once a day at the open may never need live bars.

## Lessons from the IBKR streaming system

Read from git at `fa773b704`; removed in `49e0b7284`, `778a9f06c` and `770398419`. The owner's memory is right: several vendors by design, failover, gap detection and normalization. Settings listed IBKR alone, so I found no evidence of failover between two live vendors.

### Bring back as design

| Idea | Old module |
|---|---|
| One thin subclass and one unit per vendor, each publishing only to its own raw topic (from the second vendor on) | `base_provider_agent.py` |
| One writer of the bar topic; failover after N silent bars, with failover and recovery both recorded | `provider_merger.py` |
| Calendar-based gap check that re-requests, stops after a limit and records the gap | `bar_auditor.py` |
| Jittered reconnect that disconnects first; refuse to start on an empty or over-cap universe | `base_provider_agent.py` |
| Failed messages stored and queryable, never silently dropped | `dlq_writer.py` |

### Already better in the batch path

| Then | Now |
|---|---|
| Vendor set per asset class in settings, failover state in memory | `selection.py`: a pure function of raw rows and dated policy |
| Normalization inside each adapter | `vendor_ingress.py`: one seam per vendor |
| Gap means a missing timestamp | `gap_plan.py`: also knows "asked, and the vendor had nothing" |
| Partial bars could enter | `complete_bars.py` and the complete-bar gate |
| Overwrites lost history | `write_contract.py`: old values kept in `ohlcv_revision` |
| Few price checks | `scrub_rules.py`, the integrity checks and the nightly reconciliation audit |

A live path should call these modules. The old `bar_message.py`, `bar_normalizer.py` and `bar_accumulator.py` still exist, but the message schema only allows IBKR-era source labels, so it does not fit today's (vendor, kind) model.

### Specific to IBKR

Gateway login and nightly restart, client-id collisions, contract qualification, and error codes with two meanings (162 for "no data", 200 blamed on the gateway). Pacing and subscription caps are not IBKR-only: Alpaca has a rate limit, and its stream limits are unchecked. Two general lessons: one empty answer is not proof of no data (`3e65ea8e5`), and every request needs its own timeout (`ee5dd3772`, a hang of over 25 minutes with nothing logged).

### Faults not to repeat

- The merger's consumer fell back to the latest offset, so a first start or a lost offset skipped waiting bars. An event that matters must start from the earliest.
- Silence was measured from the last bar's own time, so an old gap-fill bar could make the primary look silent.
- Failover state lived only in memory, and was evaluated only when a secondary bar arrived. With one vendor, silence triggered nothing.
- An unknown symbol was treated as a future.
- Processing errors were logged and the bar was lost.
- Latency was measured from the bar's opening time, so it included the bar's own length.
- The aggregator kept its state in Kafka.
- Queues had no limit and drops were not counted until `6c7a90b55`.
- Replay sent placeholder bars until `d6c3c9ab4`, and ran at 10 bars a second, which is unusable for history.
- The streaming universe was the wrong list until `448c6d715`.

Do not rebuild the aggregator with Kafka state, the replay provider, the config outbox, the self-healing engine or the IBKR fetcher. Derive higher timeframes with the batch derivation code.

## Sources

### Insider trades (Forms 3, 4, 5)

- Source: SEC quarterly insider sets, January 2006 on, 83 zips, 887 MB [S]. Eight tables, as filed, amendments as separate rows. Massive Form 4 is the cross-check.
- Before 2006 there is no usable structured history in either source. Massive has almost no Form 4 rows before 2006-10 [M].
- Nightly: SEC daily index, then each new filing. May 2024 had 20,228 Form 4 filings [M], about 920 a business day.
- Traps:
  - The set has a filing date but no acceptance time. Use the end of the filing date first; add acceptance from `submissions.zip` later. The checked Disney filing was accepted at 20:27 New York on its filing date, after the close, so the end-of-day rule matters.
  - Never date by trade date. In three sampled months, 72 to 259 purchase rows were filed 31 or more days late [M].
  - Joint filings repeat trades per owner in Massive (97 to 169 filings a month) [M]. SEC keeps owners in their own table, which avoids it.
  - A missing 10b5-1 flag on older filings means unknown, not "no".
  - A 4/A is a later version, not a second purchase.
- Scale: open-market purchases came from 984 issuers in 2010-08, 866 in 2019-08 and 603 in 2025-08 [M].

### Fundamentals

- Source: SEC Financial Statement Data Sets, 2009 on, 71 zips, 5.45 GB [S]. As filed, with an acceptance time. Massive statements are restated and serve only as dated captures.
- Nightly: XBRL facts for new 10-Q and 10-K filings. Refresh `companyfacts.zip` (1.4 GB) quarterly to reconcile, not nightly.
- Traps: `prevrpt` is set after the fact and must never be a feature. Company-specific tags are missing from `companyfacts` [S]. Before 2009 there are no structured facts; that needs text parsing and is out of scope.

### Filing list, 8-K and filing text

- Source: `submissions.zip` (1.6 GB) for the list, acceptance times and 8-K item codes; the daily index nightly. This should fill the 8-K gaps in 2005 to 2009 and 2013 to 2019 for `src/intelligence/earnings_event.py`.
- Text: keep the captured Massive 10-K sections and 8-K text. All 10-Q main documents since 2002 are about 40 GB gzipped (845 sizing) and roughly 560,000 requests, 16 to 20 hours at 8 to 10 a second [E]. Defer until a text hypothesis is filed.
- Trap: an accession appears once per filer CIK in the index (41,079 rows for 20,228 filings) [M]. Key on accession.

### Institutional holdings (13F)

- Source: SEC 13F sets, May 2013 on, 55 zips, 3.01 GB [S].
- Cadence: quarterly, filed up to 45 days after quarter end.
- Traps: date by filing, never by quarter end. Values changed from thousands to dollars on 2023-01-03 [S]. An amendment either restates or adds holdings, and the cover page says which [S]. Confidential holdings appear late.
- Stays in Parquet.

### Short interest and short volume

- Short interest exists: migration 660 and its writer are the template for every new table here.
- Daily short volume: FINRA files from 2018-08, posted by 6 p.m. New York [S]. Usable from the next session. Files are sometimes corrected later, so keep versions. FINRA's terms of use were not checked.
- Trap: short volume is off-exchange reported volume, not a short position.

### Macro and economic series

- Exists: `economic_series_observation`, FRED with ALFRED vintages, NY Fed and Yahoo. No redesign.
- The timer is installed but disabled, and the last fetch was 2026-10-01. Enable it when a consumer is named; ALFRED keeps the vintages meanwhile.
- Trap: use the release time, not the observation month.

### News

- Massive only, dense from 2021-04, about 0.5k characters an article [M]. No source after 2027-01-09 unless a Massive Stocks plan is kept: the vendor's page lists the news endpoint in every Stocks plan, Starter included (read by the chief 2026-12-26, not verified by us; 843's 01-06 decision).
- Traps: ticker tags mix old and new symbols (META on a 2020-01 article, FB in 2021-03) [M]. Resolve by date and treat tags as vendor labels.

### Events and calendars

- One `scheduled_event` table: event, scheduled time, the time the schedule became known, and revisions. Economic releases come from FRED release records; earnings from 8-K item 2.02, following the 2026-12-19 earnings draft.
- Trap: a past earnings date is not evidence that the date was known beforehand. Store "known at" separately, or leave it unknown.

### A source not yet named

It needs a `DocumentSource` class, a parser, a freshness entry, a statement of what makes `available_at` true, and a filed hypothesis or an expiry date. Without one of the last two, it is not added.

## Load times and disk

| Step | Size | Time |
|---|---|---|
| Insider sets, download | 0.89 GB | 3 min at 5 MB/s [E, speed unmeasured] |
| Insider sets, parse to Parquet | under 1 GB out | about 7 min, one process [E, from Massive Form 4 at 0.6 s read plus 1 s write a month] |
| Financial statement sets | 5.45 GB zipped | 18 min download at 5 MB/s [E]; parse unmeasured |
| 13F sets | 3.01 GB zipped | 10 min download [E]; parse unmeasured |
| Submissions and company facts, one copy | 3.0 GB | 10 min [E] |
| Fails-to-deliver files, 2004 on | about 0.8 GB [E, 550 files at 1.5 MB] | 3 min [E] |
| Nightly insider filings | about 920 requests | 2 to 4 min at 4 to 8 a second [E] |

Zipped total is about 13 GB, perhaps 25 to 35 GB with Parquet [E]. That is about 6 percent of free disk. Do not keep nightly copies of the two big zips; that would be about 1 TB a year.

Speed matters in bulk parsing and in research reads: a full rebuild from files in minutes means a parser fix costs nothing. It does not matter in the nightly fetch, in Postgres loads of small tables, or in seconds-level filing receipt while no book trades on it.

## Build order

Times are elapsed agent time, including tests, one review and the suite at `-n 4`. They are estimates, not measurements, and exclude waiting for the 442 read, a free job slot or an owner ruling.

| Phase | Delivers | Done when | Time [E] |
|---|---|---|---|
| 0 | Massive final captures and probes (table above) | Manifests verify on both hosts | 1 h plus capture time |
| 1 | Insider capture, set decoder, normalize, Parquet, coverage report. No database | See below | 2 to 3 h |
| 2 | `insider_transaction` history load and as-of read, names resolved through `ticker_event` spans. Data ready to test | Table matches Parquet counts; unmatched symbols counted by year | 2 to 3 h, after the 442 read |
| 3 | `submissions.zip`, filing registry, acceptance times, `listing_issuer` | Unmatched CIKs counted by year; acceptance joined to insider rows | 3 to 5 h |
| 4 | Nightly SEC job, filing decoder, freshness entry | Format parity passes; five nights match the index count exactly | 3 to 4 h, then five nights |
| 5 | Financial statement sets to Parquet, as-of read | A restated quarter returns the old value before the restatement | 3 to 4 h |
| 6 | 13F and the CUSIP map | Unmatched share reported by quarter | 3 to 4 h |
| 7 | Live units | A frozen book names a live input; path parity passes | Not scheduled |

Phases 5 and 6 start only when a filed hypothesis needs them. Database loads wait for the 442 read.

### Phase 1 in detail

1. Capture the 83 zips and the SEC's own quarterly full-index form files, with a manifest. The contact address goes in the request header, read by name through Settings.
2. Parse to three Parquet tables: filings, owners, transactions.
3. Reconcile accessions by month against the SEC full index, which is the completeness witness. Massive's index cannot be, because it is empty where the question matters. Massive Form 4 is a second comparison.
4. Count by month: rows with no symbol, amendments, late filings, share of symbols inside a `ticker_event` span.
5. Decode about 50 filings from XML and compare values and line order with the set.

Pass: every month from 2006-01 has filings, 2014-04 to 06 included, and every difference from the SEC index falls in a counted class. One class is known: filings after 5:30 p.m. on a quarter's last business day appear in the next set [S].

It produces counts only: no return, no price join and no look charged. After Phase 2 the test still needs a filed hypothesis, a preregistration and the hold lifted. `listing_issuer` improves the name match later; it is not a prerequisite.

## Do not build

- A catalog or ontology server, or a universal fact table.
- A second identity map beside `ticker_event` and `listing_issuer`.
- Embeddings before a hypothesis needs them, a separate vector database, or a similarity screen that shows outcomes.
- An archive of full submissions (200 to 300 GB) or of the EDGAR daily feed (0.75 to 7.7 GB a day).
- The SEC "Financial Statement and Notes" sets; the smaller sets cover the need.
- Any live daemon, merger or schema registry now.
- History replay through Kafka.

## What this changes in existing documents

| Document | Change |
|---|---|
| Platform blueprint, "Data plumbing" and "Live data" | Extended: envelope fields, ingest per source, writer per area |
| Macro context layer | Its three-times model becomes the general rule; the tables stay |
| Precedent engine design | Done 2026-12-26: counted retrieval uses exact search on a snapshot; pgvector serves lookups |
| Semantic and entity layer, todo 810 | Kept; the SEC insider sets are added as dated evidence |
| Todos 843 and 845 | Reverse "Massive index first"; rule on the 13F pull |
| Hypothesis queue and data register | Remove "EDGAR is closed"; the owner approved SEC on 2026-12-24 |
| `economic_source.py` | Unchanged; `DocumentSource` sits beside it |

## Not verified

- No SEC zip was downloaded: a generic client was refused (403). Row counts, field fill, download speed and parse time for SEC sets are unmeasured. Phase 1 measures them.
- How often the issuer symbol is filled in or wrong. One filing was checked.
- The time zone of `accepted` in the financial statement sets. Compare with the submissions API before use.
- UTC in the submissions API rests on two filings, one summer and one winter.
- Whether `submissions.zip` holds every older filing for busy filers.
- Whether Massive serves 13F before 2013, and whether the 2014 hole is in Massive or in our capture.
- FINRA's terms of use.
- Speed of any similarity search on this host, in memory or in pgvector.
- Whether Alpaca sends a bar for a minute with no trades, and its connection limits.

## Source pages

- Insider sets: https://www.sec.gov/data-research/sec-markets-data/insider-transactions-data-sets and https://www.sec.gov/files/insider_transactions_readme.pdf
- Financial statement sets: https://www.sec.gov/data-research/sec-markets-data/financial-statement-data-sets and https://www.sec.gov/files/financial-statement-data-sets.pdf
- Statement and notes sets: https://www.sec.gov/data-research/sec-markets-data/financial-statement-notes-data-sets
- 13F sets: https://www.sec.gov/data-research/sec-markets-data/form-13f-data-sets and https://www.sec.gov/files/form_13f_readme.pdf
- Submissions, company facts and bulk zips: https://www.sec.gov/search-filings/edgar-application-programming-interfaces
- Access rules and indexes: https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data
- Daily index: https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/
- Daily feed sizes: https://www.sec.gov/Archives/edgar/Feed/2024/QTR2/
- Filing dates, Regulation S-T Rule 13: https://www.law.cornell.edu/cfr/text/17/232.13
- Fails to deliver: https://www.sec.gov/data-research/sec-markets-data/fails-deliver-data
- FINRA short volume: https://www.finra.org/finra-data/browse-catalog/short-sale-volume-data/daily-short-sale-volume-files
- FINRA short interest: https://www.finra.org/finra-data/browse-catalog/equity-short-interest/files
- ALFRED vintages: https://fred.stlouisfed.org/docs/api/fred/realtime_period.html
- pgvector: https://github.com/pgvector/pgvector
- Alpaca stream: https://docs.alpaca.markets/docs/real-time-stock-pricing-data
- Filings checked: https://www.sec.gov/Archives/edgar/data/919567/000143774926031438/0001437749-26-031438-index.htm , https://www.sec.gov/Archives/edgar/data/1744489/000174448926000025/0001744489-26-000025-index.htm , https://www.sec.gov/Archives/edgar/data/1001039/0001225208-10-002912.txt

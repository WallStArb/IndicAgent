# Massive admission: database-side onboarding design

Author: session indicagent-22, 2026-11-10, at the lead's assignment (indicagent-d8), for todo 600's admission
Status: ruled by the lead (indicagent-d8, 2026-11-10; section 11), executed (admission 2026-11-10 to 2026-11-16; step 7 and Part F done, `docs/operations/massive-step7-runbook.md`). Condensed 2026-12-12 to the decisions, the pre-registered constants and the sections that code and the glossary cite (3, 5, 6, 7, 8, 8b, 8c, 11); the full text, with every dated amendment, stands at commit `ebcbf9f7a`.
Informed by: the design review (`docs/plans/archive/2026-11-10-massive-admission-refinement-review.md`), todo 600 (`git show f68a7b47b:.planning/todos/completed/600-massive-flat-files-all-history-vendor.md`), `docs/plans/2026-10-12-unified-raw-bar-table-design.md`, `docs/foundation/canonical-truth-registry.md`, `src/intelligence/bars/{vendor_kind,vendor_ingress,selection,daily_rule,integrity_checks}.py`, `services/{bar_load,ohlcv_ingress_contract}.py`, `scripts/ops/bars/{ops_source_policy,ops_bar_load}.py`, the downloader `scripts/infrastructure/massive/massive_download.py`, read-only schema and data queries (2026-11-10).


## 1. Scope

Todo 600's admission: vendor and kind codes in `ohlcv_raw`, the reader and 5m aggregation, the adjustment basis, the ticker to entity map, the `bar_source_policy` switch, and the documents that move with it. Out of scope: offsite backup (waits on the owner's destination), the post-admission deletion list (its own doc, Opus-reviewed before anything executes), and post-2016 consolidation onto one vendor (pulled forward, see the section 8 amendment of 2026-11-11).

## 2. Facts that shape the design

- Archive: `minute_aggs_v1` (86.8 GB) and `day_aggs_v1` (1.0 GB), 5,829 trading days each, 2003-09-10 to date. Columns `ticker, volume, open, close, high, low, window_start, transactions`; `window_start` in nanoseconds. About 7,700 tickers and 0.85M minute rows per 2003 day. Dotted tickers (BRK.B, HEI.A) match our stored symbols.
- `ohlcv_raw.symbol` has a foreign key to `instruments(symbol)` (1,551 rows, 1,529 active). 338 of 341 raw chunks are compressed.
- Every stored price is split-adjusted (onboarding SOP, "Price-only bars"; Alpaca kinds by definition). Massive files are unadjusted. The daily rule already rescales unadjusted series from `corporate_action_current` (`daily_rule.py` d2-v5 path), so a corporate-action input to selection has precedent for 1d; 5m selection has none.
- IBKR pre-2016 5m holds zero-volume bars (89,165 of 732,880 in a four-name sample); Massive has no row for a bucket without trades.
- Alpaca SIP is Polygon's feed, the same upstream as Massive. From 2016 Massive agreeing with Alpaca is expected, not independent evidence (section 8a).
- The downloader (committed 07c70a806) records key, size, sha256 and `downloaded_at` in its manifest and skips a file whose size matches. The vendor's LastModified and ETag per key are captured out of band in `data/massive/manifest/servetimes_*.jsonl`.

## 3. Vendor and kinds

CVR `bar_vendor` code `massive` (who served the bar; Alpaca-via-Polygon stays `alpaca`). CVR `bar_kind` codes:

| kind | meaning | timeframe |
|---|---|---|
| `sip_flat_agg` | Massive minute aggregates cut to the NYSE regular session and aggregated to 5m by our reader (section 4); unadjusted | 5m |
| `sip_flat` | Massive day aggregate as served; unadjusted | 1d |

Both are session-bound kinds: `sip_flat_agg` joins `SESSION_BOUND_KINDS` in `selection.py`, whose `partition_session` already drops off-grid stamps. No new session-cut mechanism. The 1d kind is settled by the day-against-minute check (section 8a): if Massive day bars differ from the regular-hours aggregate of its minute bars on close on more than 1 percent of names in any era (extended-hours trades are the likely cause), 1d is instead built from the regular-hours minute rows under kind `sip_flat_agg` at 1d, and the served day file stays archived only.

The `_agg` kind amends the unified design's "raw holds what the vendor served only": a reader may store an aggregate of a finer served timeframe under a kind that says so. Todo 600's storage ruling already decided this (5m aggregated by us, 1m loaded only on demand); the amendment text goes into the unified design in the same commit.

Code that must name the new vendor and kinds before any load (each read raises on an unmapped pair today): `LABEL_TO_VENDOR_KIND`, `VENDOR_SERVED_KINDS`, `BAR_KINDS` (`vendor_kind.py`); the source label and route (`sources.py`); `VOLUME_BASIS_BY_VENDOR_KIND`; `RAW_DAILY_SERIES` and `RAW_DAILY_SESSION_ZONE` (daily rule); the canonical-kind map (section 5).

APR: one key, `infra.massive.artifact_max_answer_lag_days` (section 4). The rounding rule, the one-traded-minute bucket rule and the session cut are definitions, not tunables, so they are code constants with a test, not APR keys (a switch on any of them would change canonical without a reselect). Chunk size reuses `bar_load.CHUNK_ROWS`.

## 4. Reader, aggregation and serve time

No `history_leaf("massive")`: the fetch stage is the downloader plus its manifest, which is also the completeness proof. A pure Ring 1 reader (`src/intelligence/bars/massive_flat.py`) turns one day file into per-ticker 5m frames:

1. Cut minutes to the NYSE regular session first (open inclusive, close exclusive, early closes from `nyse_sessions`, including the irregular 15:56 close of 2005-06-01). Cutting before aggregation keeps an after-close minute out of the last bucket.
2. Bucket by the 5-minute floor of `window_start` in UTC; whole-hour ET offsets align the buckets with 09:30 and the 13:00 early closes (checked on all 52 such sessions).
3. Per bucket from traded minutes only: first open, max high, min low, last close, summed volume. A bucket with no traded minute has no bar (no fill).
4. Volume: sum the minute volumes (fractional in files from 2026-02-23), then round half to even once per bucket, in the reader. `frame_to_raw_rows` does `int(v)`, which truncates, so the reader hands it integers. The column stays bigint; changing it would be a compressed-hypertable migration for at most half a share per bucket. The fractional values stay in the archived file, and the change is recorded as a definition epoch (section 7).
5. `transactions` is not loaded now.

`VendorIngress`: the Massive row's `read_artifacts(dir, symbols)` reads a day range and filters to mapped symbols. One ingress call loads one day file group, so `answered_at` is per file, not per symbol.

Serve time and restatement. Raw is last-wins by serve time, so every row needs the vendor's serve time, not our download time. LastModified and ETag per key are in `data/massive/manifest/servetimes_*.jsonl`; `answered_at` is LastModified from there. Still open in the downloader: re-fetch when the ETag changes, not only when the size changes, and keep the superseded file beside the new one (archive as delivered). `ops_bar_load` checks `answered_at` against the Alpaca lag key, which a years-old file fails; the Massive row uses `infra.massive.artifact_max_answer_lag_days` instead, and the check becomes "LastModified is after the file's trading day", since a historical file is legitimately served years later.

Lineage: each `ohlcv_load` row records the file key, ETag and sha256 in its detail, so a bar traces to the exact file bytes.

Amendment 2026-11-10 (refinement review d386cac3a): the load path joins the downloader manifest to `servetimes_*.jsonl` on ETag and fails loudly on mismatch; a mismatched key means the recorded LastModified is not the serve time of the file on disk, and `answered_at` (temporal integrity, section 10) would be silently wrong. The downloader's ETag-based re-fetch (still open above) is load-bearing for the nightly-update decision too: it stays a step 0 precondition, and the size-skip path must not fire on an ETag change with equal size.

## 5. Adjustment basis

Raw stores Massive bars as served (unadjusted). Canonical stays split-adjusted on today's convention, so selection rescales Massive-sourced rows by the split factors in `corporate_action_current`. This extends the d2-v5 precedent from 1d to 5m.

- Pin: `corporate_action` is append-only, so the batch record stores the `recorded_at` horizon (or batch id) of the corporate-action rows the selection read. No snapshot hash. `ops_selection_gate --compare` reads the same horizon and gains the rescale, or it reports every Massive row as a difference.
- Canonical kind: canonical copies the raw (vendor, kind), and about 15 scripts join canonical back to raw on it. A canonical Massive row holds adjusted prices, so it carries canonical kind `sip_flat_adj` via `_CANONICAL_KIND_FOR_RAW`, and the raw join maps it back explicitly. The kind never says unadjusted for adjusted prices.
- Missing splits. D7 `split_continuity` checks recorded splits only. A split missing from `corporate_action` (394 rows today) would leave an unseen step in canonical. Two gates before step 5: reconcile Massive's splits endpoint against `corporate_action` for every mapped name (differences listed, recorded under a new `inferred_by` code `massive_reference`, which needs the CHECK widened), and a seam detector run over the Massive raw series for steps with no recorded split.
- Rescale rule (owner-lead ruling 2026-11-10). Selection applies every `corporate_action_current` row with action_type `split` or `reverse_split`, effective_date on or after the bar's session date, `recorded_at` at or before a pinned horizon, and effective_date not after the horizon's New York date (a split not yet executed must not rescale history: real prices at the horizon are still pre-split). The horizon is an explicit `horizon` parameter of `select_and_write` and `--horizon` of `ops_selection_gate --compare`, resolved once at call start, returned in the result and recorded in the run detail; no migration. Limitation: the data carries no declaration date, so a rebuild is an as-of-horizon snapshot, and `recorded_at <= horizon` is the only point-in-time control. A Massive winner with no split row passes through unscaled but carries `sip_flat_adj`: the unreconciled-split hazard is closed by ordering (step 4 reconciliation applied and its gate passed before the step 7 policy switch), not by a marker in code.
- Late splits. A split recorded after selection changes the factor for the whole earlier history. The split writer's commit triggers a reselect of every Massive-sourced span of that name before its next canonical read; until that runs, D7 holds the name (a new required check `split_horizon_fresh`: the selection's pinned horizon covers every split row of the name).
- Daily rule: the 1d stale-scale logic must rescale Massive 1d by every recorded split, not only `calendar_audit` rows, or it quarantines Massive 1d. This is a rule version bump with its own review.

Amendment 2026-11-10 (refinement review d386cac3a): future-dated corporate actions exist in the captures, splits to execution date 2027-01-13 and dividends to ex-date 2030-12-13, so this section carries an announcement-time gate explicitly. Every reference-derived corporate-action row (`inferred_by = massive_reference`) carries `recorded_at` = capture time, and selection never joins a reference-derived row by effective or ex date alone; it gates on the recorded announcement time. The gate lives in the reference-derived subset, not in canonical's stored convention (adjusted on today's knowledge), which is exactly why the subset needs it.

## 6. Ticker to entity map

The risk: a ticker string is reused (AKTS, CART, EXE, DOW). Massive `EXE` in 2010 is a different company from our `EXE`. Loading it under `EXE` is a silent wrong answer, and raw is permanent.

Todo 600 says raw holds Massive keyed by ticker as of the date and the entity map joins at selection, never inside raw. `ohlcv_raw` cannot do that today: its symbol is a foreign key to `instruments`, and selection reads raw by symbol. Two ways, my recommendation first:

A. (Recommended) The archived files are the as-served, ticker-keyed record, permanent under the storage ruling. `ohlcv_raw` holds the mapped projection, loaded only inside an evidenced ticker span, and every Massive load records the `ticker_event` id it used. A wrongly mapped span is then retractable by load id: a retract path (the parked supersede tool, scoped to mapping-scoped Massive loads, logged to `ohlcv_revision` with origin `mapping_retract`) is a precondition of the first raw load. This is a written amendment to law 528 for one case (a load whose identity premise was wrong), owner-approved.

B. Drop the foreign key for vendor `massive` by storing the served ticker in raw and joining the map inside selection. Faithful to todo 600's wording, but it changes every raw-by-symbol reader and selection's key. More mechanism for the same outcome.

Mapping evidence (stage 1, current names only):

1. Anchor today's identity outside Massive: IBKR contract details give ISIN for every held instrument (free, not captured today). Massive ticker details give share-class FIGI and CIK. Match on share-class FIGI, cross-checked through ISIN. CIK alone maps the wrong share class (BRK.B, BF.B, HEI.A, MOG.A, UHAL.B are held), so it never decides.
2. Walk Massive ticker events backwards through renames, so a name's history under an earlier ticker is found, and cut where the same string changes FIGI.
3. Check price continuity against incumbent bars at each span edge, by level over the span, not by the junction step (the 592 rule).
4. A span without that evidence is a gap: the name keeps the incumbent for the span and goes on a list for the owner. Rows outside spans, and tickers with no instrument, stay in the archive only; the manifest counts them per day.

Amendment 2026-11-10 (refinement review d386cac3a): measured limits of the walk-back. Delisted rows in the tickers universe carry no identifiers (no cik, no composite_figi, no share_class_figi), and per-ticker events answer only for active tickers: 23,040 of 36,869 events responses are NOT_FOUND and all of them are delisted-format queries; all 13,829 OK responses are active queries. The 15,448 events are every one of type `ticker_change` with no from/to, so the response body's `composite_figi` is the only join key across a chain (verified: A, Agilent, BBG000C2V3D6, listing AWD to 2005-11-23 then A from 2003-09-10). The mechanism is therefore FIGI-grouping of the per-ticker events responses, not a per-ticker walk of dead tickers. The step 3 gate records the measured NOT_FOUND rate, and the loader parses body status, not HTTP status: NOT_FOUND arrives as HTTP 200 with a NOT_FOUND body. Stage 2's dead-name identifiers must come from outside Massive (SEC, hand-lists); Massive's endpoints do not answer for dead tickers.

Stage 1 deepens and cross-checks the history of current names. It does not remove survivorship, because the universe is still current names. The caveat lifts only at stage 2 (historical instrument rows for dead names, a point-in-time membership table, the key rule for reused tickers, an owner-approved SOP exception). The caveat wording moves in the step 7a commit and says this, citing the presence rate measured under section 8a. It also states the residual (refinement review d386cac3a): pre-2016 adjustment correctness rests on Massive alone plus the load checks, since there is no independent vendor comparison for the pre-2016 span.

Glossary entries first: `issuer` (CIK, LEI), `security identifier` (share-class FIGI, CUSIP, ISIN, dated, append-only), `ticker_event` (dated span of a ticker string on a security). Reuse `listing_venue` and `listing_end`. Massive and IBKR reference responses are stored raw as served (vendor, endpoint, key, as-of date, body, served_at; last-wins with revision).

Amendment 2026-11-10 (refinement review d386cac3a): the dated directory + `manifest/YYYYMMDD.jsonl` reference layout is canonical for any future capture (the undated `capture_log.jsonl` + `pageNNNN.json` layout collides on a second run). The loader ingests both manifests once, records which layout each row came from, and carries the manifest line's sha256 into the reference row's lineage (section 10). Splits and dividends exist in both captured families; both stay, as the two witnesses they already proved to be (the families agree on the AAPL and NVDA rows).

## 7. Definition epochs

A small append-only dated table per vendor and column recording a change of meaning: Massive volume fractional from 2026-02-23 (rounded per bucket), the 23/5 SIP session from 2026-12-06 (regular-hours cut unchanged). Read by the loader to tag rows and by feature code that must not mix definitions. Lands with admission; glossary entry first.

## 8. Switch sequence (done)

Defaults before the switch (2026-11-10): 5m and 1d `ibkr` [1990-01-01, 2016-01-04), then `alpaca` with `ibkr` fallback; 15m and 1h `derived`; 1m `ibkr`; 4h closed. The policy table is append-only with an EXCLUDE on overlap among unretired rows. Steps as executed:

0. Preconditions: the owner's admission call; downloader serve-time capture and the archive verified against the manifest (all 11,658 keys re-statted 2026-11-10, ETag and size drift empty); the reference tree tarred to `data/backups/massive-reference-2026-11-10/reference.tar.gz` (530 MB); the writers that read canonical quiesced (D7 bar audits, split detection, the dividend writer, corpus rerun services, the selection gate). Offsite backup was deferred by the owner (2026-11-10).
1. Migration: CVR codes, the APR key, the `inferred_by` CHECK, definition-epoch, identity and reference tables (migration 586).
2. Code, each its own plan: the reader, the vendor and kind maps of section 3, the session-bound kind, the canonical-kind map, the 5m rescale in selection and in `ops_selection_gate --compare`, the `split_horizon_fresh` D7 check, the mapping retract path.
3. Reference load and ticker spans; gate: every instrument has a span or is on the gap list. The loader parses the body status, not the HTTP status (NOT_FOUND arrives as HTTP 200).
4. Split reconciliation and seam detection (section 5); gate: no unexplained difference.
5. Raw load per year, newest first, 5m then 1d, through the bulk path (`docs/plans/2026-11-11-bulk-raw-load-path-design.md`), which defers selection while Massive is ranked in no policy row; every year reports `RAW-ONLY`. Gate per year: `ops_selection_gate --compare` before and after, with `after.unselected_slots - before.unselected_slots` equal to the year's Massive-only count and every other total unchanged; row balance (traded minutes in, bars out, unmapped excluded and counted). 1d is derivation-owned, so its gate is the row balance alone.
6. Load checks over loaded raw (section 8a) for every mapped name; a name outside a check is listed, a systemic failure stops the switch.
7. Canonical rebuild (owner 2026-11-10: start the compute bars fresh at admission). Canonical is a pure function of raw plus policy, so a drop and one-pass rebuild replaces per-year reselects (the derived 15m and 1h bars were built from IBKR zero-volume constituents). Summary card first (derived data is dropped only after its card exists), policy through `ops_source_policy --plan`, `TRUNCATE` (never a row-level DELETE on a compressed hypertable), span-major chunk-aligned rebuild through the load engine. Hard abort preconditions re-run immediately before TRUNCATE: no foreign key references canonical, and the 1m rows are accounted for (chunks mix timeframes, so keeping 1m while rebuilding the rest cannot be expressed; the named fallback is a new table and a name swap). Policy per span: 5m and 1d Massive primary with no fallback (an IBKR fallback would hand whole sessions to IBKR through its zero-volume bars), the identity gap list through symbol rows, 15m and 1h derived from the rebuilt 5m. The byte-exact reproduction of 2016+ proves mechanics only; it cannot see a broken rescale, a daily-rule bump or a misrouted kind, so three additions were made: (a) the seam-continuity witness, (b) the NVDA rescale canary (a unit test, data-independent) and (c) the section 6 caveat stating the pre-2016 residual; unit canaries on the Massive code paths followed (runbook Part D).
8. Docs moved with step 7 (section 9). 9. The corpus rerun stays behind the data-complete gate (186-32); admission does not open it.

Raw IBKR pre-2016 rows stayed permanent until the owner's Part F ruling (2026-11-13, ledger E22); only selection changed.

## 8b. Amendment 2026-11-11 (lead indicagent-32): Massive as the single source for the whole archive span

Decision: Massive becomes primary for 5m and 1d over the entire archive span (2003-09-10 to the archive end, 2026-11-09), not only before 2016-01-04. Reasons: one adjustment path (raw is as served and unadjusted, and our corporate-action rescale is the only adjuster, while Alpaca is adjusted as served at capture time and can carry capture-epoch seams inside one span); no IBKR zero-volume bars or cent-rounded prices; and Alpaca SIP is the same Polygon tape, so it adds no independent evidence. The plan is one month, so the archive ends at the lapse: Alpaca's nightly capture stays primary for days after the archive end, and the Massive-to-Alpaca seam sits at that date, not at 2016.

Two policy stages, in this order, so the byte-exact check keeps testing the rebuild mechanics:
1. Stage 1 is step 7 exactly as written: Massive primary before 2016-01-04, post-2016 canonical reproduced byte for byte from unchanged Alpaca and IBKR raw.
2. Stage 2 is its own `ops_source_policy --plan` after the 2016 to 2025 loads and their section 8a load checks pass: Massive primary from 2016-01-04 to the archive end, Alpaca after it and as fallback only for gap-list names, IBKR retired from selection. It gets a reselect and a `--compare` report per year (expected differences are the Alpaca capture-epoch seams and rounding, classified under 8a), and the seam at the archive end is witnessed by level continuity like the 2016 seam.

## 8a. Load checks

Owner 2026-11-10: Massive is used regardless, so there is no separate pilot and no admit or
refuse verdict. The checks below replace the pilot basis study (`git show f68a7b47b:docs/plans/archive/2026-11-09-massive-pilot-basis-study.md`). They decide how each name and span is loaded, never whether Massive is used. Massive is the yardstick: a disagreement with IBKR or Alpaca is an incumbent defect when a third witness agrees (Massive's own continuity across eras, an exchange-official close, a filing-dated split), and unresolved otherwise. From 2016-01-04 Alpaca agreement carries no weight on units, session or scale (same upstream); IBKR is the independent arm. Survivorship is measured and disclosed (presence by era, the names missing), never a gate.

Two outcomes, nothing in between: a name or span outside a check keeps its incumbent through a symbol row and goes on the gap list; a systemic failure (units, session offset, internal consistency) stops step 7 until fixed.

| Check | Rule | Outside it |
|---|---|---|
| Identity | Ticker-as-of map for the compared names, evidence not from price (FIGI, ticker events, IBKR contract details, filings), frozen and hashed before comparison. Known corrections: MTCH is `IACI` in Massive's 2010 files, RSPF is `RYF`, QQQ is `QQQQ`. A pair with daily return correlation under 0.9 over the era is identity-unresolved, never a scale finding. | gap list |
| Adjustment factor | Never fitted from the compared series. Source: the corporate-action list frozen and hashed before comparison (Massive's splits endpoint, captured under todo 600 and reconciled per section 5, labelled non-independent). Name-eras pre-classified: no action, splits only, non-split adjustment. Price and scale checks apply to the first two; the third (IBKR `smart_trades` carries non-split adjustments no split table reproduces, 103 of 286 factor-off names in the 2010-03 probe) is a convention difference. | listed |
| Price agreement (5m and 1d) | A bar agrees when abs(Massive / factor - incumbent) is at most half the incumbent's stored price increment plus 1 bp (IBKR stores adjusted prices at cent precision: NVDA's 2010 close of 0.46 carries about 108 bp of rounding). At least 99 percent of matched bars agree per name-era and 99.5 percent vendor-wide. Disagreements classified: rounding, last-print eligibility, scale, time shift, other (above 0.5 percent vendor-wide: investigate before any switch). | name: gap list; vendor-wide: stop |
| Scale factor (the 587 class) | Per name-year, median log close ratio within 10 bp of 0 after the factor. | listed with factor and actions in window |
| 5m comparison | Window start, after the RTH cut, traded buckets only (incumbent volume above 0). Zero-volume incumbent bars and incumbent traded buckets Massive lacks are counted and listed, never assumed no-trade. | listed |
| Day file against minute file | Per era, day O, H, L, C, V against the RTH and the all-hours aggregate of the same day's minutes (2003-09-10: close differs from the RTH aggregate on 1,976 of 7,716 names, volume on 4,273). If close mismatches on more than 1 percent of names in any era, 1d is built from RTH minutes (section 3) and the served day file stays archived only. | systemic: decides the 1d kind |
| 1d census | Every held name, every session, all of O, H, L, C against incumbent 1d (the day files are about 1 GB), plus the ten sessions either side of each todo 592 disputed date (592 names and OKE). | gap list |
| Volume bands | Per era and per listing exchange, median IBKR/Massive ratio in 0.8 to 1.25 (measured p50 0.943, p1 0.537, p99 1.572); at most 2 percent of names outside 0.5 to 2.0. Name-level basis differences inside the bands stay labelled data (todo 518). | systemic: stop (units) |
| Record sanity | High at or above max(open, close) and low at or below min(open, close) on 99.9 percent of bars; price strictly positive, volume at or above zero, (ticker, window_start) unique, on minute and day files. | systemic: stop |
| Session | No systematic offset against the NYSE grid, early closes and the post-DST days included (a seeded draw of days, seed recorded, at least one early close and one post-DST day per era). | systemic: stop |
| Publish lag, manifest | Time each of the last 20 sessions' files first appeared (LastModified in `data/massive/manifest/servetimes_*.jsonl`) as lag after the 16:00 ET close; every NYSE session in the archive range has both files, parsing, with row count and sha256 (5,829 of 5,829 per dataset on 2026-11-10). | informational (feeds the nightly-update decision) |
| Survivorship | Delisted names (from `listing_end` and a hand-list): bars run through the last exchange session with a last price consistent with the delisting event; OTC afterlife is out of coverage. Presence by era and the missing names recorded. | disclosed in the caveat text |


Amendments kept (full text at `ebcbf9f7a`):

- 2026-11-10: disagreement ledger rows (name, span, claimed defect, witness citations, verdict, deciding session); witness precedence order: a filing-dated corporate action first, then the exchange-official close, then Massive's own continuity across eras, and the 2016+ Alpaca arm corroborates and never outranks; Massive's own day close is an exchange-official close but it is Massive, not a third party, so the IBKR 1d row witnesses only Massive-vs-IBKR disputes (it would be circular inside a Massive-internal check) and the day-vs-minute check rests on Massive's own official-close status; the check runner emits a complete partition of the mapped universe (pass, gap list, stop per name-era) and a partial run reports as partial; Alpaca capture-epoch seams are a named class.
- 2026-11-12 (todo 610): the day-file-against-minute check puts every era over the 1 percent close limit, and the section 3 fallback (build 1d from RTH minutes) is rejected. The day-file close is the official consolidated close; it matches neither the last RTH minute close nor the 16:00 bar on 14 percent (2024) to 76 percent (2008) of names. Massive 1d is the served day file with a labelled volume basis; the 2003 to 2007 close convention is unresolved and needs a third witness before those eras feed a daily test.
- 2026-11-12 (owner: IBKR 5m is too costly to retrieve en masse): a name-level failure is a flag, not a swap to IBKR. The name-era stays Massive-primary, its row goes to the data adjacency register, and the research panel excludes flagged name-eras by rule. Only the identity gap list keeps IBKR. IBKR is a detector, not an adjudicator; where it holds no data Massive pre-2016 rests on its internal checks and the flags, and that residual is disclosed.
- 2026-11-12 (round 5, after independent review): the era rule was replaced because a systemic defect could not stop an era. Reference period 2014 to 2026, where Massive agrees with IBKR 1d on returns at 99.9 percent or better. An era is a systemic stop when a counter (share flagged on price agreement, share in a level class, share sharing one implied factor) exceeds the larger of 3 times its reference-period maximum and 2 percent of judged names; an empty clean set is never ok. Raw residual above 0.5 percent fully explained by size-capped convention classes is `ok_convention`; an unexplained `other` above 0.5 percent is a stop unless at most 50 names carry it. The 1d verdict is `unresolved` in every era where the raw return residual exceeds 0.5 percent (2003 to 2013 on the data then). Outcomes are separated: not_listed_in_era, no_detector, unmapped, flagged, unresolved, stop. The vendor-wide 99.5 percent agreement rule is superseded.

## 8c. Amendment 2026-11-13 (lead ruling after the no-IBKR switch measurement): identity witness for gap-list spans

Declared before the pass is built or run. The owner removed IBKR (todo 600, ruling 2026-11-13) and canonical becomes Massive for every date it has. A gap-list span (the identity map could not place the name in Massive's files) has no source before 2016-01-04 under that policy: 640,734 1d slots on 373 names, mostly `before_first_event`. Before step 7 runs and before IBKR raw is deleted (runbook Part F), one read-only pass asks, per span, whether Massive's files hold the same security under a candidate ticker. IBKR's stored raw is used ONCE here as evidence, before its deletion; it is never a source of canonical. A placed span enters the identity map as a dated amendment through the map's own writer, never a hand edit, and the gap list shrinks before step 7.

- Scope: every gap-list row of the pinned map (scope `span` or `instrument`), clipped to [2003-09-10, archive end). Rows with reason `asset_class_outside_vendor` are out of scope (no Massive kind serves them).
- Candidate tickers per span: the name's own symbol, every ticker of its `ticker_event_current` rows, and every ticker in the gap row's `detail` (the events chain or the first event). Each candidate is tested on its own; Massive's 1d day files (`day_aggs_v1`) are read for that ticker over the span.
- Witness series: IBKR's stored 1d raw (`ibkr`/`smart_trades`) of the same instrument, as served (split-adjusted by IBKR).
- Level basis: Massive's close divided by the cumulative split scale of the session (`split_rescale.scales_for_sessions` over `splits_known_at(read_split_rows(symbol), now)`, the frozen market splits selection itself applies).
- Return agreement (the 8a tolerance): consecutive matched sessions (consecutive in both series); a pair agrees when `|ln(cM_t / cM_t-1) - ln(cI_t / cI_t-1)| <= tau(cI_t) / cI_t + tau(cI_t-1) / cI_t-1`, `tau(p) = 0.005 + 1e-4 * p` (half IBKR's cent increment plus 1 bp). Prices are split-rescaled first, so a split day compares like any other day.
- Level: the per-session log ratio `ln(cM_adjusted / cI)` over the matched sessions has an interquartile range at most 50 bp and a median within 1 percent of zero (the frozen splits explain the level; a stable offset beyond 1 percent is an unexplained adjustment and does not place).
- Decision per (span, candidate): `placed` when at least 100 consecutive pairs exist, at least 99 percent of them agree, and the level test holds. Otherwise `thin` (fewer than 100 pairs, 5m is then read the same way on 5m bars before the span stays a gap), `returns_disagree`, or `level_unexplained`. A span is placed by exactly one candidate; two placing candidates is `ambiguous` and stays a gap. Every other decision stays a gap.
- Output: `identity_witness_placed.csv` (symbol, span, candidate ticker, matched sessions, pairs, agreeing pairs, return share, level median, level IQR, splits applied, decision) and a per-decision summary. The map amendment consumes only `placed` rows.

| Constant | Value | Provenance | Meaning |
|---|---|---|---|
| `WITNESS_MIN_PAIRS` | 100 | [lead ruling 2026-11-13] | consecutive matched return pairs a placement needed; evidence only since the 2026-11-13 amendment |
| `WITNESS_RETURN_SHARE` | 0.99 | [lead ruling 2026-11-13, the 8a name-era bar] | share of pairs that agree; evidence only since the 2026-11-13 amendment |
| `WITNESS_INCREMENT` | 0.01 | [conventional] | IBKR's stored price increment (cent) |
| `WITNESS_LEVEL_IQR` | 0.005 (log) | [8a STABLE_LEVEL_IQR] | the level is stable |
| `WITNESS_LEVEL_TOL` | 0.01 (log) | [8a WITNESS_TOL] | the frozen splits explain the level |
| `IDENTITY_MIN_CORRELATION` | 0.9 | [8a identity gate; 8c amendment after the first calibration, 2026-11-13] | correlation of daily log returns of matched consecutive sessions needed to place (replaces `WITNESS_RETURN_SHARE` as the decision rule) |
| `IDENTITY_MIN_RETURNS` | 20 | [8c amendment 2026-11-13] | returns needed after the split-sized exclusion; fewer is `thin` |
| `IDENTITY_SPLIT_LOG_RETURN` | ln 1.5 | [8c amendment 2026-11-13] | a return with absolute log above it is dropped as split-sized |
| `SPLIT_LIKE_TOL` | 0.005 | [8c amendment 2026-11-13] | a factor exp(abs r) within 0.5 percent of a split ratio is dropped |
| `SPLIT_LIKE_RATIOS` | integers 2 to 20, 1.5, 2.5, 3.5, 4/3, 5/3 | [8c amendment 2026-11-13] | the split ratios for that exclusion |
| `TENURE_GAP_DAYS` | 7 | [8c second amendment 2026-11-14, after the documentary witness review] | calendar-day gap between consecutive in-span tenure sessions above which a ticker reads as reused; sets the `tenure_uncaptured` flag only, never places or withholds |
| `CALIBRATION_LIST_BEFORE` | 1995-01-01 | [8c amendment 2026-11-13] | positive calibration set: captured list date before this |
| `CALIBRATION_SIZE` | 10 | [8c amendment 2026-11-13] | positive calibration set: the first 10 eligible by symbol (gap reason `before_first_event`, span from 2003-09-10, own-symbol-only events chain, no delisted row of another FIGI, then at least 100 IBKR sessions in the span and a candidate ticker in the captured chain) |

Amendments kept (full text at `ebcbf9f7a`):

Amendment 2026-11-13 (lead review of 8c, before the pass was built or run): return agreement proves the same ticker tape, not the same security. IBKR and Massive both key on the ticker, so for a reused ticker or a SPAC shell both carry the predecessor's bars under today's ticker and agree. Agreement stays necessary (it catches a vendor carrying a different tape); placement also needs security continuity over the span, read only from the captured references (`reference_raw`, never a live call):

- Listing: the name's own `list_date` from its captured overview answer (`<symbol>@active`) is on or before the span start. A later list_date makes the span `predecessor_history` (a gap, whatever the agreement says: TKO lists 2023-09-12, DKNG 2020-04-24, SOFI 2021-06-01, HWM 2016-10-18). A missing overview or list_date is `identity_evidence_missing` (a gap).
- No predecessor marker inside the span: a `ticker_change` event of the name's composite FIGI dated inside (start, end); a gap reason that itself records mixed identity (`ticker_claimed_by_other_security`, `event_chain_head_mismatch`); a captured delisted row of another FIGI (or none) giving up the candidate ticker on a date after the span start (a reused ticker), or an undated delisted row of another FIGI holding it (it cannot be placed in time, so it cannot be excluded). Any marker makes the span `predecessor_marker` (a gap).
- Not available in the capture: the overview is one as-of-capture answer per ticker, so a CIK change or a name change inside the span cannot be read; no merger or SPAC corporate action is captured. The listing test is the guard for those cases, and the calibration below measures it.
- Calibration, in both directions, on the real captured references, run before any placement is used: every one of the 34 `predecessor_history` names of the switch measurement (1d) comes out not placed; and 10 long-listed names whose gap is only an events-coverage artefact come out placed. The 10 are chosen by a rule fixed before looking at any witness result: gap reason `before_first_event`, span starting 2003-09-10, captured list_date before 1995-01-01, the events chain holding only the name's own symbol, and no delisted row of another FIGI for that symbol; the first 10 by symbol. If either direction fails, the rule is revised by a further dated amendment, never by moving a constant.

Amendment 2026-11-13 (lead ruling after the first calibration, before the rerun): the first calibration run of the rule above passed the negative direction (34 of 34 predecessor names `predecessor_history`) and FAILED the positive direction (0 of 10 placed: 4 thin, 5 returns_disagree, 1 level_unexplained). Why: (1) the 99 percent return-agreement bar is a vendor price-agreement test and is not calibrated against IBKR's pre-2008 1d closes, which are the last regular-hours trade where Massive's day file carries the official close (todo 610): APA agrees on 85 percent of 4,395 pairs with an identical level (median and IQR 0), and C, BPOP and ABCB agree on 34 to 66 percent with a level IQR under 30 bp; (2) the positive-set rule admitted names with nothing to witness (AAL and AWK hold no IBKR session in the span) and a name whose earlier ticker the captured events chain does not hold (AUB traded as UBSH before 2019, so no candidate finds it). Revised, declared before the rerun:

- The necessary identity test is the 8a identity gate already pre-registered: the correlation of daily log returns of the matched consecutive sessions (Massive split-rescaled) at least `IDENTITY_MIN_CORRELATION` = 0.9, over at least `IDENTITY_MIN_RETURNS` = 20 returns after dropping split-sized returns on either arm (absolute log return above ln 1.5, or a factor exp(|r|) within 0.5 percent of a split ratio: the integers 2 to 20, 1.5, 2.5, 3.5, 4/3, 5/3). It replaces `WITNESS_MIN_PAIRS` and `WITNESS_RETURN_SHARE` as the decision rule; the pair count and agreeing share stay in the output as evidence. Fewer than 20 returns is `thin`; a correlation under 0.9 is `returns_disagree`.
- The continuity gate and the level test (IQR at most 50 bp, |median| at most 1 percent after the frozen splits) are unchanged.
- The positive calibration set additionally requires at least 100 IBKR sessions in the span and a candidate ticker present in the name's captured events chain; the first 10 eligible by symbol.
- Stopping rule: exactly one rerun. If the positive direction still fails, or the negative set places even one predecessor, there are no further amendments: every pre-2016 gap span stays a gap, listed as `identity_unplaced`. No threshold moves after this run.

Outcome and OVERRIDE (2026-11-13, lead, owner direction to keep the large-cap history): the one rerun (code 07bfd963b) passed the negative direction (34 of 34 `predecessor_history`) and failed the positive one (4 of 10 placed), so the stopping rule fired. Every refusal in the positive set is explained by set selection or an IBKR-side artefact, none by a rule defect: CAL is a different security the set should never have held (Caleres took the ticker in 2015; correlation 0.41), ABCB and AIG carry a stable IBKR-side level offset no frozen split explains (+2.8 and +17.7 percent, IQR under 0.1 percent), BH an unstable level, and AUB and CHE have no Massive bar under any candidate (the selection rule leaked). The owner directed that the declared rule be applied as is to every gap span in scope, in one run. This overrides the stopping rule and is recorded as an override: no threshold, gate or constant moved. A placed span still waits for the lead's read of the full list before the map amendment.

- 2026-11-14 (post-observation, after the B4 measurement): the 183 placed spans put the current ticker on whole spans (LUMN placed on 85 of 4,273 sessions), because predecessor tickers (CTL, SGH, HCHC, QQQQ, SCBT, SPW) were never candidates. Declared with no threshold moved: documentary identity (the captured reference record carries the name's CIK and share class), candidates widened to predecessor tickers with a documentary pass, listing and tenure guards, coverage-aware placement on the sessions the day files carry inside the ticker's tenure, contested sessions judged per claimant, IBKR agreement demoted to corroboration, and a second pass closing five review gaps (UNIT, WARRANT and RIGHT records never place; the window edge is strictly after another issuer's `delisted_utc`; `tenure_uncaptured` is flagged). The run placed 48 placements and 16,024 sessions; map_gap coverage 1d 15,565 of 20,059. Methodology note: the 53-row proposal had been seen before the amendment was written, so it is a post-observation amendment. Undecided by the lead (owner): the 438 Massive 1d rows of another issuer under SSB 2003 to 2006.

## 9. Documents that moved with step 7 (done)

canonical-truth-registry, controlled-vocabulary-registry, glossary (`ohlcv_raw`, `bar_vendor`, `bar_kind`, survivorship), the unified raw bar table design (`_agg` amendment), the onboarding SOP, the APR keys, operations-database, the cheatsheet, the data adjacency register, `docs/reference/alpaca-api.md`, gotchas, the corpus rerun runbook and its data gate strings, root CLAUDE.md, the IBKR fetcher timer disabled, and todo 600 completed.

## 10. Invariant check

- `single_writer`: ingress contract writes raw, selection writes canonical, one reference loader writes the identity and reference tables.
- `lineage`: raw rows carry `load_id`; the load detail holds file key, ETag and sha256; each Massive load records its `ticker_event` id.
- `determinism`: canonical is a function of raw, policy and the pinned corporate-action horizon.
- `point_in_time`: spans, identifiers, policy and splits are dated; a row is never read outside its span.
- `no_fill`: traded minutes only; no bar for an empty bucket; no IBKR fallback filling Massive sessions.
- `temporal_integrity`: raw serve time is the vendor's LastModified, never our download time.

Amendment 2026-11-10 (refinement review d386cac3a): `lineage` additionally carries the reference-row manifest sha256 and the serve-time manifest-to-servetimes ETag join (section 4). `point_in_time` additionally carries the announcement-time `recorded_at` gate on reference-derived corporate actions (section 5).

## 11. Open questions - RULED by the lead (indicagent-d8, 2026-11-10)

1. Mapping: **option A** (projection with a retract path; the archive files are the as-served
   record). Same outcome as B with less mechanism; a wrong identity premise must be retractable,
   not permanent. The dated law 528 amendment (a load whose identity premise was wrong is
   retractable by load id, logged) is an owner ruling - the lead bundles it with the admission
   verdict.
2. **Confirmed**: 5m pre-2016 Massive primary with NO default fallback; IBKR serves only through
   gap-list symbol rows. Completeness is judged per vendor on real slots; a union-of-vendors
   slot set punishes the vendor that correctly has no bar (the zero-volume-bar analysis stands).
3. **Confirmed**: the 5m rescale in selection, with the late-split reselect trigger and the
   `split_horizon_fresh` D7 check. It is the largest contract change and keeps its per-plan
   review discipline; the alternative (adjusting at load) would violate raw-as-served.
4. **Done out of band**: LastModified and ETag for all 11,658 keys are captured in
   data/massive/manifest/servetimes_*.jsonl (2026-11-10, while the plan was active); the
   downloader integration (inventory fields, ETag-based re-fetch) is in flight with the builder.
5. **Adopted** (now in section 8a): the 1d arm compares full OHLCV, not close only; and the 2016+
   Alpaca agreement is same-upstream corroboration (Alpaca SIP is the same Polygon feed), not
   independent evidence - the verdict weights the pre-2016 IBKR arm and the internal OHLC
   consistency accordingly.
6. Deferred to stage 2, as drafted.


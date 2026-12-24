---
status: pending
priority: P1
filed: 2026-11-21
source: indicagent-66 gate lane, 2026-11-21 (4,615 members since 2026-09 are inactive instruments)
owner: lead
---

# The forward feed covers about a quarter of the current stage 2 members

## What

Stage 2 onboards its names as inactive instruments, and the Alpaca nightly reads only active ones. 4,615 members since 2026-09 are inactive, 4,590 of them with bars through 2026-11-12 or 13 (the Massive archive). Since the 2026-11-16 seam only 1,514 symbols have a new 1d bar (the 1,529 active names, through 2026-11-20). `is_active` is false by design for these; 80 of the 85 inactive 2026 members are live products with an open ticker span (BAR, PLTM, TSLY, NVDY, AMZY, GOOY, APLY, MSOX and others, mostly ETFs).

Measured 2026-11-21 (indicagent-1a): of the 4,615 inactive members since 2026-09-01, none has a 1d bar after 2026-11-13 and 4,590 have one on 2026-11-12 or later, so the inactive flag is what stops the forward feed. The flag is also wrong for names that trade: recent ETFs such as ETHE, AIPO and ALLW are members to 2026-10-30 and have `instruments.is_active` false, so they never enter the panel's 2025-12-23 window and are counted among the uncovered dividend names below.

Disclosure numbers for the first counted daily panel (window 2005-01-03 to 2025-12-23, snapshot hash prefix e28e6401): 5,292 member names have no dividend coverage on any session, all with `is_active` false. 5,192 have no dividend events, coverage row or gap row. The other 100 have a coverage row outside the window or fully dropped: 80 start after 2025-12-23, 17 end before 2005-01-03, 3 (NEPT, PRTK, SVA) are one event dropped by the rule (`dropped_ex_date`) so the span is exactly the gap.

## Requirement to question first (Musk step 1)

A frozen book trades and is confirmed on its own forward span, so the forward feed needs every name a book can hold, not every member. Which members can a book hold at all is set by the tier and the construction rule, not by membership. Decide that set before changing any instrument row.

## Done when

1. The set of names a book or the forward runner can read is stated (tier names ever in a book candidate universe, or the 5,192 tier securities, or a smaller closed list), with the count of those that are inactive.
2. A decision between the onboarding SOP's stage 2 exception (an active row for live tier names, through the SOP, never a hand-written `instruments` row) and a separate forward feed for them, with the nightly cost (requests and minutes) of each.
3. The nightly's raw capture covers the chosen set, and the forward runner reads it.

## Not blocking

The first counted run (data horizon 2026-11-01) and the 1d-first corpus rerun read the Massive archive and do not need the forward feed. Block this before the first book freeze, not before the pin.

## Status 2026-11-24 (todo consolidation pass)

Verified 2026-11-24: 1,529 active and 33,859 inactive; 1,514 symbols have a 1d bar after 2026-11-16; `corpus_universe` does not read `is_active` (`services/corpus_universe.py:49`), so the rerun is unaffected.

## Phase 1 measurements and decision (2026-11-28, indicagent-91 under lead 3d)

Light reads only, because the IC sweep is running: `universe_membership` at as_of 2026-10-30 (the last built month-end), the writer's closed-list query (`_PLACED_AT_L_SQL` in `services/universe_membership_writer.py`, L = 2026-11-09), `security_type`, `ticker_event` spans, Massive raw 1d on 2026-11-18, `ohlcv_request` for the Alpaca runs since 2026-11-12, and `config_state` `infra.alpaca.*`. An independent review rechecked every number against the database and the code; its corrections are applied below.

### 1. The set a book can hold

A book holds names from its panel universe (`PanelSpec.universe`). The construction rule R1 (`construction.py` over `portfolio.py:283-296`) adds no liquidity, price or tier filter. It needs a finite forecast and a positive trailing vol, and it drops whole rows below `coverage_floor`. The member mask is point in time (`membership.py:29-60`: session d reads the latest as_of before d), and the forward target is masked to members (`runner.py:273`). So for a 1d book the holdable set is the point-in-time `universe_membership`, and for a 5m book it is its `tier_5m` subset. The forward runner (`BookTracker`, `BookPositionWriter`) is not built yet and adds no filter.

Some spec options narrow the set further, and the forward feed must still cover the base membership:
- `universe_membership_core` and `_5m_core` keep names that are members in at least 90 percent of the span's month-ends.
- `universe_exclusion: seen_names` drops a pinned list.
- `members_universe: us_session_equity` needs an SCH `EQ` classification, so it excludes every stage 2 name. `daily_unseen` reads `compute_eligible_1d AND is_active` (`snapshot.py:388`).
- S1 fits on the seen mask, which holds every name from its first membership on, including names that have since left (`membership.py:90-100`).
- `member_mask` raises once a panel runs past the month covered by the last built as_of (`membership.py:45-50`). A forward book therefore needs every forward month-end built, which makes the build order below binding.

| Set (as_of 2026-10-30) | Names | Inactive | Trading on 2026-11-18 and in the closed list | Of those inactive |
|---|---|---|---|---|
| 1d members (1d book) | 6,013 | 4,513 (75 percent) | 5,996 | 4,498 |
| 5m tier (5m book) | 2,755 | 1,471 | 2,748 | 1,466 |

The membership rule needs a wider set than the holdable one. A month-end after L reads the closed list: 13,222 placed securities, all typed, 11,424 of them an eligible type (CS, ADRC, ETF). It admits a candidate only if the candidate has a canonical 1d bar on t and 60 sessions of its own bars. A candidate without forward bars can leave but never enter, so the forward membership becomes exits-only. From 2025-11 to 2026-10, 96 to 144 names entered each month (1,404 in total, 1,353 of them inactive), which is roughly the count a forward year would lose. The forward feed therefore carries:

| Capture set | Names | Inactive |
|---|---|---|
| 1d: every active name (1,529; 13 sit outside the closed list with no `security_type` row) plus the inactive eligible closed-list candidates with an open span and a bar on 2026-11-18 | 11,249 | 9,720 |
| 5m: the members at the latest month-end, every ever-tier name and every active name (a seen-mask name keeps its 5m bars, and a tier entrant has warmup history); trading on 2026-11-18, plus 15 active names that are not | 6,134 | 4,605 |

Excluded and disclosed:
- 1,306 candidates of an ineligible type that still trade. They can never be members.
- 192 eligible candidates with no bar on 2026-11-18 (190 inactive).
- After the Massive plan ends (2027-01-09), `ticker_event` spans stop updating, so an open span keeps a name that dies later in the set. Asking such a name costs one request and returns an empty answer.

### 2. Canonical after the seam, and a failure that turns silent

Since 2026-11-16, canonical 1d comes from Alpaca only under d2-v6. It holds 1,513 or 1,514 names a session from 2026-11-16 to 2026-11-27, against 12,516 on 2026-11-13. Massive raw holds 12,574, 12,540 and 12,538 names on 2026-11-16, 17 and 18, but the policy does not select it after the archive end.

Two gates keep the inactive names out of canonical. The nightly asks active names only, and `bar_derivation`'s daily stage derives canonical 1d for the backfill dimension only (`CANONICAL_1D_DIMENSION`, `services/bar_derivation.py:418`, which is `is_active = true`). So a raw bar alone never reaches `market_data_ohlcv_tradeable`.

After L, the writer checks a month-end only for some canonical 1d bar on or after t + 1 (`_LATER_BAR_SQL`). A 2026-11-30 build run today refuses loudly, because the latest canonical bar is 2026-11-27. It passes silently once the first canonical bar dated 2026-12-01 or later lands, from the next nightly and derivation. From then on, `decide()` makes every member without a bar on t a non-member: 4,498 trading members, plus the 15 that no longer trade. No membership timer exists, since builds are manual, but nothing stops a manual build.

### 3. Backfill: the gap is recoverable, and the build order sets the deadline

Alpaca SIP history reaches back to 2016: raw alpaca 1d starts on 2016-01-04, and 1,494 names hold 2024 rows. The free-plan limit applies only to the last 15 to 20 minutes, and the nightly has a history re-ask mode (`--start/--end`, `--skip-complete`). So the sessions missed since 2026-11-16 are recoverable, and capture itself is not time-critical. A 15-session 1d window is one page per name, and a 5m window of about 1,200 bars fits in one 10,000-bar page, so the catch-up costs about one night.

The order is what matters: no month-end after L may be built before the catch-up is in canonical. One point is open: no inactive name has ever been asked from Alpaca (0 rows in `ohlcv_request`), so Alpaca's answer rate on the 9,720 inactive candidates is unmeasured, and phase 2 gate G1 measures it. Massive raw for 2026-11-16 to 2026-11-18, plus the final pass of 2026-12-01 and 02, is the second-vendor witness for the catch-up sessions.

### 4. Costs

`max_requests` caps the pages of one window ask, not the run: `fetch_ohlcv` resets `requests_spent` per call (`src/providers/alpaca.py:220-223`). The binding limit is `nightly_deadline_minutes`, 60.

There have been 16 full nightlies since 2026-11-12, each asking 3,058 windows (1,529 names, 5m and 1d). Thirteen took 16.1 to 16.4 minutes, which is the 190 a minute ceiling (`infra.alpaca.rate_limit_max_requests`). Three ran slower: 17.5 minutes, 27.9 minutes (109 a minute) and 33.5 minutes (91 a minute). One more run, on 2026-11-20, hit the deadline after 45 requests. Sizing therefore uses both paces.

| Option | Asks a night | Minutes at 190 a minute / at 91 a minute | is_active |
|---|---|---|---|
| Today | 3,058 | 16 / 34 | unchanged |
| A1: stage 2 exception, active rows for the 4,513 inactive members, both timeframes | 12,084 | 64 / 133 | flips 4,513 rows |
| A2: A1 widened to every 1d capture-set name | 22,498 | 118 / 247 | flips 9,720 rows |
| B: separate forward feed, per-timeframe sets (1d 11,249, 5m 6,134) | 17,383 | 91 / 191 | unchanged |

Under A, flipping `is_active` changes what each of these readers sees:
- `services/bar_derivation.py:418` (canonical 1d universe, digest rewrite, D7 1d report) and `services/bar_reconciliation_audit.py` (the D7 universes). Under A this is the effect the flip is for; under B it is a gap to close.
- The promote script `scripts/infrastructure/universe_expansion_promote_compute_eligible.py`: a flipped name that meets the dimension's verdict criteria becomes a `compute_eligible_1d` promote candidate, which is a route into the research compute universe.
- `src/config/classification_coverage.py` and the onboarding SOP stage 8 check ("Must be 0"): stage 2 names carry no classification by design (the exception writes none, and todo 444 is closed), so both fail on thousands of names, and the onboarding path cannot supply a classification.
- `services/universe_membership_writer.py` `_INACTIVE_PLACED_SQL`: the survivor-only guard still passes on the dead names, but its premise (inactive means placed but not captured) stops holding.
- `get_active_contracts(dimension="backfill")` callers: `services/dividend_event_writer.py` (more vendor asks) and `services/provider_merger.py` (dormant streaming; its lookup grows on restart).
- `src/intelligence/research/snapshot.py:388` (`daily_unseen` reads `is_active` directly).
- Active-only audits and tools:
  - services: `split_feed_auditor.py` (daily, 07:45 UTC), `regime_coverage_auditor.py`
  - `scripts/ops/bars/`: `ops_massive_split_audit.py`, `ops_member_history_audit.py`, `ops_split_calendar_audit.py`, `ops_massive_load.py`, and `ops_member_verdicts_1d.py`, which routes a name by `is_active`
  - `scripts/infrastructure/instrument_compute_eligibility_audit.py`
  - `src/config/`: `vocabulary_drift.py`, `classification_seed.py`
  - the API `/instruments` and `/universe` routes
- Through the compute dimensions, only if an eligibility flag also flips: `services/listing_venue_writer.py:381`, `services/tag_calibrator.py:1287`, `services/bar_auditor.py:248,524`.

### Decision: B, one capture set read from the membership tables, with is_active untouched

`is_active` is an instrument lifecycle flag. Migration 337 already split scope out of it once, and making it the capture scope repeats that conflation and changes what every reader above sees. The stage 2 exception states that no name becomes a capture target by that path, and the onboarding path cannot classify a stage 2 name. A1 sizes the feed to members, so it leaves the membership exits-only and the 5m seen mask uncovered. A2 flips 9,720 rows to reach about the same set as B.

B needs one capture set, read both by the nightly that asks for bars and by the derivation that makes them canonical. It is defined from the closed-list query the writer already uses, so the corpus, the membership and the forward feed cannot diverge. It costs 91 minutes a night at the ceiling and about 191 at the slowest pace measured.

### Phase 2 build plan (for the lead's ruling)

Files:
1. `capture_universe(conn, timeframe)` beside `corpus_universe` in `services/corpus_universe.py`, built on `universe_membership_writer.candidates_at_l()` (services importing services is within the ring rule). For 1d it returns the active names plus the eligible closed-list candidates with an open `ticker_event` span. For 5m it returns the latest month-end's members, the ever-tier names and the active names.
2. `scripts/ops/bars/ops_bar_nightly.py`: the default universe per timeframe from `capture_universe`, with the loop running timeframe, then symbol. `--symbols` is unchanged.
3. `services/bar_derivation.py`: `_DISCOVER_DAILY_SYMBOLS_SQL`, the digest rewrite and D7's 1d report read `capture_universe(conn, "1d")`, replacing the backfill dimension, so the captured raw reaches canonical. `bar_reconciliation_audit.py`'s D7 universes follow.
4. An APR migration raising `infra.alpaca.nightly_deadline_minutes` to 200, sized to the slowest pace measured, through `config_history`.
5. Units: order the 06:00 audits (reconciliation, regime coverage) and the 07:45 split-feed auditor after the daily derivation, so a nightly of up to 200 minutes cannot leave them reading a half-derived day.
6. `services/universe_membership_writer.py`: after L, a month-end refuses if any capture-set name has an answered raw 1d bar on t but no canonical bar on t. This replaces the any-bar check. It is a change to the amendment-2026-11-18 build rule, so it takes a dated amendment. `repro_frozen` does not apply (`services/`, no built row changes).

Accelerate later, only if the runtime collides with the schedule: ask 1d with Alpaca's multi-symbol bars request, about 100 asks instead of 11,249. This changes the per-series ask ledger, so it is a design of its own.

Follow-on, not part of this todo: the dividend writer reads the 1d capture set (the 5,292 names with no dividend coverage).

Gates:
- G1: one bounded `--symbols` apply of 50 inactive candidates (ETF, CS and ADRC strata), stored to raw, measuring Alpaca's answer rate before the full set runs.
- G2: the catch-up as a history re-ask from 2026-11-16, compared with Massive raw for 2026-11-16 to 2026-11-18 as the second witness.
- G3: `ops_selection_gate.py --compare` and the derivation's D7 report after the catch-up.
- G4: the 2026-11-30 membership build only after G2, G3 and guard 6 have landed.

Worktree and holds:
- Work in a detached worktree off `origin/main`.
- `ops_bar_nightly.py` runs from `indicagent-alpaca-nightly.timer`, which is disabled while it is held for the IC sweep, so code can land under the hold.
- `bar_derivation.py` runs from the daily derivation timer. Edit it only while no derivation run is live or resumable, and confirm the IC sweep's fingerprinted modules do not import it before landing.
- G1 and the catch-up need the hold lifted, or a manual run the lead clears outside the IC sweep's heavy window.
- Guard 6 waits until no membership build is running or resumable.

## Phase 2 revision (2026-11-29, after lead 3d's rulings)

### The guard landed first

done: 53a96ec36: the membership writer guard (outside the rebuild closure, `rebuild_code_key` stays 487f4ab434df; dated amendment 2026-11-29 in the preregistration). It refuses a month after L unless every eligible candidate with a live span has a canonical bar, or no raw bar plus a complete ask of the policy vendor or its day file, or an open 1d hold. Measured 2026-11-10 to 11-27 it refuses for 9,910 candidates; CTVA and SCCO are held and logged.

### The capture set includes the non-trading candidates

The guard asks for an answer for every eligible candidate with a live span, and that includes the 192 candidates with no bar on 2026-11-18. The 1d capture set is therefore the 11,424 eligible candidates plus the 15 active names outside that set, 11,439 in all. It no longer depends on "traded on 2026-11-18". After the Massive plan ends (2027-01-09) a name that has died keeps an open span, and Alpaca answers it `no_data`, which counts as its answer.

### Batching (Musk step 1 on the cost)

`ops_bar_nightly` asks one symbol per request. The Alpaca leaf sends `symbols=<one name>` (`src/providers/alpaca.py:227`), although `/v2/stocks/bars` accepts a list and keys its answer by symbol; the leaf already parses that keyed form (`_flatten_bars`, measured live 2026-10-26).

Measured on the nightly of 2026-11-28 (run e3bc57a8):
- 1d: 4.0 bars an ask.
- 5m: 330 bars an ask on average, 732 at most.
- Every ask fits in one page, and the vendor answers in 23 to 33 ms.

So the run is bound by the 190 a minute pace, not by vendor latency.

Batched at the vendor's 10,000-bar page (the page limit counts bars across all symbols in the request):

| Set | Per-symbol asks | Batched requests |
|---|---|---|
| Today, 1,529 names | 3,058 | about 55 (1d 1, 5m about 51) |
| B, 1d 11,439 and 5m 6,134 | 17,395 | about 220 to 240 (1d about 5 to 12, 5m about 203 plus page tails) |

That is about 1.3 minutes at 190 a minute and about 2.6 at 91, against 91 to 191 per-symbol. Batching removes the deadline change (old item 4) and the audit reordering (old item 5). The derivation's 05:20Z start already follows a nightly of a few minutes.

Vendor facts still to measure (G0), because the 10,000-bar page and the symbol-sorted order come from the vendor documentation and are not yet measured here:
- the largest symbol list one request takes;
- that the page limit counts bars across symbols;
- that a page boundary can split one symbol's bars.

### What batching changes

1. **Ledger.** `ohlcv_request` and `ohlcv_ask_current` record one row per (symbol, timeframe) ask, with `UNIQUE (ask_id, page_index)`. A batched ask answers many symbols in each page. The guard and the nightly's resume rule both read per-symbol answered evidence, including a name the batch answered with no bars. The ledger must therefore keep one row per symbol per ask, built when the batch ask ends: n_bars per symbol, complete and partial status per symbol, and a no_data row for each symbol that came back with no bars. The page index moves to a batch page record. This needs a migration and a redefined `ohlcv_ask_current`. It is the main cost, and it is the part to design first.
2. **Leaf protocol.** `HistoryRequest` takes a single symbol. Add a batched request to the `HistoryProvider` protocol, where a vendor without batching falls back to per-symbol asks. Vendor knowledge stays in the leaf.
3. **Per-symbol buffering across page boundaries.** The complete-bar gate and the load take a symbol's bars when the ask ends, or once the vendor's sorted order has passed the symbol.
4. **Blast radius.** One failed page fails a batch of N names. The rerun is the same command with `--skip-complete` (per symbol, from the ledger).

### Revised phase 2 plan

Every item lands only after the 1d IC measure and the re-pin batch.

| Item | What | Where it lands |
|---|---|---|
| P2-1 | `capture_universe(conn, timeframe)` in a new module `services/capture_universe.py`, not `services/corpus_universe.py`, which is inside the closure (a code change there moves the key to fa45c13e5d86). It reuses `universe_membership_writer.candidates_at_l()`. 1d: the eligible candidates with a live span, plus the active names. 5m: the latest members, the ever-tier names and the active names. Tests included. | main, from a detached worktree; built now |
| P2-2 | The batched ask: ledger migration, leaf protocol, `ops_bar_nightly.py` (per timeframe, batched). | rebased on todo 700's nightly edits once the re-pin batch lands; G0 first |
| P2-3 | `services/bar_derivation.py` daily discovery, digest rewrite and D7 read `capture_universe(conn, "1d")`, and `bar_reconciliation_audit.py` follows. | only while no derivation run is live; built on the batch's code |

Gates:
- **G0.** Two batched asks stored to raw: 1d for 1,000 names and 5m for 100. They measure the symbol cap, the page counting and the split order.
- **G1.** A 50-name stratified apply (ETF, CS, ADRC) that measures Alpaca's answer rate on inactive names.
- **G2.** The catch-up from 2026-11-16, compared with Massive raw on 11-16 to 11-18.
- **G3.** `ops_selection_gate.py --compare` plus D7.
- **G4.** The 2026-11-30 build, which the guard now enforces.

G0, G1 and G2 need the alpaca-nightly hold lifted, or a manual run that 9b clears after the IC measure.

### P2-1 status (2026-11-29)

P2-1 is built and pushed to the remote branch `wip/650-capture-universe`, not to main. Main takes it only when P2-3 wires a reader, so vulture never sees an orphan module. `services/capture_universe.py` holds one parameter-free SQL per timeframe, so the psycopg nightly and the asyncpg derivation run the same text, plus `capture_tickers`, which refuses an empty answer, a symbol with two tickers, and a ticker shared by two securities. It reuses the writer's placement query, now the public `PLACED_AT_L_SQL`, bound to L.

Live counts on 2026-11-29, read-only:

| Set | Names | Query time |
|---|---|---|
| 1d | 11,439 | 2.1 s |
| 5m | 6,146 | 0.2 s |

The key is unchanged at 487f4ab434df.

Each row is (symbol, ticker). 1,443 of the 1d names and 726 of the 5m names carry a security id that differs from the vendor ticker (`AAAP~230LKZ04` trades as `AAAP`), so P2-2 asks Alpaca by ticker and records the ask and the raw bars under the symbol, which is what the guard reads. Whether Alpaca spells every Massive ticker the same way (units, warrants, class shares such as `BRK.B`) is part of G1.

### P2-3 scope addition (lead ruling 2026-11-29, todo 686 hotspot 2)

`services/bar_derivation.py` is the second hotspot (score 400: 52 commits in 90 days, 16 worded fix, 2,173 lines). Its refactor is folded into P2-3 and lands in the same sequence, not as a separate todo. Split `_run_symbol` (246 lines) into read, classify and write, with the write contract as a pure function, and share the skeleton of `_execute_daily` (128) and `_execute_grid` (109). Done when no function in the file runs past 100 lines and D7's 1d report and `ops_selection_gate.py --compare` give the same result before and after on the same inputs. Prediction, checked at the monthly retro on 2026-12-27: the file's fix-worded commits fall.

## G0 plan 2026-12-02 (indicagent-68, lead e2)

The G0 measurement of the batched ask is designed in `docs/plans/2026-12-02-alpaca-batched-ask-g0-measurement.md` (design only, no request sent): six questions, a read-only probe script, stop rules, a file-only footprint, and the settings it derives. P2-1 stays on `origin/wip/650-capture-universe` (rebased, suite green) and lands in one push with its P2-2 consumer, never alone (vulture, lead ruling). The owner rules once on the Alpaca requests before the probe runs.

## Massive nightly and the 5m tier (2026-12-03, indicagent-68, lead e2 ruling)

`ops_massive_load.run()` now refuses a 5m `--apply` without a `--symbols-file` of `tier_5m` names (commit "ops_massive_load: --symbols-file restricts the load"), because the loader maps every instrument with a Massive span, which since the stage 2 dead-name spans is every instrument. `ops_massive_nightly` calls `run()` with its own Namespace and passes no file, so its 5m step now exits 2 loudly. It has no installed unit. Whoever installs it, or any forward Massive 5m feed, gives it the tier file (the capture set of this todo's decision B), never a bare 5m apply.

Status 2026-12-06: phase 1 decided (8b4afe0e8, option B, one capture set: 1d 11,439, 5m 6,146); writer guard landed (53a96ec36); P2-1 on `wip/650-capture-universe`; P2-2 gate G0 waits on the owner (action sheet section 11). Closed 2026-12-23: G0 and the probe are dropped with the Alpaca feed.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

P2 (re-ranked 2026-12-05: a freeze is future state; the catch-up keeps month-end membership builds current). Phase 1 decided (8b4afe0e8): option B, one capture set (1d 11,439, 5m 6,146); writer guard landed (53a96ec36). Open: P2-1 built on `wip/650-capture-universe`; P2-2 opens with gate G0 (batched-ask probe, owner ruling, action sheet section 11); P2-2 and P2-3 land after the scope-all hold releases. The membership build refuses until the catch-up lands. Closed 2026-12-23: G0 and the probe are dropped with the Alpaca feed.

## Merged from todo 762 (2026-12-23): Rescale Alpaca 5m bars by route-naming split rows

single-name reselect CLI (761); SITM: verify canonical 5m continuous after policy change, then close exception by ledger line; 1h/15m rederive

- [ ] (761) Build first: one CLI to reselect a single name after an operator split row (`--reselect-name SYMBOL --timeframes ...` on `write_and_reselect`), exit on `ops_selection_gate --compare --symbols`, refused while a corpus run or `ic_measure` is live; test, independent review; name it in the todo 649 runbook route.

Full text: `git show 204020db2:.planning/todos/pending/762-alpaca-5m-route-rescale-for-route-naming-split-rows.md`.

## Merged from todo 785 (2026-12-23): Inactive tier names have no 1d bars after 2026-11-13

catch-up covers inactive names; rebuild or confirm 1d-reading features

Full text: `git show 204020db2:.planning/todos/pending/785-november-1d-hole-for-inactive-tier-names.md`.

Full text: `git show 204020db2:.planning/todos/pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md`.

## Status 2026-12-24: Massive feed part A landed

Part A is on main (d69449faf, 6ea39b9c3); plan `docs/plans/2026-12-23-massive-forward-feed-plan.md`, which lists parts B
and C and the conditions before the nightly unit is installed. No canonical write yet. Next: B only on a dry run showing
zero change before 11-16; C after the 442 read.

## 2026-12-24: identity flags to rule before part C (SYY first)

`ops_massive_identity_check` on the 20261224 reference capture flags 65 of 13,222 open spans (58 on the 12-19 capture).
A flagged name is left out of every later load until it is cleared and reloaded by month.

SYY (active) is the same security; clear it. Evidence from captured files, no database write:

- Sysco 8-K filed 2026-12-16 (accession 0001104659-26-137621): holding company reorganization, each Sysco Corporation
  share converted into one share of Sysco Holdings Corporation, successor issuer under Rule 12g-3(a), same NYSE symbol,
  new CUSIP.
- The 20261224 capture shows the new CIK (0002134688), composite FIGI and share class FIGI, the same list date and
  weighted share count, and a ticker_change event for SYY dated 2026-12-17. Every earlier capture shows the old ids.
- No split in the splits capture, and the daily closes run continuously across 12-16 to 12-23.

SYY has Massive 1d raw for 11-19 to 12-22 (23 rows) and none for 12-23, which the new flag excluded. Its identity map
span is pinned to the old share class FIGI, so clearing it needs the allow list the feed plan asks for (or a new span),
then a December reload.

Flagged names that already have 1d raw rows from 11-19 (loaded under the 12-19 flags; post-seam, not selected, kept):
SYY, BEPpA, BEP~1533232, DIVZ~1VJK4JJ9, EPpC, IDVZ, SDAWW, SEPQ, TACK. Only SYY is active.

All 65: ADACW AFJKR AIMDW ALPXW ASPCR BENFW BEPpA BEP~1533232 BIP BRLSW BTBDW CAPNR CCGWW CDTTW DDC~1808110 DFSCW
DIVZ~1VJK4JJ9 DNMXW EPpC FBYDW FIGXW FTRA.WS FVNNU FWACW GNS GTERW IDVZ INR IRHOR ITP~00JN2XF7 IVDAW LEGO.WS LKSPR
MKDWW NEXRW NG~00D25424 NVGS OPTT OXBRW PACHW PBT PCGpA PCGpB PCGpC PCGpD PCGpE PCGpG PCGpH PCGpI PCGpX QLEP.WS QUMSR
RDACR SCPQW SDAWW SEPQ SYY TACK TLSIW TOPP~1P7MQM00 TOVX TVIVW WFRD WQEY WTGUR

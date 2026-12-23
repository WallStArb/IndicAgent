# Todo Priorities

**Scope:** `pending/` only: small, single-session todos. Phases (ROADMAP.md) are a separate track; phase-scoped or hard-gated work lives in `deferred/` with a status line. This file is the single source for todo prioritization; ranking is the owner's judgment, not automated. A "Gate:" line rots: re-check a deferred gate against live state before citing it.

**Tiers:** P0 = fix soon, real gap or bug. P1 = high value, quick, unblocked. P2 = real value, not urgent. P3 = hygiene, docs, process. Principles and the Musk step order: `CLAUDE.md`; phase status, runs and the path: `.planning/STATE.md`; history lives in git and each todo's closure note. Process rules: `docs/research/roadmap-and-priorities-decisions-archive.md`.

Every idea family for testing, with status and looks: [hypothesis queue](../../docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md).

## Critical path

Ranked 2026-12-21 by what each step unblocks and what it costs. Heavy means it holds the heavy slot; one heavy job at a time. Effort figures marked "est" come from the todo or runbook, not a fresh measurement. Live state: `.planning/STATE.md`.

| Rank | Todo | Impact (counted test it unblocks) | Effort |
|---|---|---|---|
| 1 | [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | The first book candidate, the combined-feature ridge book. The key-move batch is on main and migration 690 applied; the E17 battery is running at `cd838941f` (ledger 2026-12-22a; 10 of 12 cells held at 19:20Z 2026-12-23). Then book smoke, Part C rerun at that head (ledger 2026-12-21b), bind commit, registration entry, migration 692, the owner's lift of the hold, the one book run and one `select_books` read | E17 ends about 08:00 to 11:00Z 12-24 (est), Part C about 35 h (est), both heavy. Launch checks by hand are listed in the todo |
| 2 | [801](pending/801-auction-to-auction-hold-register-and-run.md) | Auction hold. Step 1 full scan finished 2026-12-22: the stored open is not the auction print (pooled p90 open gap 18.26 bp). The owner parked the 33-session restatement; the hold waits for todo 457 | Nothing scheduled. Apply migration 693 before any scan with `--jobs` above 1 |
| 3 | [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md) | Part C passed for the pre-batch StepM hash only (ledger 2026-12-17c declared, 2026-12-21a the result); the rerun at `cd838941f` (ledger 2026-12-21b) is owed before the 442 book run. Parts A and B remain a draft | Part C rerun about 35 h, heavy (part of rank 1) |
| 5 | [770](pending/770-intraday-pin-gate-5m-slot-coverage-and-data-holes.md) | Intraday pin gate: migration 678 (applied 2026-12-23, ledger 2026-12-23a), Class A fill (1,184 names), 32-name 5m load, slot_coverage refresh | Apply and loads hours (est); slot_coverage about 87 min serial (est); heavy for the fill and refresh |

Parked until after the counted read (`claimable: false`; each touches battery-closure code, a shared write or a timer unit): 601, 733, 789, 780 (the migration 676 apply), 747 (S0 wiring) and the branch deletions. Each keeps its row below.

## P0: Gates the data gate or the next counted test

| Todo | Why now |
|---|---|
| [584](pending/584-corpus-rerun-fix-manifest.md) | Intraday rerun manifest (lead ruling 2026-11-29: stays P0). The 1d half is done. Launch after the 770 pin gate passes. |
| [588](pending/588-184-admission-holes-from-wave-review.md) | Gates the first counted test with an input member. Parts A, B landed. Next: part C dry S0 build after the intraday run. |
| [830](pending/830-tape-outputs-integrity-pass-before-the-archive-plan-ends.md) | New 2026-12-23. Deadline 2027-01-09: hash, day coverage and re-pull of the tape outputs, after the running pull ends. |
| [840](pending/840-quote-window-files-before-the-massive-plan-ends.md) | New 2026-12-23. Deadline 2027-01-09: raw quote window files for pre-2026 sessions; downloads wait for the trades pull. |
| [839](pending/839-sharpe-ignores-hold-overlap-and-power-bar-is-not-the-selection-bar.md) | New 2026-12-23. Stored Sharpe ignores the five-session overlap (years to confirm up to about 5 times too short); power gate below the selection bar. Plan no test date from the Sharpe. Code after the 442 read. |

## P1: On the path to the next counted test

Ordered by the path in `.planning/STATE.md`; none lands in an armed chain.

**The counted 1d answer (order: diagnostic, new battery, re-record record and measure, `select_books` read by hand)**

| Todo | Why now |
|---|---|
| [698](pending/698-guarded-stepm-battery-launch.md) | The 0.05 battery passed (ledger 2026-12-15c) and the one counted 1d read ran on it (ledger 2026-12-16a, 1,896 looks, 62 selected). What remains of the todo is its close-out. |
| [670](pending/670-synthetic-stepm-check-with-sweep-scale-null-cells.md) | Kept open (lead ruling). The 2026-12-15b diagnostic is separate; left here: ledger settings line, one run at the recorded universe, disclosure line. |
| [746](pending/746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md) | Determinism proof is vacuous. Rule from `logs/lead/746-ruling-draft.md` (the `ic_sweep_recheck --replay-head` tooling it carried is on main; branch archived 2026-12-16); Arm 1 retargets to the records of run `9e302e3b` (recorded 2026-12-16). |

**After the counted 1d read: the intraday run**

| Todo | Why now |
|---|---|
| [770](pending/770-intraday-pin-gate-5m-slot-coverage-and-data-holes.md) | Intraday data fixes: November 5m fill, thin-trading rule, 32-name 5m load (owner approved, queued behind 442 and Part C). Migration 678 applied (3,141 rows, ledger 2026-12-23a); owed: slot_coverage refresh and flip count after E17. Holds the intraday checklist. |
| [748](pending/748-15m-and-5m-book-certificates.md) | Owner decision. 15m and 5m book certificates (prereg draft `docs/plans/2026-12-06-multiclock-book-certificates-prereg-draft.md`); certify after slot K, before an intraday book is specified. |

**Then the ridge book, the disclosure and the runner**

| Todo | Why now |
|---|---|
| [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | Combined-feature ridge book. Key-move batch on main, migration 690 applied, E17 battery running at `cd838941f`; E17 comes before the Part C rerun, then bind, registration entry and the run. Manual launch checks in the todo. |
| [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md) | Part C passed for the pre-batch hash only; the rerun at `cd838941f` (ledger 2026-12-21b) is owed before the 442 book run. Parts A and B remain a draft. |
| [571](pending/571-reset-the-concept-layer-after-the-186-26-rebuild.md) | Owner-approved. Run `feature_lifecycle` at both windows: demote `active` features, clear old evaluations, back up first. |
| [747](pending/747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md) | Parked until after the counted 1d read. Owner decision. The state axis landed (`279f30c10`); runner wiring from `wip/747-wiring-1214` after the counted read; carries the per-state IC disclosure. |
| [784](pending/784-s0-read-for-disclosure-only-conditioners.md) | New 2026-12-14, P2. 747's state axis needs an S0 read that B1g refuses today. After 747 lands. |
| [614](pending/614-refactor-audit-2026-11-14.md) | Slot K: `measure.chunked` is outside the `ic_measure` job keys, so an edit would not move them. Hash it and guard `src` imports. |

**Nightly integrity**

| Todo | Why now |
|---|---|
| [649](pending/649-splits-after-the-massive-seam-need-a-detector.md) | Splits after the Massive seam fail the nightly. Count clean finishes from the journal; close from 2026-12-25; the reselect CLI is in 762. |
| [782](pending/782-temporary-d-suffix-sessions-missing-from-bars.md) | New 2026-12-14, P2. About 20-session 1d holes after reverse splits (ASML 2007, GPRE 2008); 781 landed; load with the intraday data fixes. |
| [783](pending/783-kdp-special-dividend-degenerates-the-regime-kernel.md) | New 2026-12-14, P2. A large special dividend leaves KDP's trend regime degenerate; the 754 auditor stays red on it. After the scope-all pin. |
| [785](pending/785-november-1d-hole-for-inactive-tier-names.md) | New 2026-12-14, P2. About 1,467 inactive tier names have no 1d after 2026-11-13; after oos_start. After stage_1d. |
| [836](pending/836-dated-massive-pulls-before-the-plan-ends.md) | New 2026-12-23. Deadline 2027-01-09: weekly day and minute aggregate pulls and a second REST reference capture on 2027-01-06. |

## P2: Real value, not urgent

**Time to a counted answer**

| Todo | Why now |
|---|---|
| [745](pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md) | Owner 2026-12-23: build the sealed forward test now, apart from the capital phase; freeze record and input capture first, runner ready by the first selection. Plans 188-01 to 07 landed 2026-12-23; nothing from 188 lands or applies before the 442 read. |
| [457](pending/457-family1-slot-subsets-through-the-runner.md) | Built on `wip/457-824-rebased-1223`; lands 457, 824, 820 in one push after the 442 read, before the intraday measure. Needs re-review; the owner rules the pass rule first. |
| [832](pending/832-holding-period-and-entry-exit-timing-study-register-and-run.md) | New 2026-12-23. Holding period and entry and exit timing, a counted study; parked until the hold lifts and the 442 read is done. |
| [824](pending/824-short-interest-source-order-by-ticker.md) | New 2026-12-22, P3. Built 2026-12-23 on `wip/824-short-interest-order`; lands with 457 after the 442 read (moves the Part C pin). Todo 736 item (b): order the short interest source read by ticker as well, so two tickers on one symbol cannot tie; a one-line query change with a fixture test, landed only after the closure measure shows no live fingerprinted run imports the module. |
| [823](pending/823-rename-vintage-to-search-span.md) | New 2026-12-22, P3, parked until after the 442 counted read (not claimable). Rename the glossary term and spec literal `vintage` / `vintage_1` to `search_span` (owner: context-free); moves recorded spec hashes unless aliased, so it needs the determinism proof, a ledger entry and a stored-row plan; lists other vague names in the closure. |
| [820](pending/820-narrow-the-persistent-stepm-closure-to-named-functions.md) | Built on `wip/820-narrow-stepm` (2fabbce2f), not landed, under review. Needs a re-attestation and a ledger entry; lands with 457 and 824 after the 442 read. |
| [800](pending/800-idea-lane-prereg-drafts-register-and-run.md) | Parked until the heavy slot frees (not claimable). Four idea-lane preregistration drafts (earnings premium 2 series, rolling beta x regime 8, H-B low risk 6, discreteness parked 1) wait on their blockers. |
| [801](pending/801-auction-to-auction-hold-register-and-run.md) | Step 1 full scan (33 sessions) finished 2026-12-22: the stored 15m open is not the auction print. The 33-session restatement is parked; the hold is built after todo 457 (not claimable). |
| [802](pending/802-ctf-family-register-and-run.md) | Parked (not claimable). Cross-timeframe family preregistration draft (ctf_momentum and ctf_vwap_align, 1d full membership, 2 series). The key-move batch and both columns' memory declarations are on main; waits for todo 457 to land and a free heavy slot. |
| [766](pending/766-leveraged-etf-pairs-membership-gap-and-leverage-tag.md) | Not claimable, P3. Part 1 diagnosis done (vendor key changes, a month hole and a scale break at each join). Part 2 is a leveraged and inverse tag migration, drafted and unapplied; it waits for a migration slot and an independent review. Idea: `docs/ideas/leveraged-etf-pair-decay.md`. |
| [808](pending/808-universe-classification-coverage.md) | Parked (not claimable until the lead rules). Universe classification coverage: 1,509 of 12,857 universe symbols classified (24.9 percent of members, 78.6 percent of dollar volume at 2026-10-30). |
| [809](pending/809-us-session-equity-reads-current-classification-only.md) | Key-move batch landed: the panel manifest and run records state the survivor basis of both members rules. Left: the registry and preregistration wording, and a point-in-time rule, which waits for 808 coverage (parked). |
| [810](pending/810-entity-table-issuer-by-cik-listing-by-figi.md) | Entity table: issuer by CIK linked to listings by composite FIGI. Design done in the data dictionary plan (current-issuer CIK in `reference_raw` for 94.1 percent of names, not point in time); build parked until a preregistration names a filing field and a dated CIK source is ruled in. |
| [813](pending/813-record-every-apr-value-a-counted-run-reads.md) | Mostly landed in the key-move batch (dead keys and functions deleted, settings recorded, keys classified). Left: apply migration 691 after the 442 read and every replay at a pre-batch head. |
| [815](pending/815-bar-kind-explicit-precedence-field.md) | Parked (not claimable; after the 442 counted read). bar_kind: an explicit precedence field instead of `sort_order`; `selection.py` is in the persistent closure. |
| [816](pending/816-integration-baseline-full-refresh-cutoff-replay-list-and-regeneration-proof.md) | Parked (not claimable). The integration baseline lags live by 100+ migrations; regenerating fixtures fails the replay at 568 and the replay list is governed by more than the cutoff. Full refresh with a regeneration proof. |
| [817](pending/817-edgar-filing-header-pull-for-dated-cik-history.md) | Parked (not claimable). EDGAR filing header pull for a dated CIK history; needed when todo 810's trigger fires; first question is whether todo 735's closed record is recoverable (it is, in git). |
| [818](pending/818-apr-guard-hardening.md) | Mostly landed in the key-move batch (live audit at run start, label and value checks); dividend keys guarded (690 applied). Left: apply migration 692 (before the 442 book run, audit right after) and the legacy current-value rows. |
| [805](pending/805-planning-milestones-deletion-needs-another-summary-source.md) | Parked (not claimable). `.planning/milestones` (2.4 MB) is unread by code but the allow-list expiry test reads it as plan-SUMMARY proof; give the test another source, then stub and delete the milestones. |
| [804](pending/804-intraday-freshness-gate-latest-5m-session-is-the-expected-nyse-session.md) | Parked until the quiet window (not claimable; a `run_all` or precheck gate). A missed nightly 5m session passes every gate today; add one measured check that the latest 5m session is the latest NYSE session expected by now. |
| [803](pending/803-grid-marker-precondition-reads-state-md-string.md) | Parked until the quiet window (not claimable; `services/rebuild_preconditions.py` is imported by `corpus_rerun`). The intraday rebuild precondition reads the literal `Derived grid COMPLETE` from STATE.md, which a rewrite dropped; replace it with a measured check on the derived 15m and 1h rows. |
| [796](pending/796-power-study-memory-guard-counts-shared-mask-pages-per-worker.md) | Parked until the 442 chain and Part C finish (not claimable). Step 5 refused 4 workers at 43 GiB; private bytes per worker cycled 3.6 to 9.9 GB in the 3-worker run, so the guard looks about right. Re-measure over a full run before touching it; the floor stays. |
| [795](pending/795-power-study-per-replicate-progress-line.md) | Parked until the 442 chain and Part C finish (not claimable). The power study printed no replicate progress for 31 min of compute; one counts-only progress line per replicate gives the next run a measurable pace. |
| [829](pending/829-power-study-bit-identical-speedups.md) | Parked until the counted reads and the closure freeze finish (not claimable). Mask and calibration once per study, cancel running replicates once decided, then the profile-first list; proof is a float.hex replay; lands in a key-move batch. |
| [799](pending/799-book-launch-check-compares-the-power-records-bar-inputs.md) | Parked until the closure freeze lifts (not claimable). `book_launch_check` compares only the share and the planted IC, not `budget_m`, `screen_alpha` or `power_code_key`; a changed bar passes silently. A tightening ledger-amendment candidate. |
| [797](pending/797-economic-series-e17-battery-cell.md) | Parked until the 184 batch lands (not claimable). An economic member is refused outside synthetic mode until a battery cell covers it; a centred economic member has a degenerate rank, so the cell needs a loading or interaction signal first. |
| [792](pending/792-selection-time-record-for-canonical-bars.md) | Parked until the raw-kind stack has landed (not claimable). No record dates a canonical selection, so a split recorded after the last selection is undetectable; SITM 5m stayed 3x-stepped for eight days. |
| [793](pending/793-rename-month-tracing-from-predecessor-tickers.md) | Parked, not claimable until the counted 1d read. Rename months (WYND, DAY, XIFR) leave whole-session holes under predecessor tickers we do not hold; the 71 residual 5m names hold 0.12% of tier_5m name-years. Belongs to the 1d identity chain. |
| [794](pending/794-ask-key-carries-the-adjustment.md) | Parked, not claimable until the cutover-aware nightly ask and the 20-name fill have landed. The Alpaca resume rule cannot tell a split ask from an as-traded one; a migration adds the adjustment to the ask key and view. Stopgap refusals are in the 2026-12-17e landing. |
| [776](pending/776-pilot-only-on-a-code-key-or-factory-config-change.md) | Rank 4, P2. Cite the earlier pilot at an unchanged key; about 1 h per run. Needs a ledger line, owner veto. |
| [777](pending/777-vintage-scoped-data-gates-and-inputs.md) | Rank 5, P2. Gate only the bars the counted read sees. Needs a proof first, then a ledger entry, owner veto. |
| [787](pending/787-gate-show-added-research-lines-run.md) | New 2026-12-15, P2. The 779 gate lists added research lines and does not show they run. |

**Runner, measure and research**

| Todo | Why now |
|---|---|
| [439](pending/439-forward-span-integrity-write-once-oos-start-and-ic-purge.md) | The session-date bound landed and the re-record passed the 14d checks (2026-12-16). Left: `research/snapshot.py` accepts an end up to the instant (nothing reads past it today); after 746. |
| [730](pending/730-battery-code-key-pins-runner-overlap-sessions.md) | Land the call-site pin and runner test (`wip/730fix-1211`) in slot K with battery rebinds; carries the repeated-flag bug. |
| [583](pending/583-hmm-regime-null-on-whole-names-in-the-1d-rebuild.md) | Before any regime-segmented 1d spec: measure the K=3 refusal share over the full universe and declare regime-unknown names. |
| [751](pending/751-volatility-state-percentile-arm-against-the-hmm.md) | Return-free measurement, null arm first: volatility HMM against a causal percentile state; 747 Task 6 reads the winner. |
| [756](pending/756-s0-warmup-mask-double-counts-the-factory-skip.md) | S0 warmup mask double counts the factory skip and shortens history; fix in the key-move window after 442 plan 2. |
| [838](pending/838-timing-series-scores-a-held-session-with-no-target-as-zero.md) | New 2026-12-23, P3, parked. Held session with no target scores 0; goes with the next batch that forces a Part C rerun. |
| [736](pending/736-short-interest-pit-table.md) | Slot K: migration 660, writer `--apply`, reader, two battery re-records, ledger entry. Family 1 itself is parked (size defect, 2026-12-23). |
| [441](pending/441-price-only-daily-families-931-names-prereg.md) | Daily residual family: fresh seed-base preregistration, rerun battery on rebuilt S1, B3 power. |
| [440](pending/440-generated-family-grammar-daily-ohlcv-931-names.md) | Owner decision. Grammar spec and lazy enumerator on a `wip/` branch; lands after slot K. |
| [603](pending/603-base-feature-scouting-and-data-adjacency-register.md) | Land `wip/603-ladder-design` (steps 2 to 4) and the add-list concept-row check. |

**Data, costs and the capital phase**

| Todo | Why now |
|---|---|
| [650](pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) | Kept open (lead ruling). Next: owner ruling G0 (action sheet 11) for the Alpaca batched-ask probe. |
| [762](pending/762-alpaca-5m-route-rescale-for-route-naming-split-rows.md) | SITM split still shows in 5m, 15m, 1h: build the reselect CLI, then the 5m rescale, before the intraday pin. |
| [727](pending/727-macro-basket-reader-history-coverage-and-membership-by-date.md) | Quick close. Macro basket reader applies one as-of read to all history: refuse a second or expired tag row, with a test; next re-pin. |
| [516](pending/516-spin-off-action-type-as-a-research-layer-distribution.md) | CTVA is held. Count spin-offs among members (they read as losses), then decide the `spin_off` action type. |
| [437](pending/437-first-cut-cost-model-commission-and-spread.md) | Fee plus spread cost model, as distributions, before the first promotion decision. |
| [837](pending/837-5m-tier-floors-to-10m-and-5m-with-a-25m-book-floor.md) | New 2026-12-23, parked. Tier floors declared (ledger 2026-12-19a), not built; after the 442 read, ordered against 770 and 584. |
| [644](pending/644-closed-list-disclosure-at-book-freeze-and-confirmation.md) | Kept open (lead ruling). Needed at the first book freeze: closed-list member counts and newcomer disclosure. |
| [536](pending/536-forward-span-read-guard-for-ad-hoc-queries.md) | Owner installs the forward-span guard hook (action sheet 10) before the first forward-span read. |
| [825](pending/825-book-card-hand-off-fields.md) | New 2026-12-23. Design only: what a frozen book carries into portfolio and execution (entry timing, cost, capacity, risk limits, evidence, refit history); settle before the first freeze. |
| [835](pending/835-database-setup-script-is-broken-and-unsafe-to-repair-in-place.md) | New 2026-12-23, P3. The setup script exits 1; a bare path fix would replay every migration on the live database. Delete or rewrite. |
| [831](pending/831-land-and-load-the-1m-bar-cache.md) | Loader and migration 694 on main, not applied or run: apply and load 233 names in a quiet window; lead ruling owed on HON (todo 516). |
| [833](pending/833-approved-security-hardening-steps.md) | New 2026-12-23. Owner-approved; first window between E17 and Part C, the rest after the 442 read. Details in the lead's local runbook. |
| [834](pending/834-platform-component-designs-docs-only.md) | New 2026-12-23. Documents only: the component designs after the book card and cost model. |
| [826](pending/826-platform-prior-ideas-into-one-design-input.md) | Widened 2026-12-23 (owner): consolidate architecture, idea and research docs into one source of truth, then delete or stub what is replaced; plan first, review per area; docs only, with 825. |
| [827](pending/827-project-housekeeping.md) | New 2026-12-23 (owner). Housekeeping: worktrees, branches, logs, memory, dead code (closures wait for the runs); no data deletion. |

## P3: Hygiene, docs, process

**Quick close** (small; do not expand the scope)

| Todo | Why now |
|---|---|
| [789](pending/789-commodity-ts-proxy-threshold-missing-live-hardcoded-fallback.md) | Parked until after the counted 1d read. Not claimable, low. `alpha.commodity_regime.ts_proxy_threshold` is seeded but missing live; `commodity_momentum_ts.py:115` falls back to a hardcoded 0.25 (APR violation). |
| [713](pending/713-held-window-steps-judge-the-hold-not-freshness.md) | Quick close. Add the `hold_breaks` check to the `pin_checks` else branch once the live chain stops importing `corpus_rerun`. |
| [719](pending/719-ic-sweep-recorder-memory-floor.md) | Quick close. Record the measured peaks (recorder 33.4 GiB, StepM 2.0 GiB) and close. |
| [681](pending/681-per-run-memory-peak-from-the-run-cgroup-and-a-host-memory-budget.md) | Quick close. Fill the memory budget table from the textfiles, drop `MemoryMax`, close. |
| [685](pending/685-harness-signals-logger-and-the-lead-retro.md) | Quick close. Run `harness_signals.py --summary 14`, record the `1850fb596` judgment, drop the orient line. |
| [693](pending/693-service-and-feature-parity-auditors-read-deleted-surfaces.md) | Quick close. Owner sudo steps: remove the parity unit and timer, enable the service auditor. |
| [665](pending/665-ic-measure-feature-list-reads-the-dormant-featurevector-dataclass.md) | Quick close. `ic_measure` takes columns from `feature_vectors_numeric_columns()` and refuses missing ones; moves job keys, so slot K. |
| [672](pending/672-ohlcv-revision-load-fk-cascade-to-restrict.md) | Quick close. After the hold releases: `ohlcv_revision.load_id` FK to RESTRICT (NOT VALID, VALIDATE, drop cascade). |
| [487](pending/487-run-spec-synthetic-defaults-cannot-express-spec-gates.md) | Quick close. `run_spec --mode synthetic`: exit 2 naming the minimal flags; print each refusal reason on RESULT. |
| [397](pending/397-universe-dimension-views-and-instruments-boundary-test.md) | Quick close. CI boundary test on raw `FROM instruments` reads with a shrink-only allow-list; no views. |
| [331](pending/331-vocabulary-drift-auditor-windowed-query-blind-spot.md) | Quick close. One known-limitation sentence in the CVR doc: the 30-day window misses sparse codes. |
| [531](pending/531-schema-names-without-glossary-entries-rename-or-gloss.md) | Quick close. After the hold: drop `parity_certification_state` by migration; gloss four names. |

**Timers, pipeline and performance**

| Todo | Why now |
|---|---|
| [753](pending/753-grid-derivation-runs-out-of-its-six-hour-budget.md) | Land `wip/753-grid-budget` inside the hold; it does not cover the 12-08 statement timeout. |
| [754](pending/754-regime-coverage-auditor-exception-list.md) | Code landed and migration 681 applied. Left: independent review of the sweep proven-start floor, then KDP (783), SW and SSB fixes; the auditor stays red on those three. |
| [758](pending/758-intraday-target-axis-from-the-calendar-and-off-grid-refusal.md) | Rebase `wip/709-calendar-axis` and land before the intraday `--new-run`. |
| [759](pending/759-one-ic-pass-per-sweep.md) | Design note for one IC pass per sweep before the intraday `--new-run`. |
| [757](pending/757-panel-store-fixed-temp-directory-collides-between-concurrent-builds.md) | Panel store uses one fixed temp directory; `mkdtemp` plus a two-build test, rides slot K. |
| [702](pending/702-refactor-bar-reconciliation-audit-verdict-core.md) | Built, not claimable: the verdict core landed (`e1cb4c7c1`, `origin/wip/fa616a-702-audit-landing`), 1d half proven. Left: the intraday and `coverage_cache` replay (heavy slot, before the intraday pin gate, or the lead waives it); the file is 2,402 lines against the under 2,300 target. |
| [733](pending/733-ohlcv-load-lineage-file-manifest.md) | Parked until after the counted 1d read. Code and migration 652 are on main. Reader check, then `ops_load_lineage_compact.py --apply` and `--verify` in a quiet window on the lead's go, then reclaim space. |
| [694](pending/694-compute-tables-compressed-by-default.md) | Convert or record reasons for the plain ingest tables; `feature_vectors` stays uncompressed by ruling. |
| [589](pending/589-bulk-load-unit-scoped-recompress-for-renamed-units.md) | Intraday run plan checks planned units against compressed chunks before launch; build only if hit. |

**Code, docs and data residue**

| Todo | Why now |
|---|---|
| [474](pending/474-kernels-fill-neutral-values-for-undefined-instead-of-nan.md) | Remaining neutral fills (first HTF bar, `ext_ctf_*`, cold prefixes, `vol_ratio`); kernel edits for a post-rerun window. |
| [481](pending/481-rates-regime-curve-label-measures-rate-direction-not-slope.md) | Rates curve label has the slope sign inverted and `inverted_threshold` 0.33 sits outside bounds [-5, 0]; fix with the regime rebuild. |
| [601](pending/601-slop-audit-measure-then-delete.md) | Parked until after the counted 1d read. Delete `ProcessManifest` in a quiet window (batch 6 is on main; its status-note branch is archived); holds the registry and screen leftovers. |
| [656](pending/656-integration-test-harness-redesign.md) | Task 4: integration baseline is still 2026-11-05 (`_LIVE_BUILD_ONLY`). |
| [624](pending/624-reused-ticker-history-in-canonical-sn.md) | Measure the reused-ticker class read-only; pit-map span selection has no owner. |
| [512](pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md) | Move the exclusion rule to a canonical doc, repoint the CLAUDE.md link, recheck the 14 candidates, close. |
| [780](pending/780-retire-the-frozen-unread-apr-keys-and-tables.md) | Parked until after the counted 1d read. Code and migration 676 are on main (migration held until the 746 replays and the counted read; apply between heavy runs). |
| [788](pending/788-gate-cannot-cap-pytest-workers.md) | New 2026-12-15, P3. The gate runs the suite at 12 workers beside a heavy job; `PYTEST_ADDOPTS=--maxprocesses=4` caps it until fixed. |
| [568](pending/568-docs-cleanup-outdated-thresholds-gates-and-v2x-content.md) | Kept open (lead ruling). Next: owner confirms the 2026-12-05 void, then void lines for ledger sections 2, 4 and cards. |

**Not in this list:** `deferred/` (each file names its gate). `completed/` is history from before the removal rule.

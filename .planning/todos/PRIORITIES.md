# Todo Priorities

**Scope:** `pending/` only: small, single-session todos. Phases (ROADMAP.md) are a separate track; phase-scoped or hard-gated work lives in `deferred/` with a status line. This file is the single source for todo prioritization; ranking is the owner's judgment, not automated. A "Gate:" line rots: re-check a deferred gate against live state before citing it.

**Tiers:** P0 = fix soon, real gap or bug. P1 = high value, quick, unblocked. P2 = real value, not urgent. P3 = hygiene, docs, process. Principles and the Musk step order: `CLAUDE.md`; phase status, runs and the path: `.planning/STATE.md`; history lives in git and each todo's closure note. Process rules: `docs/research/roadmap-and-priorities-decisions-archive.md`.

## Critical path

The critical path, the lane order and the current run live in `.planning/STATE.md` (Queue and critical path, Handoff). Rank by the path to a counted test; the P0 and P1 tables below hold each open todo with its blocker. Landed items are not tracked here; their closure note is in the todo.

## P0: Gates the data gate or the first counted test

| Todo | Why now |
|---|---|
| [584](pending/584-corpus-rerun-fix-manifest.md) | P0 (lead ruling 2026-11-29: stays P0, re-scoped to the intraday rerun). State 2026-12-12 (ruling 2026-12-11): the counted 1d answer comes from a new scope-1d run, so this todo gates the intraday run only. The 1d half is done at the new pin: run 0380ad27 (rebuild key 24513ef6740e (full rationale: the todo's priority note). |
| [588](pending/588-184-admission-holes-from-wave-review.md) | P0, gates the first counted test with an input member. Parts A and B landed 2026-11-04. Part C (184-12 real-data dry S0 build) needs stored 1d, 1h and 5m columns, so it runs after the intraday run, not the scope-1d run. |

## P1: High value, fully unblocked or on the critical path

**Time to a counted answer (speed plan 2026-12-12, ranks 1 to 3; ranks 4 and 5 are P2; none lands in an armed chain)**

| Todo | Why now |
|---|---|
| [772](pending/772-reuse-a-valid-battery-record-and-select-directly-after-the-record.md) | Rank 1. Reuse a battery record that `select_books` accepts and select right after the record; saves 16 to 32 h on each later answer (not measured). |
| [774](pending/774-record-before-ic-measure-in-the-counted-chain.md) | Rank 2. Record before ic_measure; saves 2 to 5 h per answer. It saves only once a battery record exists. |
| [775](pending/775-features-look-count-precheck-before-measurement.md) | Rank 3. Refuse a wrong `--features` increment before measuring; saves 3.3 h per mismatch. |
| [778](pending/778-recorder-refuses-a-resume-under-a-moved-spec.md) | A resumed record under a moved spec writes undeclared looks; refuse it before any write. |

**Unblocked by the Massive loads (run now)**

| Todo | Why now |
|---|---|
| [719](pending/719-ic-sweep-recorder-memory-floor.md) | New 2026-11-30, P1 (lead e6; owner indicagent-21; not claimable). The IC sweep launcher read one memory floor for every mode: the recorder builds the IC measure's 1d panels (32.4 GiB peak) while the StepM modes need about 2 GB (full rationale: the todo's priority note). State 2026-12-11: migration 639 live; open: two peak numbers. |
| [704](pending/704-ic-measure-read-conn-idle-timeout-and-run-exit-watcher.md) | New 2026-11-29, P1 (lead ruling). Dry run A was lost after 9.5 h: `open_tf` holds `read_conn` idle through an 8.5 h panel build, past the database's 60 min `idle_session_timeout` (full rationale: the todo's priority note). State 2026-12-11: fix on main (a119344bd); open: one full run without the PGOPTIONS workaround. |
| [649](pending/649-splits-after-the-massive-seam-need-a-detector.md) | P1. SNDK 8:1 split (ex-date 2026-11-20) failed the nightly on a basis-change flag; second post-seam split in two days after VIXM. The SNDK row is applied (91c77af37) (full rationale: the todo's priority note). |

**Pre-rerun window (lands before the corpus rerun at the new pin; 571 right after it)**

| Todo | Why now |
|---|---|
| [558](pending/558-pre-rebuild-feature-pass-decisions-and-registry-cleanup.md) | Add-list landed (584-8) and rank_z retired (035c11902). After the corpus rerun: measure `ret_acf1_z` against `ret_autocorr_1` and fill `redundancy_group` (0 of 424) from measured correlations; coordinate with the 571 concept reset. |
| [466](pending/466-regime-columns-lookahead-dependents-303-304-benchmark.md) | The research read refuses non-rebuild regime columns (`feature_inputs.py:494`). Annotations of the 303/304 ledger rows and cards are done (5f1af57f6) (full rationale: the todo's priority note). |
| [461](pending/461-gap-z-read-the-next-bars-open.md) | `gap_z` lookahead fixed in code (186-12, db4ef4e80). The ledger note and the n1 combiner card caveat are done (5f1af57f6); left: re-measure `gap_z` IC on the corpus rerun's rows and confirm the drift report shows it moving. |
| [471](pending/471-ic-measure-intraday-full-universe-memory-and-time.md) | P1 (lead ruling 2026-11-29). Ruled 2026-11-24: scope-1d pin width 16 with `ic_tfs` = 1d only; no 5m or 15m until 667 (time chunks); 1h only at width 4 (full rationale: the todo's priority note). |
| [583](pending/583-hmm-regime-null-on-whole-names-in-the-1d-rebuild.md) | K=3 decided (E20, migration 566, 07d980e87); HMM NaN is judged only on written segments (661). After the rerun: measure the K=3 refusal share across the full 1d universe and declare regime-unknown names before any regime-segmented 1d spec. |
| [571](pending/571-reset-the-concept-layer-after-the-186-26-rebuild.md) | P1, owner-approved, runs after the corpus rerun reaches feature_complete. Demote the 306 `active` features to `candidate` through `ConceptRegistryService` and clear the 590 old evaluations; back up first. |

**Quick and independent**

| Todo | Why now |
|---|---|
| [439](pending/439-forward-span-integrity-write-once-oos-start-and-ic-purge.md) | Parts 1 and 3 done 2026-10-26: `oos_start` is write-once (migration 506) and the 7 forward-span looks are disclosed in the ledger. Part 2 (purge IC targets crossing it) lands with phase 186 (186-20, 186-28). |

**Research: counted tests run after the data gate (E21 adopted 2026-11-13); the order after the counted answer is `docs/plans/2026-12-05-path-to-first-frozen-book.md`, then the queue in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`**

| Todo | Why now |
|---|---|
| [442](pending/442-attempt1-single-family-and-pod-books-e17-memory-rule.md) | New status 2026-12-05 (owner decision): unpaused as the combined-feature book, the first new research design after the books from the selected cells (full rationale: the todo's priority note). |
| [747](pending/747-segment-disclosure-liquidity-size-idiosyncratic-volatility.md) | New 2026-12-05, P1, owner decision: every family and book test reports by liquidity, size and idiosyncratic-volatility segment, and the search steers toward the segments where effects are strongest (full rationale: the todo's priority note). |
| [750](pending/750-retire-the-trend-hmm-and-drop-redundant-volatility-hmm-columns.md) | New 2026-12-06, P2, not claimable. Retire the trend HMM (a volatility partition with direction names) and drop twelve of thirteen HMM columns through the lifecycle path; owner rules (action sheet 19); rides a later re-pin. |
| [751](pending/751-volatility-state-percentile-arm-against-the-hmm.md) | New 2026-12-06, P2, not claimable. Test the volatility HMM against a per-name causal percentile state on return-free criteria; 747's Task 6 reads the winner. |
| [752](pending/752-recertify-the-187-08-fitted-book-certificate.md) | New 2026-12-06, P3, not claimable. The 187-08 certificate is stale against the tree (15 fingerprint entries); recertify before any ridge or kappa book is judged. Not on the pin path. |
| [748](pending/748-15m-and-5m-book-certificates.md) | New 2026-12-05, P1, owner decision (features and families include daily and intraday bars by default): battery cells so families can run on 15m and 5m clocks, and on the daily horizon from a 5m source (full rationale: the todo's priority note). |
| [441](pending/441-price-only-daily-families-931-names-prereg.md) | Residual momentum is in the daily residual family with 423: prereg `docs/plans/2026-10-27-daily-residual-momentum-reversal-prereg.md` (draft after two Codex rounds), members, B1 universe (1,269 unseen names) and B2 battery built (ee8c264df) (full rationale: the todo's priority note). |
| [423](pending/423-phase181-short-term-reversal-prereg.md) | Residual reversal R1-R3 are members of the daily residual family (see 441); the screen's 231 names and the TSMOM sleeve are excluded by the B1 rule. Runs with 441's h = 5 spec. |
| [547](pending/547-e17-hac-lag-for-overlapping-targets.md) | E17 daily statistic landed 2026-10-30 (flat-top kernel plus influence series); daily battery down from 40+ size failures to 3 marginal ones (full rationale: the todo's priority note). |
| [586](pending/586-persistent-battery-gating-cell-failure.md) | New 2026-11-04, plan 184-05. Ten gating cells of the persistent-predictor E17 battery exceed size (long tau, 1d and 5m sources, 21 and 63 smoothing, the hourly book, rk_price_percentile 126) (full rationale: the todo's priority note). |
| [440](pending/440-generated-family-grammar-daily-ohlcv-931-names.md) | Owner decision 2026-12-05: the grammar is the generation half of the standing hypothesis-generating machine (it proposes members inside families and new families) (full rationale: the todo's priority note). |
| [603](pending/603-base-feature-scouting-and-data-adjacency-register.md) | Owner decision 2026-12-05: the scouting ladder is the other half of the hypothesis-generating machine. Steps 1 and 5 done (da2f91042, migration 584); steps 2 to 4 are built as a build-ahead lane and land in the re-pin window. |
| [669](pending/669-shared-horizon-5-1d-feature-route-in-the-runner.md) | New 2026-11-24, P1 (lead). Landed at 99a1b527c with migration 624 (persistent h5 route, plain StepM attests every 1d horizon, `select_books` refuses an unattested horizon) (full rationale: the todo's priority note). State 2026-12-11: landing verified (99a1b527c, migration 624); open: scope items 4 and 5, the battery runs. |
| [670](pending/670-synthetic-stepm-check-with-sweep-scale-null-cells.md) | New 2026-11-24, P1 (lead ruling). Built and landed (ed2b16c9b); left: the settings ledger line, the run when the recorded universe is final (about 1.6 h on 4 cores, no feature rows), the baseline guard and the disclosure line before the sweep. |
| [698](pending/698-guarded-stepm-battery-launch.md) | New 2026-11-28, P1 (lead ruling). The StepM null battery must rerun at the owner-ruled block mean 126 before any selection; this gives it the guarded launcher mode, the heavy-job entry and an APR block mean default. Item 4 is the run itself, after the IC measure. |
| [731](pending/731-stepm-battery-daily-residual-gating-cells.md) | New 2026-12-03, P1 (lead indicagent-e2 Q6 ruling): the block-126 StepM battery (698) covers the frozen daily residual family (ledger 2026-12-03h) only in `daily_gaussian` (full rationale: the todo's priority note). |
| [746](pending/746-determinism-proof-for-research-edits-after-the-frozen-verdict-void.md) | New 2026-12-05, P1 (lead ruling). The owner voided the old frozen verdicts (2026-12-05) and `logs/phase179` and `logs/phase181` are deleted, so `repro_frozen` has nothing to replay and the SOP gate is vacuous (full rationale: the todo's priority note). |
| [770](pending/770-intraday-pin-gate-5m-slot-coverage-and-data-holes.md) | New 2026-12-11, P1 (lead): the scope-all pin refused on 5m slot_coverage (4,492 of 5,192 names); tier-month fix on wip/slot-coverage-tier-scope-1211 clears few, the rest are real 5m holes (2026-11 after the archive end, missing listing_end rows). Gates every counted intraday answer (the intraday run), not the counted 1d run (scope-1d, ruling 2026-12-11).

## P2: Real value, not urgent

**Time to a counted answer (speed plan 2026-12-12, the P2 ranks)**

| Todo | Why now |
|---|---|
| [776](pending/776-pilot-only-on-a-code-key-or-factory-config-change.md) | Rank 4, P2. Cite the earlier pilot at an unchanged key; about 1 h per run. Needs a ledger line, owner veto. |
| [777](pending/777-vintage-scoped-data-gates-and-inputs.md) | Rank 5, P2. Gate only the bars the counted read sees. Needs a proof first, then a ledger entry, owner veto. |
| [773](pending/773-measured-thermal-trial-of-a-battery-co-run.md) | P2. 30 min thermal-watched co-run of the battery beside a heavy job; the slot rule is unchanged until ruled. |

**When a book is first frozen (future state: the owner opens the capital phase after edge is found, with the OMS, PMS and portfolio arm first; `docs/plans/2026-12-05-path-to-first-frozen-book.md`)**

| Todo | Why now |
|---|---|
| [734](pending/734-ic-sweep-recheck-intraday-tf.md) | New 2026-12-04, P1 (re-ranked P2 2026-12-12: it serves the intraday records only, not the counted 1d run), claimable after the B2 push (lead indicagent-e2, plan piece 2; built on wip/recheck-tf by indicagent-61). `ic_sweep_recheck.py --tf {1d,1h,15m,5m}`: the intraday sweep records are rechecked bit for bit (ledger 2026-11-27a) inside the hold, (full rationale: the todo's priority note). State 2026-12-11: tool and tests on main; open: the chain 3b call. |
| [771](pending/771-ic-sweep-recheck-features-flag-for-the-1d-increment.md) | New 2026-12-12, P2, not claimable (ledger 2026-12-12a). `ic_sweep_recheck.py --features` so the 1d increment (42 columns, 336 looks, run 1680b3ed) can be rechecked bit for bit; the old 1,624 record cannot be rechecked after `stage_1d` rewrites its rows (last PASS 2026-12-08, 648 cells). Claimable after the scope-1d 1d record completes. |
| [753](pending/753-grid-derivation-runs-out-of-its-six-hour-budget.md) | New 2026-12-07, P2, not claimable. The 15m/1h grid derivation was killed at its 6 h cap on 12-06 and 12-07 with about 267 of 5,157 symbols left (full rationale: the todo's priority note). |
| [650](pending/650-forward-feed-covers-a-quarter-of-the-stage-2-members.md) | P2 (re-ranked 2026-12-05: a freeze is future state; the catch-up keeps month-end membership builds current). Phase 1 decided (8b4afe0e8): option B, one capture set (1d 11,439, 5m 6,146) (full rationale: the todo's priority note). |
| [437](pending/437-first-cut-cost-model-commission-and-spread.md) | P2 (re-ranked 2026-12-05): promotion needs positive net expectation. It is pure code on held data: Alpaca commission is zero, so the model is the sell-side fee plus a quoted or Abdi-Ranaldo spread validated on the tape slice, as distributions. |
| [536](pending/536-forward-span-read-guard-for-ad-hoc-queries.md) | The guard is built (`tools/forward_span_guard.py`, migration 635, ledger 2026-11-29a). It closes when the owner installs the hook (owner action sheet, section 10), which must happen before the first book's forward span is read. |
| [644](pending/644-closed-list-disclosure-at-book-freeze-and-confirmation.md) | Required at the first book freeze: member counts per month-end after the stage 2 list, plus excluded newcomers once 643 lands. Put the code in the freeze record (todo 745), not in `universe_membership.py` (inside the rebuild closure) (full rationale: the todo's priority note). |


| Todo | Why now |
|---|---|
| [614](pending/614-refactor-audit-2026-11-14.md) | New 2026-11-14, P2 (lead ruling 2026-11-29; was P1). Refactor audit. Rows 9 and 11 landed (7bb84a7ba, c4504e30b; the live database stores `TimeZone=UTC`) (full rationale: the todo's priority note). |
| [733](pending/733-ohlcv-load-lineage-file-manifest.md) | New 2026-12-04, P2, claimable after the 698 battery with no tier load running (lead indicagent-e2 ruling, from the ubuntu1 lean audit): `ohlcv_load` is 22 GB, 18 GB of it TOAST, because the Massive loaders repeat every day file's (date, ETag, sha256, LastModified) in each symbol's lineage note (full rationale: the todo's priority note). |
| [736](pending/736-short-interest-pit-table.md) | New 2026-12-04, P2, held (lead indicagent-e2): the point-in-time `short_interest` table for post-sweep queue family 1, built ahead on `wip/short-interest-pit` (49147676d) and rehearsed on the real captures (2,286,916 rows, load proof passed, two Opus reviews) (full rationale: the todo's priority note). |
| [737](pending/737-massive-tapes-lossless-zstd-recompression.md) | New 2026-12-05, P3, not claimable (lead indicagent-e2 ruling, from the ubuntu1 lean audit): `data/massive/tapes` is 452 GB on a disk at 45% (full rationale: the todo's priority note). |
| [738](pending/738-index-bloat-reindex-ingest-tables.md) | New 2026-12-05, P3, not claimable (lead indicagent-e2 ruling): `ohlcv_revision` and `bar_quality_flag` carry 8.4 GB of indexes by catalog size (full rationale: the todo's priority note). |
| [739](pending/739-compress-live-head-chunks-after-loads.md) | New 2026-12-05, P3, not claimable (lead indicagent-e2 ruling): the open head chunks of `ohlcv_raw` (3) and `market_data_ohlcv` (2) hold 6.4 GB uncompressed (full rationale: the todo's priority note). |
| [741](pending/741-loader-throughput-floor-apr-keys-and-chain-exit-4.md) | New 2026-12-05, P3, not claimable (lead indicagent-e2, harness retro): the loader throughput floor is built and held on `wip/loader-throughput-floor` (4b972300d) (full rationale: the todo's priority note). |
| [742](pending/742-earnings-event-table-and-window-kernel.md) | New 2026-12-05, P3, not claimable (lead indicagent-e2): queue family 2 needs the item 2.02 parser, an `earnings_events` table and the window kernel before its spec hash exists; held 8-K text covers 2010 to 2012 and 2020 on only. Held until the key unfreeze. |
| [743](pending/743-kernel-registry-entries-families-5-and-6.md) | New 2026-12-05, P3, not claimable (lead indicagent-e2): queue families 5 and 6 need kernel registry entries (divergence, RSkew, semivariance difference) and the source tf's provenance hash before their spec hashes exist (full rationale: the todo's priority note). |
| [744](pending/744-generated-family-grammar-registration.md) | New 2026-12-05, P3, not claimable (lead indicagent-e2): queue family 7 registration inputs (grammar, in-fold selection rule, panel set, seed) fixed before any panel is read; the build is todo 440. |
| [732](pending/732-sweep-nlooks-derivation-tool-and-chain-precheck.md) | New 2026-12-04, P2, claimable after the intraday stage starts (lead indicagent-e2 ruling, harness retro 2026-12-04 shape C): `tools/sweep_nlooks.py` derives a sweep's n_looks from the registry (measurable columns x horizons x 2 (full rationale: the todo's priority note). |
| [730](pending/730-battery-code-key-pins-runner-overlap-sessions.md) | New 2026-12-03, P2 (lead indicagent-e2 ruling, from the daily residual prereg review): the battery code key does not hash `runner.py`'s `overlap_sessions = horizon - 1` call site, and no runner test pins it, so an edit there changes the daily E17 statistic with every pass still bound (full rationale: the todo's priority note). |
| [702](pending/702-refactor-bar-reconciliation-audit-verdict-core.md) | New 2026-11-29, P2, claimable (lead ruling, from the todo 686 hotspot report). The top hotspot `services/bar_reconciliation_audit.py`: 75 commits in 90 days, 28 worded fix (full rationale: the todo's priority note). |
| [703](pending/703-refactor-backfill-feature-factory-rebuild-stage.md) | New 2026-11-29, P2, claimable as a wip/703 build-ahead only (lead ruling 2026-12-01): a re-pin item, because `services/backfill_feature_factory.py` defines `rebuild_code_key` (full rationale: the todo's priority note). |
| [694](pending/694-compute-tables-compressed-by-default.md) | New 2026-11-28, P2, owner directive. Coverage check landed (1d9156fc4). `feature_vectors` (28 GB) stays uncompressed under a 1d-scope run by design (`compression_bound` spans all target tfs (full rationale: the todo's priority note). |
| [695](pending/695-ohlcv-load-file-lineage-normalized.md) | New 2026-11-28, P2 (storage audit). `ohlcv_load.detail` holds 18 GB of per-file lineage repeated on 7.8M load rows; normalize to a file table plus a link (about 19 GB back, nothing lost), after the Massive final pass. |
| [693](pending/693-service-and-feature-parity-auditors-read-deleted-surfaces.md) | New 2026-11-28, P2. Code done: `service_auditor` repaired and report only (127955ee6), `feature_parity_auditor` deleted (f66723c94). Left: the owner's sudo steps (owner action sheet, section 9: start the service auditor (full rationale: the todo's priority note). |
| [685](pending/685-harness-signals-logger-and-the-lead-retro.md) | New 2026-11-27, P2, owner ruling (harness improvement SOP is core). Logger built (`tools/harness_signals.py`, snapshot, `--note`, `--summary`) (full rationale: the todo's priority note). |
| [663](pending/663-family-10-volume-shock-kernels-spec-and-run.md) | New 2026-11-22, P2, spec, members, battery and run blocked on todo 653 (member panel source plus S1 residual e). Kernels on main; data gates 563 and 560 cleared, prereg gates 4 and 5 open (heavy slot). |
| [665](pending/665-ic-measure-feature-list-reads-the-dormant-featurevector-dataclass.md) | New 2026-11-24, P3. `ic_measure` chooses its feature columns from the dormant `FeatureVector` dataclass plus table extras; take them from `feature_vectors_numeric_columns()` and refuse a registry column the table lacks. Results unchanged. |
| [667](pending/667-ic-measure-time-chunk-mode-for-intraday-tfs.md) | New 2026-11-24, P2. `ic_measure` holds a whole tf in memory (targets of every horizon, a dense [bars, names, width] block): 15m needs width 4 or less and 5m fits at no width (full rationale: the todo's priority note). |
| [656](pending/656-integration-test-harness-redesign.md) | New 2026-11-22, P2, blocked on the residual run being counted. Integration harness redesign: a capped disposable test cluster on the production image (port 5442 (full rationale: the todo's priority note). |
| [654](pending/654-database-image-timescaledb-ha-with-pgvector-and-toolkit.md) | New 2026-11-22, P2, owner direction, blocked on a planned rebuild window. Move the database from the Alpine custom image to the pinned Debian `timescaledb-ha:pg18` (pgvector and toolkit included) with a `C.UTF-8` database, by dump and restore after an ubuntu2 rehearsal (full rationale: the todo's priority note). |
| [653](pending/653-family-9-close-member-input-spec-battery-and-run.md) | New 2026-11-22, P2, blocked on the daily residual and H-C seasonality runs being counted. The family 9 kernel is on main; the close member input (edits two runner statistic functions, so both existing battery records rebind in the same commit), the spec, the battery and the run follow. |
| [559](pending/559-cointegration-spread-family-preregistration.md) | New 2026-10-28, owner reopened the cointegration concept (ledger section 2). Pre-register a spread family tested on its trading statistic (static and Kalman hedge ratios, OU half-life), disclosing the 2026-08-07 pilot and the 471-pair screen as seen data (full rationale: the todo's priority note). |
| [548](pending/548-style-spread-regime-slot-and-time-series-construction.md) | New 2026-10-27. The owner's participation-state idea (RSP/SPY and style spreads) cannot run through the runner: S7 has no regime input slot (part A) and the runner is R1 only (part B's time-series book) (full rationale: the todo's priority note). |
| [627](pending/627-sweep-bad-bar-pairs-2007-06-13.md) | New 2026-11-17, P2. Five names show a one-day reversal pair on 2007-06-13 and 2007-06-14 (A3 sweep); a vendor day-file bad bar per name; measure the class, list the bars or a day rule. |
| [634](pending/634-book-and-power-path-bind-session-dates-for-calendar-members.md) | New 2026-11-18, P2 in effect. The book and power-calibration paths do not bind session dates for calendar members, so a book with an H-C member raises a TypeError. Loud, and no book holds one yet. |

**With phase 186 and the streaming revival**

| Todo | Why now |
|---|---|

**Research follow-ups (paused with the attempts)**

| Todo | Why now |
|---|---|
| [456](pending/456-todo445-rerun-zero-commission-and-longer-horizons.md) | Owner review of 445. Part A is moot (`name_set_5m` feeds no code and Alpaca commission is zero). Open: part B, multi-day horizons for 5m features residualized on 15m, 1h and 1d, run as an `ic_measure` question after todos 667 and 668. |
| [457](pending/457-family1-slot-subsets-through-the-runner.md) | Family 1 reopen on the stage 2 5m tier: slot-subset mask and keep gate in the runner with the E17 battery (442); rerun slots counted, outside-runner looks disclosed (full rationale: the todo's priority note). |

**Data and ingestion**

| Todo | Why now |
|---|---|
| [516](pending/516-spin-off-action-type-as-a-research-layer-distribution.md) | CTVA is held with no 1d bars or membership. Add a `spin_off` action type and a research-layer distribution event (unknown, never zero) before release (full rationale: the todo's priority note). |
| [589](pending/589-bulk-load-unit-scoped-recompress-for-renamed-units.md) | New 2026-11-04, P2, from the 584 item 4 review. A completed unit renamed after its `feature_vectors` chunk compressed (restated bar, APR change, onboarding) is refused loudly by `bulk_load` (full rationale: the todo's priority note). |
| [597](pending/597-intraday-bars-not-scrubbed-nightly.md) | New 2026-11-05, P1. The 594 rules reach 1d nightly but new 5m/15m/1h bars are scrubbed only by a manual pass, so a bad intraday print is served until someone runs it (full rationale: the todo's priority note). |
| [606](pending/606-feature-registration-wired-into-the-add-list-path.md) | New 2026-11-09, P2. Close the forgotten-concept-row class: wire feature registration into the add-list path plus a CI reconciliation (every stored column has a concept row (full rationale: the todo's priority note). |
| [568](pending/568-docs-cleanup-outdated-thresholds-gates-and-v2x-content.md) | Owner 2026-10-30. Done except the reset follow-ups: the voided-results pointer for the frozen ledger sections 2 and 4, the summary cards and the FAMILY2 files, which wait on the owner's freeze lift (full rationale: the todo's priority note). |
| [443](pending/443-postgres-exporter-chunk-scrape-cost-and-idle-in-transaction-timeout.md) | Item 1 (exporter scrape) done 2026-11-01, now about 1.6 min/day. Open: cut `idle_in_transaction_session_timeout` (still 1h at 2026-11-26; migration 315 APR-backs the write-session timeout), sequenced after the 186-26 rebuild ends and compression 1078/1076 re-enable (full rationale: the todo's priority note). |
| [520](pending/520-future-timestamp-guard-on-ingested-bars.md) | New 2026-10-09. The writer guard landed in 191-02 (`services/ohlcv_raw_writer.py`, APR `threshold.bar_integrity.future_bar_tolerance_s`, tested). Open remainder: the D7 1d condition, explicit deferral D-191-H (owner acknowledgement pending). |
| [522](pending/522-alpaca-execution-mechanics-shadow.md) | New 2026-10-09, pilot Workstream B. Paper-only order lifecycle validation (20 single-share orders, EOD flat, idempotent reconnect) plus the fixed slippage instrumentation spec (full rationale: the todo's priority note). |

**Held under the IC proposal and in-fold selection methods**

| Todo | Why now |
|---|---|
| [38](pending/038-cross-sectional-collinearity-diagnostic.md) | Held idea: a time series of feature cross-section breadth (participation ratio) as a candidate regime dimension, tested through the runner and counted (full rationale: the todo's priority note). |

**Regime and IC engine**

| Todo | Why now |
|---|---|
| [420](pending/420-market-regimes-orphan-rows-from-pre-tradeable-writer.md) | Mechanism landed (186-18, 53f9af42f). About 3.5M orphan rows remain in `market_regimes`, frozen at 2026-08-14, with no reader in the rebuild or research path (full rationale: the todo's priority note). |
| [512](pending/512-exclude-or-replace-names-whose-data-defect-is-not-worth-fixing.md) | New 2026-10-08, owner policy relayed (confirmation pending). Names whose data defect needs per-name hand work leave the compute set with a reason code and date (full rationale: the todo's priority note). |
| [672](pending/672-ohlcv-revision-load-fk-cascade-to-restrict.md) | New 2026-11-24, P3. `ohlcv_revision.load_id` still cascades on delete of a load row; switch to RESTRICT in a quiet window. Extracted from the closed todo 535. |
| [716](pending/716-place-the-thirteen-spanless-liquid-equities.md) | New 2026-11-30, P2 (lead e6; the dropped follow-up of Amendment 2026-11-21b). Thirteen liquid equities with no Massive span (ROKU, KVUE, WBD, QRVO, PSKY, MSGS, CRH, LXP, ACVA, ACA, FTAI, BZH, CCO) are never universe members: 1,213 name-months, 0.20 percent of (full rationale: the todo's priority note). |
| [725](pending/725-ic-sweep-recorder-repeated-symbols-flag-drops-names.md) | New 2026-12-01, P2, not claimable (lead indicagent-7c, from the recorder memory check prep): `--symbols` in `services/ic_sweep_recorder.py` is `nargs="+"` with no `action`, so a repeated flag keeps only the last occurrence and drops every other name silently ( (full rationale: the todo's priority note). |
| [726](pending/726-real-panel-gate-for-launcher-and-column-screen-diffs.md) | New 2026-12-02, P3, not claimable (lead indicagent-e2 ruling, from the harness retro): `tools/gate.py` runs the pilot column screen and the first `open_tf` chunk on a fixed 25-name set when a launcher, the column screen or `open_tf` changes, because dry run A (full rationale: the todo's priority note). |
| [727](pending/727-macro-basket-reader-history-coverage-and-membership-by-date.md) | New 2026-12-02, P2, not claimable (lead indicagent-e2 ruling, from the review of the 475 build): `read_macro_basket` reads membership once as of the horizon and applies it to all history, which breaks `point_in_time` if a member is ever swapped (full rationale: the todo's priority note). |
| [767](pending/767-feature-ic-by-volatility-state-disclosure.md) | New 2026-12-11, P2 (747 Task 7 draft A): per-state IC beside the pooled IC for counted attempts; blocked on a lead ruling of the ledger declaration.
| [768](pending/768-regime-state-family-one-preregistered-test.md) | New 2026-12-11, P2 (747 Task 7 draft B): the HMM volatility state tested once through S0 with its own preregistration; blocked on the preregistration.

## P3: Hygiene, docs, process, performance (opportunistic)

**Dated**

| Todo | Why now |
|---|---|
| [754](pending/754-regime-coverage-auditor-exception-list.md) | New 2026-12-07, P3, not claimable until after the scope-1d pin (no APR edit before it). The regime coverage auditor exits 1 by design while 32 new listings have all-NULL regime with no APR exception and 5 exceptions (BIL, EMLC, ETHA, IBIT, VIXY) are stale. Diagnose, register, remove. |
| [756](pending/756-s0-warmup-mask-double-counts-the-factory-skip.md) | New 2026-12-08, P2, not claimable until the 442 plan 2 landing (lead indicagent-b6, from the R19 analysis). S0 re-masks each column's declared memory from the first stored row, on top of the factory's 252-row skip: up to 252 valid rows lost per name (full rationale: the todo's priority note). |
| [757](pending/757-panel-store-fixed-temp-directory-collides-between-concurrent-builds.md) | New 2026-12-08, P3, not claimable until a landing that already reruns the battery (lead indicagent-b6, from the T9b review). `store.py` writes every panel through one fixed `panel_tmp` directory, so two builds in one output directory delete each other's temp files (full rationale: the todo's priority note). |
| [729](pending/729-integrity-monitor-latest-per-metric-index.md) | New 2026-12-03, P3, not claimable until the sweep ends (lead indicagent-e2 ruling, from the site load-speed lane): the Data page's integrity query scans all of `integrity_monitor` (about 3.9 million rows, no index serves the per-check maximum (full rationale: the todo's priority note). |
| [724](pending/724-vendor-absent-session-answered-empty-1d-record.md) | New 2026-12-01, P3, not claimable (lead indicagent-7c, from the BOW hold of migration 643): a session the vendor served nothing for, where Yahoo shows volume 0, has no answered-empty 1d record, so BOW's two held entries cannot lapse by aging (full rationale: the todo's priority note). |
| [682](pending/682-skip-the-compression-bound-replan-when-stage-units-are-pending.md) | New 2026-11-26, P3. Every stage call ends with a fixed 600 s `compression_bound` replan that compresses nothing when units are pending (pilot eca9e854: 602 s and 600 s) (full rationale: the todo's priority note). |
| [658](pending/658-mypy-baseline-typing-debt-added-by-the-ci-resync.md) | 38 mypy baseline errors (mostly `research/construction.py`). Fix with real annotations only alongside the next planned research edit; blocked while the family 10 runs and the block 2 rerun are live (battery code keys). Run `repro_frozen` after. |
| [652](pending/652-1d-first-corpus-run-stopped-at-the-pilot-feature-screen.md) | New 2026-11-22, P3. Run a4f6ad40 passed data_gate and pin_gate (23/23) and stopped at the pilot feature column screen (G1 23, G2 84, G3 221, G6 10 on 25 first-alphabetical names) (full rationale: the todo's priority note). |
| [483](pending/483-record-2026-midterm-forward-window-result.md) | Due after 2027-05-03: record the committed midterm window (S&P 500, 2026-11-03 to 2027-05-03) as one observation. The economic series end 2026-09-30 by design (todo 480, loaded by hand, timer disabled) (full rationale: the todo's priority note). |
| [487](pending/487-run-spec-synthetic-defaults-cannot-express-spec-gates.md) | `run_spec --mode synthetic` defaults (30 names, 400 sessions from 2006-07-03) cannot meet a real spec's power ratio or trading start; validate loudly, name the minimal flags, print each member's refusal reason on its RESULT line. |
| [622](pending/622-unrecorded-level-breaks-clbk-atro-and-d7-blindness.md) | New 2026-11-16, P3 (demoted 2026-11-24 under the 2026-11-20 materiality rule; was P1). CLBK 2026-07-21 (x2.2, probably a share exchange) and ATRO 2026-06-15 (x1.2, ambiguous) show level breaks with no corporate_action row (full rationale: the todo's priority note). |
| [624](pending/624-reused-ticker-history-in-canonical-sn.md) | New 2026-11-17, P3 (demoted 2026-11-24 under the 2026-11-20 materiality rule; was P1). SN canonical mixes Sanchez Energy (2016 to 2019) with SharkNinja (from 2023-07-31): a reused ticker (full rationale: the todo's priority note). |
| [601](pending/601-slop-audit-measure-then-delete.md) | New 2026-11-09, P3 (demoted 2026-11-24 under the 2026-11-20 materiality rule; was P1). Slop audit: measure which of the 311 `feature_vectors` columns have no reader, check the duplicate feature factory, delete what Massive replaces (full rationale: the todo's priority note). |

**Kernel and feature code (phase 186 follow-ups)**

| Todo | Why now |
|---|---|
| [550](pending/550-promote-research-kernel-rolling-percentile.md) | 186-27 gate met; the 0.5 warmup is now NaN. Vectorize `_price_percentile_series_full` under the parity test and delete `rk_price_percentile`. Edits the rebuild code key: lands after the corpus rerun. Re-pin batch step 3 (todo 723). |
| [475](pending/475-macro-kernels-branch-on-symbol-and-timeframe-names.md) | `kernels/macro.py` and `residual.py` still hardcode SPY/TLT and the six-symbol basket. Move membership to ITR tags read at the builder edge, bit-identical (full rationale: the todo's priority note). |
| [472](pending/472-ctf-source-builder-hard-coded-constants-not-apr.md) | Remaining non-APR numbers (the HMM part is gone): the S/R default lookback 120 and strength cap 2.0 in `vp_sr.py` (seed equal APR values; the `1e-10` guards are mathematical, exempt, and go to todo 680's `EPS` cleanup) (full rationale: the todo's priority note). |
| [680](pending/680-feature-code-audit-delete-dead-helpers-one-config-declaration-split-on-seams.md) | New 2026-11-26, P3. Read-only feature code audit: delete the test-only `_rsi` and HMM obs builders, the unreachable `vol_ratio` branch (the unstored `days_to_month_end` compute went with todo 710) (full rationale: the todo's priority note). |

**Regime and IC engine**

| Todo | Why now |
|---|---|
| [108](pending/108-hmm-multi-seed-restart-best-likelihood.md) | Walk-forward HMM fits one seed per segment. Measured 2026-12-01 (1d, 51 series): another seed beats the production seed's likelihood in 61 percent of first and 43 percent of last segments, and more than 5 percent of bars relabel in 51 and 30 percent: fixed-seed labels are seed-brittle (full rationale: the todo's priority note). |

**Process and tooling**

| Todo | Why now |
|---|---|
| [713](pending/713-held-window-steps-judge-the-hold-not-freshness.md) | New 2026-11-30, P1 (lead e6); re-ranked P3 2026-12-12. The IC measure refused once the wall clock passed a session close inside its run's held window (capture and verdict freshness), forcing a launch deadline the 25 to 30 h sweep window cannot meet (full rationale: the todo's priority note). State 2026-12-11: items 1 to 3 verified done (3f2deea55, 9599d702d); only the pin_checks follow-up remains, so it is P3. |
| [681](pending/681-per-run-memory-peak-from-the-run-cgroup-and-a-host-memory-budget.md) | New 2026-11-26, P2. Per-run memory peak from the run cgroup (`memory.peak`) to a node_exporter textfile and Grafana. Parts A (4d4dc6599), B (4410528bd, fix 03613536f) and C landed (full rationale: the todo's priority note). |
| [324](pending/324-gradient-vocabulary-naming-check-unenforced.md) | The gradient-scale vocabulary (naming-system section 7) is not enforced anywhere. Add a `gradient_scale` registry namespace and a CI check on `FeatureVector` field names and APR keys. The `has_live_source` blocker is moot. |
| [331](pending/331-vocabulary-drift-auditor-windowed-query-blind-spot.md) | P3, no merge. The vocabulary drift auditor runs by hand (last run 2026-09-10) and its 30-day window misses rare codes. Decide scheduling and all-time scope together; at minimum document the limitation in the CVR doc. |

**Registries and universe**

| Todo | Why now |
|---|---|
| [272](pending/272-instrument-tag-peer-group-coverage-auditor.md) | No audit of thin `instrument_tags` peer groups: convertible and fx_usd are N=1, fi_preferred and fx_commodity N=2. Build it with the regime rebuild, before any regime-segmented counted spec. |
| [397](pending/397-universe-dimension-views-and-instruments-boundary-test.md) | Add only the CI boundary test on raw `FROM instruments` reads, with an allow-list. Drop the dimension views: they edit `settings.py`, inside the rebuild closure, and research now reads `universe_membership`. |

**v2.x retirement**

| Todo | Why now |
|---|---|
| [509](pending/509-v2x-remainder-after-185-45-fvp-coupling-dashboard-surface-ml-chain.md) | Only the `shadow_registry` owner call is left (36 rows, no reader; drop or keep, owner-action-sheet item 8); the I7 residue was deleted 2026-12-12. |
| [637](pending/637-rerun-legacy-batteries-for-true-pass-records.md) | Rebind E17 battery records for family 1, periodicity and family 2 before their next real run (457, 460, 442). `LEGACY_WAIVERS` is empty, so `static_gate` refuses them until then. Not on the path of H-C, 9 or 10. |
| [639](pending/639-recertify-fitted-book-certificate-after-e17-memory-fix.md) | New 2026-11-18, P2, owner lead. The fitted-book certificate is void on purpose after the E17 memory fix; rerun the battery and recertify. Not blocking: no first counted family uses a fitted book. |

**Not in this list:** `deferred/` (phase-gated or recompute-batched) and `completed/`.
| [616](pending/616-ohlcv-coverage-zero-no-raw-update-temp-spill.md) | The NOT EXISTS anti-join in `_ZERO_NO_RAW_SQL` still spills: the symbol-scoped rebuild call (`ohlcv_coverage_writer.py:412`) wrote about 19 GB of temp blocks in 2 calls since today's stats reset. Rewrite the shape with a row-equal test. Ops efficiency only. |
| [531](pending/531-schema-names-without-glossary-entries-rename-or-gloss.md) | Three of nine relations are already dropped. Verify and drop `parity_certification_state` (no code reference: verified 2026-11-26, it appears only in `tests/integration/fixtures/schema_baseline_2026-11-05.sql` (full rationale: the todo's priority note). |
| [481](pending/481-rates-regime-curve-label-measures-rate-direction-not-slope.md) | The rates curve tier tracks the 10-year yield direction with the slope sign inverted; option 3, the four-quadrant label, is resolved. Builds only with a `market_regimes` rebuild and the null-arm control; no counted family reads it today. |
| [474](pending/474-kernels-fill-neutral-values-for-undefined-instead-of-nan.md) | Most fills are fixed (8df1ac702, ac32408ab). Left: the first HTF bar's zero return, `ext_ctf_*` 0.0 before the first HTF close, and the masked cold prefixes in price and volume (full rationale: the todo's priority note). |
| [504](pending/504-dividend-event-writer-source-registry-and-per-symbol-failure-policy.md) | Owner request 2026-10-07. Failure policy done (68f836774, todo 541); the dead IBKR source retired with its reconciliation (7e1fa6a76, 2026-12-05, reviewed) (full rationale: the todo's priority note). |
| [758](pending/758-intraday-target-axis-from-the-calendar-and-off-grid-refusal.md) | New 2026-12-09, P3, not claimable until the scope-1d pin (moves ic_measure job keys): the intraday target axis from the calendar (`wip/709-calendar-axis`, saves about 13 min per 5m build) with the `dropped_off_grid_bars > 0` refusal in `build_panel`. Carried from todo 723. |
| [759](pending/759-one-ic-pass-per-sweep.md) | New 2026-12-09, P3, not claimable until after the scope-1d pin: one IC pass per sweep; record the per-session series once and derive the measure's outputs from it (5.1 h measure plus 3.3 h record on 1d, about 89 h on the intraday records) (full rationale: the todo's priority note). |
| [760](pending/760-ops-tunable-launcher-literals-read-schema-bounds.md) | New 2026-12-09, P3, not claimable until after the scope-1d pin: launcher `apr_value_gate` pins for ops-tunable keys read the `config_schema` bounds, not a literal (workers done in d1ee0d8b8). Carried from todo 723. |
| [761](pending/761-reselect-one-name-after-a-split-row.md) | New 2026-12-09, P3, not claimable until after the scope-1d pin: one CLI to reselect a single name's canonical 5m after an operator split row (the SITM, SNDK and VIXM shape).|
| [762](pending/762-alpaca-5m-route-rescale-for-route-naming-split-rows.md) | New 2026-12-09, P3, not claimable until after the scope-1d pin: rescale Alpaca 5m bars by route-naming split rows in the selection (SITM's 3x step at 2026-12-02 stays in 5m, 1h and 15m until then; ledger 2026-12-09c exception). Sibling of 761. |
| [769](pending/769-session-calendar-as-data-nullable-trade-count-vw.md) | New 2026-12-11, P3 (todo 600 closure): session calendar as data and trade_count/vw as nullable raw columns; design note first, not before the first counted answer.

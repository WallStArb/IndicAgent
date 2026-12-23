---
status: pending
priority: P3
claimable: false
filed: 2026-11-09
source: owner 2026-11-09 ("clean up slop like Jim Simons would demand"); measured baseline below
---

# Slop audit: measure the consumer graph, then delete what has no reader

## What

Vulture at 80% confidence finds only 4 items, so dead-code lint is clean; the slop is structural. Baseline measured 2026-11-09:

- `feature_vectors`: 311 stored columns; the number with no consumer is not yet counted.
- Largest files: `feature_factory.py` 3,922 lines, `services/bar_reconciliation_audit.py` 3,146, `services/backfill_feature_factory.py` 2,424 (a second "feature factory": check for duplicated logic), `research/runner.py` 2,395, `kernels/price.py` 2,378, `providers/ibkr.py` 2,357, `services/_batch_utils.py` 2,241, `services/bar_derivation.py` 2,127.
- Docs: 468 markdown files (17 in `docs/plans/`, 106 archived). Tests: 524 files.

## Protocol (Musk 5-step, in order: requirements, delete, simplify, accelerate, automate)

1. Consumer graph: for every `feature_vectors` column, find the kernel, family, book, IC-measure or registry row that reads it. A column with no reader is NOT a deletion candidate (owner 2026-11-09: no reader does not mean no signal; never drop data that could contain signal). It is an untested hypothesis: route it to the `ic_measure` discovery sweep so it earns a counted verdict or a family. Output is a table in `docs/research/` with the counts per class.
2. Compare `backfill_feature_factory` against `feature_factory`; merge or delete the duplicate path.
3. After the Massive basis study (todo 600): delete the completeness logic it replaces (ask-ledger readers, most of D7 `bar_reconciliation_audit`, gap_plan for Massive spans).
4. Remove tests in the same commit as the code they cover.
5. Large-file splits only where step 1 or 2 shows a seam; size alone is not a reason.

## Gates

Never edit a module a live fingerprinted batch writer imports while its run is live or resumable. Each deletion: `/simplify`, `/review`, `pytest tests/unit/ -n auto`, and `repro_frozen` bit-identical when research or statistics files change. A column drop that touches a compressed hypertable follows the compressed-column migration template and ends with `VACUUM`.

## First measurement, 2026-11-09 (literal-name scan, an upper bound)

Of 311 `feature_vectors` columns, 104 are named in a research, service, measure or script module and 206 (66%) appear only in the kernels and `feature_factory.py` that produce them (examples: `aroon_*`, `cci_*`, `bars_since_*`, `bsl_dist_atr`, `choch_*`, `demand_*`, `breaker_*`). This overcounts unread columns: it misses dynamic reads (the IC measure over all columns, family selection by registry prefix). Next: join against the concept registry and the IC measure's column set, then split the 206 into read generically, read by a family, and truly unread. Do not drop any column on this scan alone.

## Ruling 2026-11-09 (owner): discovery over deletion for feature columns

Columns are deleted only on data-quality grounds: constant, all-NULL, exact duplicates (the todo 564 class), or failing the volume, lookahead or basis checks. Everything else stays and is swept by the `ic_measure` proposer, Renaissance-style: measure IC across all of them, count every look against the vintage, select with StepM, promote only on positive net expectation. The proposer's coverage of all 306 numeric columns is the thing to verify, and the multiple-testing count for a 206-column sweep must be declared before the sweep runs. The 66% figure above is a coverage-of-readers number, not a slop number. Code-side slop (duplicate factories, completeness logic Massive replaces, dead tests) is unchanged.

## What the discovery sweep tests per feature (owner 2026-11-09)

A feature that belongs to no family yet is evaluated three ways, in this order, each counted against the vintage:

1. Alone: IC term structure across horizons (`ic_measure` today).
2. Conditional on regime: IC split by the stored regimes (segment by regime). A near-zero pooled IC can hide a strong, sign-flipping conditional IC.
3. Incremental: IC after controlling for existing family members (partial or orthogonalized IC), as a candidate input to the S7 combiner. A feature correlated with an existing member adds nothing whatever its own IC.

Pairwise interactions are tested only for features that pass 1 or 2, or that carry a pre-registered mechanism. About 21,000 pairs among 206 columns would guarantee false positives; test hierarchically, declare the look count before the run, select with StepM. A feature that passes becomes a family member by pre-registration, never by an outcome screen alone (glossary: family).

## Verified 2026-11-09: the proposer already sweeps every numeric column

`services/ic_measure.py::feature_names` returns every numeric column of the feature table (types from `information_schema`): the `FeatureVector` fields in order, then every other numeric column sorted, "so a column the rebuild adds is measured, not skipped". `feature_vectors` holds 306 real columns, 4 text and 1 timestamptz, so all 306 numeric columns are measured pooled per feature x timeframe x horizon with Benjamini-Hochberg across the block. Level 1 of the discovery sweep therefore exists; the gap is not coverage.

Still to verify (unread so far): (2) regime-conditional IC (`measure/regime_disclosure.py` may cover disclosure only, not a per-regime IC term structure per feature), and (3) incremental IC against family members (nothing found in `measure/`; S7 combiner lives in `research/combiner.py`). Those two levels, plus the declared look count for a 306-column sweep, are the real work.

## Verified 2026-11-09: levels 2 and 3 are real gaps

- Level 2 (regime-conditional IC): `measure/regime_disclosure.py` is "the only regime-stratified IC the package computes", for `regime_volatility` only and "disclosure only"; the per-symbol x regime grid is gone. No per-regime IC term structure exists for the other regimes (quadrant, rates curve, HMM groups). Build it as a pure kernel in `measure/`, pooled cell per (feature, regime state, tf, horizon), counted.
- Level 3 (incremental IC): nothing in `measure/` partials a candidate against existing members. `research/contribution.py` is post-hoc accounting for members already in a book (additive attribution, leave-one-family-out, Shapley), diagnostics only, not candidate screening. A candidate screen needs partial IC against the factor-residualized member alphas the S7 combiner already stacks (`research/combiner.py` inputs).
- Both feed the same look count: declare it per sweep (features x regimes x horizons x tfs) before running, and select with StepM. Pure kernels, no I/O, determinism rule applies; edits under `statistics/` or `research/` need `repro_frozen` bit-identical.

Plan for levels 2 and 3: `docs/plans/2026-11-09-regime-conditional-and-incremental-ic.md`.

## Generation versus measurement (2026-11-09)

The sweep measures features that exist; it does not invent concepts. Concept generation is todo 440 (`generated_family`, a registered grammar over daily OHLCV, about 5,000 candidates enumerated lazily, one grammar plus selector counts as one attempt) plus owner and idea-doc concepts (`IDEAS.md`, `docs/ideas/`). A new concept needs a registered computation, the UCR `candidate -> shadow_only -> active` lifecycle and a counted verdict. Generated candidates and swept columns draw on one multiple-testing budget: declare both inside the same look count `n_looks`, select with StepM in-fold, and never let the grammar's size dilute the sweep's count unnoticed.

Scouting what should exist (rung 0 and 1): todo 603 and `docs/ideas/base-feature-scouting-and-the-research-ladder.md`.

## Review 2026-11-09 (Opus reviewer)

The look count is `n_looks` (bookkeeping), not `L` (E17 book memory). Counting for feature-level sweeps needs ledger entry E21 before any real-data run (see todo 603 and the idea doc). Level 3 runs in the research runner, not `ic_measure`. The proposer's 306 numeric columns are covered; `refuse_reaching_oos` keeps it inside the vintage.

## Status 2026-11-09 (updated same day, lead session)

The two drafts exist: ledger entry E21 and the section 11 amendment (both dated 2026-11-09, ADOPTED 2026-11-13). Remaining before any real-data sweep: the owner adopts or amends E21, the clean-data rule lifts, and the levels 2/3 kernels land per the plan. Until adoption the interim rule holds (sweep cells are evidence records; no real-data sweep).

## Status 2026-11-09 (classification join; worker indicagent-0b, brief d8)

The 104/206 literal split corrected by the reader-evidence join. Producer set = kernels,
`feature_factory.py`, `schemas.py` (FeatureVector), `backfill_feature_factory.py`,
`feature_vector_pipeline`/`feature_vector_writer` (persistence is producer side). Proposer
verified in code: `ic_measure.feature_names` enumerates every numeric column from
`information_schema`. Dashboard: 39 tracked TS files scanned, zero column references (signal
surface deleted, todo 509). Measurement basis: live `information_schema` (311 columns) and
`concept_registry` 2026-11-09; corpus = tracked code under src/ services/ scripts/ tools/
dashboard/ config/ plus `research/specs/` and current docs/plans preregs (archive excluded),
word-boundary scan with every hit verified in context. Scratch scripts not committed.

| class | count | evidence |
|---|---|---|
| structural keys | 3 | symbol, tf, bar_ts (read everywhere as keys) |
| text regime labels, named readers | 2 | regime, regime_volatility: `vocabulary_drift`, `measure/regime_disclosure`, `ops_pilot_compute_gate`, regime golden capture |
| numeric, read generically | 306 | the proposer, plus the same set covered by generic ops readers: `ops_feature_column_screen` (every column), `ops_broadcast_feature_audit` (registry-active gated set, dynamic SQL), `scripts/research/feature_matrix.py` (caller-supplied lists), `ops_dependence_length_diagnostic` |
| numeric, named by a current family or spec | 0 | no spec YAML names a stored column (families 1/2/daily-residual read residual returns and slot logic); the 5 names in the daily-residual prereg are section 6 disclosed prior looks plus a family-9 future note, not member inputs |
| truly unread | 0 | no numeric column lacks the proposer; every column also has at least one generic ops reader. E21 denominator: 306 numeric columns |

The 68 apparent named hits (outside producers and migrations) decompose, with overlap on a few
columns: 33 comment or docstring examples; 12 excluded by name in research tooling (5 canaries
and `hmm_duration` in `feature_matrix`, 6 velocity columns in the todo421/445 exclusion set);
11 name-only registrations (`seed_hmm_recipes` EXPECTED_COLUMNS); 7 same-identifier-different-
concept (`max_drawdown`, `dividend_yield`, `vix_z`, `vol_ratio`, `rel_volume`, `vol_of_vol`,
`range_pct_fast`); 5 dead-code mentions (`ic_math.vol_normalized_return` names `atr_z` and
`true_range_pct`, has no callers and references the deleted `ic_engine`;
`gradient_utils._HMM_KEY_MAP` names `hmm_prob_*`, no users); 4 source-scan pattern examples
(`in_lvn`, `opex_flag`, `swing_high_type`, `swing_low_type`); 5 prereg disclosures
(`ctf_momentum`, `rsi_slow`, `price_percentile_slow`, `stoch_k_slow`, `dist_from_high_slow`).
The earlier 104-count included producer-side persistence modules (schemas, rebuild writer,
pipeline), which are writers, not readers.

Registry overlay (323 feature rows: 290 active, 18 deprecated, 15 candidate):

- 18 deprecated concepts: none stored. 15 candidates: all stored (5 canaries plus the
  market_residual and market-attribute set, todo 603).
- 19 registered names with no stored column (kernel-only or removed outputs): amd_* (4),
  asian_session and overnight session distance features (5), days_to_month_end,
  hmm_vol_prob_elevated, in_london_kz, manip_strength, momentum_rank_z, new_high_flag,
  new_low_flag, ret_div_1m_5m, sweep_detected, volatility_rank_z, volume_rank_z.
- 2 stored columns with no registry row: high_low_spread, roll_spread (migration 526 kernels
  and APR seeds exist, zero data until the 186-26 rerun; the concept rows should land before
  the proposer first sweeps them).

Findings for follow-up, outside this lane:

1. days_to_month_end: concept active, column removed structurally (todo 115, per
   `ops_concept_registry_override`'s own usage example); the deprecation flip never ran.
2. `ic_math.vol_normalized_return` is dead code in `statistics/` (no callers; docstring
   references the deleted `ic_engine`).
3. `gradient_utils._HMM_KEY_MAP` is dead (kernels import only `linear_ramp`,
   `freshness_decay`).

## Status 2026-11-09 (registry reconciliation; worker indicagent-0b, brief d8)

Follow-up to the classification join above; registry-schema drift fixed before the first sweep.

1. days_to_month_end: deprecated through `ops_concept_registry_override`
   (`ConceptRegistryService.record_transition`, reason `operator_override`);
   `concept_transition_log` row 580 carries the full reason note. Pre-state backed up
   (active, enabled, group calendar, migration_284 provenance). Kernel note: `calendar_cycles`
   still declares the output from `ts_dt` alone and no kernel consumes it - a vestigial
   declaration, cleanup belongs to the factory lane, not the registry.
2. done: 4518ceca8: high_low_spread and roll_spread registered as candidates (migration 585, data-only, applied live; composition base, group volume, `kernels/liquidity.py`; data all-NULL until the 186-26 rerun).
3. The 19 registered-but-unstored names, verified against the live kernel registry
   (`discover_kernels`, 427 outputs): 18 are already deprecated with no kernel (true removed
   outputs, statuses correct, no action) - amd_distribution_direction,
   amd_manipulation_detected, amd_phase, asian_session_high_dist_atr,
   asian_session_low_dist_atr, hmm_vol_prob_elevated, in_london_kz, manip_strength,
   momentum_rank_z, new_high_flag, new_low_flag, overnight_high_dist_atr,
   overnight_low_dist_atr, overnight_range_pct, ret_div_1m_5m, sweep_detected,
   volatility_rank_z, volume_rank_z. The 19th is days_to_month_end (item 1): kernel-only,
   not a removed output. Nothing dropped; the earlier "kernel-only or removed" question
   resolves to all-removed except days_to_month_end.

Doc nit found while executing: `ops_concept_registry_override`'s docstring claims free-text
reasons are not persisted - stale; the CLI passes `--reason` into
`concept_transition_log.notes`, which exists.

## Merged 2026-11-26: vulture whitelist triage (was todo 309) and Ring 0 metrics (was todo 465)

Files and facts kept from the two todos (deleted in the consolidation batch):

- `tools/vulture_whitelist.py` and `[tool.vulture]` in `pyproject.toml`: CI blocks new dead code but the existing whitelist is untriaged. About 163 whitelisted functions and methods remain after the dead v2.x `src/intelligence/schemas.py` and `src/core/state_serializer.py` were deleted (456 entries). Method: by file or directory, delete the entry and the dead code, or confirm dynamic use (dataclass or Pydantic field, plugin registry, `getattr`, pytest fixture) and keep the entry with a comment. `--min-confidence 90` is the highest-signal first pass. Expected-dead archived-zone classes are not worth chasing (`ArchitectureViolation`, `PluginCallResult`, `MacroSignals`, `TemplateEvaluator`, `CorrelationAnalyzer`, `SkepticEvaluator`, `Dag`, `DataQualityMonitor`, `IntelligenceJournal` and similar). `src/persistence/repository/feature_repository.py`, `src/persistence/repository/parity_repository.py` and `src/core/schemas/parity.py` write only the archived `intelligence_features` table: check for deletion.
- `src/observability/metrics.py` (Ring 0, 55 instruments): delete the dead `LANGGRAPH_*` instruments, move the feature and bar-auditor instruments to Ring 1 (`src/intelligence/<area>/metrics.py` on a Ring 0 factory, exporter metric names unchanged), and add a domain-word check with a legacy allow-list to the `ring0-boundary` check in `tools/check_plugin_invariants.sh` (today it greps imports only). `FEATURE_QUALITY_FAILURES` and `FEATURE_LIFECYCLE_TRANSITIONS` move first.


## Measurement 2026-12-02 (indicagent-68, lead e2 lane; method: vulture without the whitelist, closure files from `services.ic_measure.job_code_modules` and the rebuild key's recorded module sets)

Closures (deferred to the re-pin batch, todo 723; no edit here): `rebuild_code_key` 73 files, ic_measure job keys 78 files, 116 distinct. Live units and the corpus run are also out: nothing under `services/` that a timer runs, `services/bar_reconciliation_audit.py` until D7 exits.

Counts at 4a48045c8 (vulture 2.16, `src services scripts`, min confidence 60, whitelist off): 605 findings, of which 397 are variables or attributes (dataclass and Pydantic fields, not dead code), 112 are functions, classes or methods outside both closures (2,716 flagged lines), 54 are functions, classes or methods inside a closure (1,337 lines; deferred). Whitelist entries 610 before this lane. Other ratchets: mypy baseline 367, glossary baseline 140, duplicate-test allow-list 32, skipped tests 9, unit suite 163 s.

Where the 112 sit: `src/intelligence` 669 lines, `src/providers` 554, `src/api` 443 (route handlers vulture cannot see, FastAPI decorators: not dead), `services/` 232 (timer-run: untouched), `src/config` 220, `src/core` 202, `scripts/research` 143, `src/observability` 128. A repo-wide `git grep -w` per name shows the main shape: most are exercised only by their own unit tests (production dead, test alive), e.g. `_d1_gaps.load_answered_windows` (89), `term_structure_lag.lag_term_structure` and `lag_ic_curve` (54), `SubscriptionManager` (35), `contribution.shapley_sampled`, `leave_one_out`, `correlation_clusters` (46), `cost_hurdle.estimate_cs_spreads` and `rank_turnover` (44), `core.models.elapsed_fraction`, `expected_bars_for_date`, `in_trading_break` (56), `daily_rule.basis_closes` (18, also named in todo 614). A module-level orphan scan (no importer anywhere outside tests) found only `venue_study.py` as a real orphan; the other flags (`src/api/*`, `regime_signals/*`, `research/power.py`) are loaded dynamically or by the app and are not dead.

Why most of the 112 do not go in one sweep: each needs its own judgement on whether the unit tests are the specification of a method kept for a reason (cost band, Shapley contribution, term-structure lag are research methods, not slop), whether a timer or live unit imports the host module (`providers/base.py` is imported by `ops_bar_nightly`; `core/models.py` by most services; `_d1_gaps.py` is cited by comments in `bar_derivation.py` and `bar_auditor.py`, both timer-run and not editable), and edits under `src/intelligence/research/` and `statistics/` need `repro_frozen` bit-identical under the parity lock.

Batch 1 (this lane): `src/intelligence/bars/venue_study.py` and its test, 423 lines, 2 files; no importer, its script `ops_venue_study.py` already deleted, the verdict is recorded in `config/bars/venue_study_verdict.json`. Ratchets: mypy baseline 367 to 365, vulture whitelist 610 to 606.

Open for later batches (offline, outside both closures, each needs its own go): the test-only research and statistics helpers (contribution, term_structure_lag, factors `loadings_at`), `scripts/research/cost_hurdle.py` helpers, `_d1_gaps.py` as a whole module after the stale comment pointers in the timer-run services are repaired at a quiet window, the `SubscriptionManager` and `core.models` methods. Deferred to todo 723: the 54 closure items, among them the dead helpers in todo 680 and 614 that sit in `kernels/`, `contract/` and `feature_vector*.py`.

Batch 2 (2026-12-02, indicagent-68): `scripts/infrastructure/backfill/_d1_gaps.py` (325 lines) and `tests/unit/scripts/test_d1_gaps.py` (309): the psycopg wrapper of the fetch pipeline that left with IBKR; only its own test imported it (traced over py and sh; `services/bar_auditor.py` and `bar_derivation.py` keep their own SQL copies). The canonical-truth-registry row (its function `detect_gaps_from_record` no longer existed) and the glossary sentence are corrected. Vulture whitelist 606 to 605. Four comments in timer-imported modules still name the deleted file and wait for the next edit of those modules (they are comments, no behaviour): `services/bar_auditor.py:83,284`, `services/bar_derivation.py:202,234`, `src/intelligence/bars/gap_plan.py:5,74`. Kept on purpose: `scripts/research/cost_hurdle.py` and `date_panel.py` (research methods cited by frozen preregs and promoted to survive the 186-16 deletion), `providers/base_provider_agent.py` `BaseProvider` (517 lines, no subclass or importer; the dormant streaming path's named Ring 0 base in the naming docs, so a ruling, not a deletion), `providers/base.py` (imported by `ops_bar_nightly`).

Batch 3 (2026-12-02, indicagent-68): nine stale vulture whitelist entries dropped, found by checking every entry's recorded file for the named symbol: `created_at`, `updated_at` (core/models.py), `_loaded_domain` x2, `get_concept`, `record_comparison_outcome` (concept_registry_service.py), `FEATURE_IC_PASSING_FDR_TOTAL` (metrics.py), `exceedances` (research/power.py), `promoted_at` (schemas/market_events.py); the symbol no longer exists in the file, and `vulture` still exits 0 with them gone. Whitelist 605 to 596. Three entries whose comment path read "sleeve and determinism config.py" are live (scripts/research/determinism/config.py) and stay. No code touched.

Batch 4 (2026-12-03, indicagent-68, lead e2; method: vulture without the whitelist, files outside both closures and outside `services/`, `research/`, `statistics/` and `providers/base.py`, then `git grep -w` per name over code, tests, tools and shell): six helpers with no caller anywhere, tests included, deleted: `ops_selection_gate.utc_date`, `SeriesDiff.class_counts`, `ops_selection_gate.vendor_labels` (its import `LABEL_TO_VENDOR_KIND` goes with it), `kafka_utils.KafkaConsumerClient.seek_to_end` (`OFFSET_END` import with it), `daily_rule.current_closes` and `basis_closes` (named in todos 614 and 191-22; the private `_basis_close` and `_by_vendor_day` they used still have callers). Six whitelist entries dropped, ratchet 596 to 590. Behaviour unchanged: nothing referenced them, and `daily_rule` is outside the rebuild and job closures (measured 2026-12-02), so no key moves. Kept on purpose: the test-only candidates (`vocabulary_service.group_label` and `group_description`, `manifest.start_all` and friends, `core.models` session methods, `resource_lease.backend_pid`, `scrub_rules.is_quarantine`, `corpus_manifest` methods; their unit tests are the specification of a method), pydantic validators and serializers (`_validate_session_id`, `serialize_timestamp`, `_require_utc_aware`), the urllib `redirect_request` override, `BaseWriter._create_consumer` (documented template helper of the dormant streaming path), `date_panel.sync_shift_null_p` and `cost_hurdle` (research methods cited by preregs), `self_healing` (a live service imports it).

Batch 5 (2026-12-03, indicagent-68; the whitelist count stays 590: removing the class unmasked `provider_name` on the DataProvider protocol): `SubscriptionManager` and `SubscriptionLimitError` (`src/providers/base.py`), used only by their own test since the streaming path went dormant, with the test class, the whitelist entry and the now-unread `PROVIDER_ACTIVE_SUBSCRIPTIONS` counter. Rebuild key 24513ef6740e and the three ic_measure job keys unchanged. The `core.models` methods stay: `in_trading_break` and `elapsed_fraction` have their own session tests and are session-model API.

Batch 6 (2026-12-03, indicagent-68, lands in the post-sweep window after the full suite and repro_frozen): `contribution.leave_one_out` (a duplicate of the LOFO `account()` computes inline) and `price_sanity.build_subject_key` deleted with their tests; the `_d1_gaps` comment pointers in `bar_auditor`, `bar_derivation` and `gap_plan` repaired. The other test-only research helpers stay, each for a recorded reason (commit body). Ruling (lead e2, 2026-12-03): `statistics/term_structure_lag` is the glossary's IC term structure; it stays as is and is wired when the intraday IC measure needs it, never retired as slop. The claim is released when batch 6 lands.

Batch 7 (2026-12-03, indicagent-61, claim taken over from the out-of-context indicagent-68, lead e2; batch 6 was parked on `wip/601-batch6`, archived 2026-12-16; its deletions are on main): the batch 4 method rerun over files outside `services/`, `research/`, `statistics/`, `providers/base.py`, the corpus run's executed files (`tools/pin_drift.py`, 129 files), the `ic_measure`, `select_books` and StepM battery closures and every module the armed chains invoke (180 files excluded). It finds no further dead function, method or class: the 39 findings left are the recorded keepers of batches 2 to 4 (FastAPI routes, the `cost_hurdle` and `date_panel` research methods, validators, `self_healing`, `BaseProvider`, `manifest`, `_create_consumer`, the urllib override) or symbols with live callers (`exclusive_file_lock`, `onboard_instrument`). Whitelist side: twenty entries name a symbol that vulture, run without the whitelist, no longer reports in the recorded file (now called, or gone): the `corpus_rerun._step_*` dispatch methods, `get_config` x2, `active_codes`, `same_slot_mean`, `spec._path`, `unsubscribe`, `checkpoint`, `raw_session_date` and three unused-variable entries (`tb`, `canonical_vendor`, `outside_span`). Dropped; vulture exits 0; ratchet 590 to 570. Three entries labelled `sleeve and determinism config.py` are live and keep their place with the label corrected to `scripts/research/determinism/config.py`. No code changed, so no key moves. The code-side function slop outside the closures is exhausted; what remains is the 54 closure items deferred to todo 723 and batch 6.

Step 1 consumer graph, measured 2026-12-05 (indicagent-68, `logs/lead/fv_consumer_graph.tsv`, script `fv_consumer_graph.py`): 310 columns; 227 are named by at least one consumer-layer file and 83 only by producers, the registry, tests or docs (all 83 appear in a test file). Limits: a literal-name scan, so an upper bound on use that misses dynamic access (getattr, f-strings) and generic reads such as `ic_measure`'s `feature_names` (the whole numeric set), counts short common tokens (`tf`, `symbol`, `regime`) wherever the word appears, and gives 218 columns only one or two consumer files; it tests none of the deletion classes (constant, all-NULL, exact duplicate, failing check), so it yields no delete list and the owner's 2026-11-09 ruling stands.

## Measurement 2026-12-06 (indicagent-f4, lead indicagent-1f; vulture 2.16 without the whitelist, minus the ic_measure job and `writer_code_modules` closures, minus every name with a code reference outside its own file)

Batch 8 is measured and parked, not landed: the lead's rule is no edit to a module the tier load or the derivation grid imports, and the one clean deletion touches `src/core/agent/__init__.py`, which every `BaseDaemon` and `BaseBatch` service imports.

- Ready for the quiet window: `src/core/agent/manifest.py` (96 lines, `ProcessManifest`) and `tests/unit/core/test_process_manifest.py`. Its only importer is the package `__init__` re-export; no service, script or doc outside `docs/research/archive/base-agent-enhancement.md` names it, and its `validate_topics` is a stub that raises until a Phase 52.7 that never landed. The same commit drops the `__init__` export and docstring words, the comment in `base.py` line 10 and five whitelist entries (`admin_client`, `start_all`, `stop_all`, `topology`, `validate_topics`).
- Everything else the scan leaves outside the closures is a recorded keeper or not dead: pydantic and dataclass validators (`spec.py`, `core/models.py`, `dlq_payload.serialize_timestamp`), research methods with their own tests (`contribution`, `term_structure_lag`, `cost_hurdle`, `seasonality`, `date_panel`, `battery_pass.importlib_diagnostic`, `factors.neutralize`), test-used lease and DB helpers (`resource_lease.backend_pid`) and the live `self_healer` unit's package.
- `src/intelligence/portfolio/weighting.py`: six functions (`standardize_scores`, `compute_mu`, `equal_weight_arm`, `ic_proportional_arm`, `mean_variance_arm`, `portfolio_exposure_stats`, 200 lines of the module) have only tests as callers, but the module is in the `ic_measure` job closure (`job_code_modules`, all three jobs) because `research/portfolio.py` imports `instrument_covariance` and `shrink_instrument_ic` from it. The deletion moves the job keys: todo 723's re-pin batch.

Lead ruling 2026-12-23 (todo 827): the recorded keepers `date_panel` (batches 2, 4, 7 and the 2026-12-06 measurement) and `resource_lease` (`backend_pid`) are deleted with their tests; nothing used them, and `cost_hurdle` from the same list went on 2026-12-16. Both ideas are stubbed in `docs/operations/script-archive-stubs.md`.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-09, P3 (demoted 2026-11-24 under the 2026-11-20 materiality rule; was P1). Slop audit: measure which of the 311 `feature_vectors` columns have no reader, check the duplicate feature factory, delete what Massive replaces; delete only on evidence. Merged 2026-11-26: the vulture whitelist triage (todo 309, about 163 whitelisted functions and methods) and the Ring 0 `metrics.py` domain-name cleanup (todo 465); file lists are in the todo body.

2026-12-13: the dormant streaming path deletion (audit A1) is complete on `wip/a1-streaming`; it lands on its own after run 8432096a is recorded (`.planning/a1-landing-runbook.md` there).

## Merged from todo 558, and leftovers of todo 652 (triage 2026-12-13)

- [ ] (558) Measure `ret_acf1_z` against `ret_autocorr_1` and fill `redundancy_group` from measured correlations. The pre-rebuild candidate list stays the owner's to change.
- [ ] (652) `structure_integrity` is 1.0 on nearly every row (no information): retire or redefine it.
- [ ] (652) `feature.bars_since_extreme_move.sigma_threshold` (2.0) applies to the std of absolute returns, about 1.2 sigma of returns, so the event fires on 22 to 30 percent of bars: rule the definition.
- [ ] (652) The column screen's context clock should come from the reference input series, not the screened rows.

## Status 2026-12-17 (lead ruling, key-move batch plan)

Not in the key-move batch, no counted test. `wip/601-batch6` is archived (stub in `docs/operations/branch-archive-stubs.md`) and its deletions are on main. The items still in a pinned closure (`weighting.py`, `contribution.leave_one_out`, `ic_math.vol_normalized_return`, `gradient_utils._HMM_KEY_MAP`, `backfill_feature_factory.py`) stay parked here; each would move the persistent hash, the ic_measure job keys or the rebuild key, so none rides the batch (`logs/lead/key-move-batch-plan-1217.md`). Out-of-closure deletions are unaffected.

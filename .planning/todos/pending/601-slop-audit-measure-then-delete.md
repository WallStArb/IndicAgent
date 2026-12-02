---
status: pending
priority: P3
claimable: true
claimed_by: indicagent-68
claimed_at: 2026-12-02T12:05:21+00:00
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
2. high_low_spread, roll_spread: registered as candidates (composition base, group volume,
   `kernels/liquidity.py`) by migration 585 (data-only idempotent INSERT, no DDL), applied
   live. The two stored columns sit inside the UCR before the 186-26 rerun populates them
   and the proposer first sweeps them; data is all-NULL until the rerun.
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


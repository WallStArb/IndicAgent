# Layer map

**Status:** current, 2026-11-30 (todo 711)
**Tags:** pipeline, layers, tables, single-writer, vocabulary

One page per layer of the v3.5 pipeline as built: what the layer does, the tables it owns, the
one module that writes each table, and the registries and terms it reads. The pipeline and its
invariants are adopted in `docs/plans/2026-09-26-unified-research-to-production-design.md`
(sections 3 and 12); vocabulary is `docs/foundation/glossary.md`; which vendor is truth per
timeframe is `docs/foundation/canonical-truth-registry.md`. This page places every table the
migrations create in exactly one layer; `tests/unit/test_layer_map.py` fails when a migration
adds a table this page does not place, or a table appears in two layers.

Data flows one direction:

```
reference ─┐
capture ──> canonical ──> universe ──> feature ──> measure ──> research ──> book ──> forward ──> capital
                                                                  (S6 ledger is the sole writer)
platform: APR, vocabulary, observability (read by every layer, written by none of them)
```

"Writer" names every module that writes the table; a table with two writers splits by a
declared segment or by column (enforced for the data layer by `tests/unit/test_single_writer_registry.py`).
"No writer" means nothing under `services/`, `src/` or `scripts/` writes the table today: it is
loaded once by a migration, or it is retained history.

## Reference

What an instrument is and how it is classified, point in time. `instruments` itself predates the
migrations, so the test does not place it: `src/config/instrument_onboarding.py` inserts a row and
`services/instrument_flags_writer.py` owns its flags. Onboarding follows
`docs/foundation/instrument-onboarding-sop.md`; registries: ITR
(`docs/foundation/instrument-tag-registry.md`), SCH
(`docs/foundation/security-classification-hierarchy.md`), CVR
(`docs/foundation/controlled-vocabulary-registry.md`).

| Table | Writer | Notes |
|---|---|---|
| `instrument_metadata` | `src/config/instrument_onboarding.py` | never hand-written |
| `instrument_flag_change` | `services/instrument_flags_writer.py` | prior and new value of every flag change; append-only |
| `instrument_classification` | `src/config/instrument_onboarding.py`, `src/config/classification_seed.py` | append-only, reclassify by close and insert |
| `classification_node` | `src/config/classification_seed.py` | scheme `indicagent_v1` |
| `classification_scheme` | `src/config/classification_seed.py` | |
| `instrument_tags` | `services/tag_calibrator.py`, `src/config/instrument_onboarding.py` | human rows are never overwritten |
| `instrument_annotations` | `services/tag_calibrator.py` | |
| `tag_vocabulary` | no writer (migrations) | ITR vocabulary |
| `factor_series_correlation` | `services/tag_calibrator.py` | tag calibration evidence |
| `security_type` | `services/security_type_writer.py` | common stock, ADR, ETF typing |
| `security_identifier` | `services/ticker_entity_map_writer.py` | ticker to entity map |
| `ticker_event` | `services/ticker_entity_map_writer.py` | renames and reuses |
| `listing_venue` | `services/listing_venue_writer.py` | |
| `listing_end` | no writer (migrations) | recorded by migration, never by code |
| `contract_metadata` | no writer (migrations) | futures tabled; read by `src/config/settings.py` |
| `roll_events` | no writer | futures tabled; 57 retained rows |

## Capture

Every vendor answer, kept. Raw is permanent and last-wins with a revision log (capture law 528);
nothing a vendor serves is dropped. Today two nightlies run: Massive
(`scripts/ops/bars/ops_massive_nightly.py`; canonical 1d selects Massive on every date, canonical 5m only to the 2026-11-16 seam) and
Alpaca (`scripts/ops/bars/ops_bar_nightly.py`). Times are in the `.timer` files.

| Table | Writer | Notes |
|---|---|---|
| `ohlcv_raw` | `services/ohlcv_raw_writer.py` | (vendor, kind) rows, last-wins |
| `ohlcv_revision` | `services/ohlcv_raw_writer.py`, `services/bar_derivation.py` | the revision log |
| `ohlcv_load` | `services/ohlcv_ingress_contract.py`, `services/bar_derivation.py` | one row per load |
| `ohlcv_load_file` | `services/ohlcv_ingress_contract.py` | one row per vendor file a load read (todo 733) |
| `ohlcv_feed_load` | `services/feed_load.py` | one row per whole vendor load of a month (702) |
| `ohlcv_request` | `services/ohlcv_request_writer.py` | what was asked of a vendor |
| `ohlcv_coverage` | `services/ohlcv_coverage_writer.py` | what each vendor has answered |
| `ohlcv_restatement_flag` | `services/ohlcv_ingress_contract.py` | a vendor changed a served bar |
| `ohlcv_empty_history` | no writer (migrations) | names a vendor answered with nothing |
| `reference_raw` | `services/reference_raw_writer.py` | raw vendor reference payloads |
| `definition_epoch` | no writer (migrations) | |
| `corporate_action` | `scripts/ops/bars/ops_split_detect.py`, `scripts/ops/bars/ops_split_calendar_audit.py`, `scripts/ops/bars/ops_sip_raw_landing.py` | splits; segmented by `inferred_by` |
| `distribution_event` | no writer | distributions in kind (migration 718); not a split, no stored price is rescaled |
| `dividend_events` | `services/dividend_event_writer.py` | unknown outside coverage, never zero |
| `dividend_event_coverage` | `services/dividend_event_writer.py` | |
| `dividend_event_coverage_gap` | `services/dividend_event_writer.py` | |
| `dividend_date_dispute` | no writer | historical rows; the two-source reconciliation retired with the IBKR dividend source (2026-12-05) |
| `short_interest` | `services/short_interest_writer.py` | Massive short interest versions; available at the FINRA publication date, never settlement |
| `short_interest_publication` | `services/short_interest_writer.py` | FINRA publication calendar, one row per captured change |
| `economic_series_observation` | `services/economic_series_writer.py` | FRED, NY Fed; join on decision time |
| `economic_series_observation_coverage` | `services/economic_series_writer.py` | |
| `borrow_availability_snapshots` | no writer | retained history; no reader in code |

## Canonical

The selection: a rebuildable pure function of raw plus the source policy
(`ops_selection_gate.py --compare` proves it). 1d is Massive from 2003-09-10 on; 5m is Massive to the
2026-11-16 seam, Alpaca after; dated symbol rows are the exceptions; 15m and 1h derived from 5m. Compute reads the `market_data_ohlcv_tradeable` view,
never the table.

| Table | Writer | Notes |
|---|---|---|
| `market_data_ohlcv` | `services/bar_selection.py`, `services/bar_derivation.py` | selection (5m, 1d) and derivation (15m, 1h) segments |
| `session_window_price` | `services/session_window_price_writer.py` | mean 5m close away from the open and close, from raw 5m through the selection rules; the daily blend's target price (migration 713) |
| `session_window_price_build` | `services/session_window_price_writer.py` | the completion record of a price build: names, code and parameters; S0 refuses without it (migration 714) |
| `bar_source_policy` | `scripts/ops/bars/ops_source_policy.py` | read through `bar_source_policy_current` |
| `bar_session_choice` | `services/bar_selection.py` | |
| `bar_kind_cutover` | `scripts/ops/bars/ops_sip_raw_landing.py` | per-name switch from `sip_rth` to `sip_raw` (migration 687, todo 770); its landing step writes it |
| `bar_derivation_batch` | `services/bar_derivation_batch.py` | |
| `bar_content_digest` | `services/bar_derivation.py` | per-name digests D7 checks |
| `bar_quality_flag` | `services/bar_derivation.py`, `services/bar_scrub.py` | |
| `bar_hold` | `services/bar_hold.py` | pinned holds on a name's bars |
| `integrity_monitor` | `src/core/integrity_monitor.py`, `scripts/ops/alpha/ops_dependence_length_diagnostic.py` | D7 verdicts and audits; segmented by `monitor_type` (the script owns `ic_bootstrap`) |

## Universe

Which names are members on each day, point in time (stage 2 rule:
`docs/plans/2026-11-13-stage2-universe-preregistration.md`). Never screened on history or
returns.

| Table | Writer | Notes |
|---|---|---|
| `universe_membership` | `services/universe_membership_writer.py` | membership per name per day |
| `universe_membership_build` | `services/universe_membership_writer.py` | one row per build |

## Feature

Feature and regime columns per name and bar, computed by the kernels in
`src/intelligence/features/kernels/`. Every feature is a `feature` concept in UCR
(`docs/foundation/unified-concept-registry.md`) with a group (structure, session, volatility,
volume, calendar, momentum, regime, macro, oscillator, cross_tf, quant); `concept_registry` is the
feature catalog.

| Table | Writer | Notes |
|---|---|---|
| `feature_vectors` | `services/backfill_feature_factory.py` | also the corpus rerun's `stage_1d` |
| `market_regimes` | `services/cross_sectional_regime_model.py` | per `regime_group` |
| `market_regimes_override` | `services/cross_sectional_regime_model.py` | |
| `macro_features` | no writer | retained history; no reader in code |

## Measure

Standalone IC: the proposer, the IC term structure and member monitoring
(`src/intelligence/measure/`). Targets come from the kernel `panel.forward_returns`, open to open.

| Table | Writer | Notes |
|---|---|---|
| `feature_ic_scores` | `services/ic_measure.py` | through `services/batch_support/bulk_load.py` |
| `concept_evaluation` | `services/feature_lifecycle.py` | IC scores into lifecycle evidence |

## Research

S0 panel, S1 target, S2 families, S3 guards, S7 combiner, construction rule, S8 book test
(`src/intelligence/research/`). Every backtest goes through the runner and is counted; the S6
ledger (`src/intelligence/research/ledger.py`) is the sole writer of attempts and recipes. The
corpus rerun (`services/corpus_rerun.py`) runs the compute stages as one fingerprinted run.

| Table | Writer | Notes |
|---|---|---|
| `research_run` | `src/intelligence/research/ledger.py` | one row per counted attempt |
| `research_run_series` | `src/intelligence/research/ledger.py` | stored series StepM re-tests |
| `concept_recipe` | `src/intelligence/research/ledger.py` | recipe versions |
| `concept_parent` | `src/intelligence/research/ledger.py` | |
| `concept_registry` | `src/intelligence/concept_registry_service.py`, `src/intelligence/research/ledger.py`, `scripts/ops/alpha/ops_broadcast_feature_audit.py` | only the service flips a status; the audit script writes `metadata` only |
| `concept_transition_log` | `src/intelligence/concept_registry_service.py` | |
| `concept_gate` | no writer (migrations) | gate definitions |
| `concept_annotation` | no writer | |
| `gate_evaluations` | no writer | read by `src/api/routes/research.py` |
| `corpus_run` | `services/corpus_rerun.py` | the compute record of a run |
| `corpus_run_step` | `services/corpus_rerun.py` | |
| `provenance_batch` | `services/batch_support/bulk_load.py`, `scripts/ops/ops_corpus_supersede_run_rows.py` | lineage of every bulk load; the script only marks a batch `superseded` |
| `minute_bar_cache` | `scripts/ops/bars/ops_minute_cache_load.py` | rebuildable split-adjusted Massive 1m bars (migration 694, not applied); no canonical reader |

## Book, forward and capital

Not built (phase 188). A book is a frozen `book` concept plus its recipe; `BookTracker` and
`BookPositionWriter` will run it forward with the research code on its own unsearched forward
span; capital sizes from the cost model. Execution is an interface only until a book passes
confirmation.

| Table | Writer | Notes |
|---|---|---|
| `forward_span_look` | `tools/forward_span_guard.py` | counts each look at a book's forward span |

## Platform

Read by every layer, owned by none: the APR (`docs/foundation/adaptive-parameter-registry.md`),
the controlled vocabulary, and observability.

| Table | Writer | Notes |
|---|---|---|
| `config_state` | `src/config/config_service.py` | read via `ConfigService.get()` |
| `config_history` | `src/config/config_service.py` | every write, with `changed_by` and `reason` |
| `config_schema` | no writer (migrations) | keys are added by migration |
| `config_guarded_key` | no writer (migrations) | the result-moving keys `trg_config_history_guarded_writer` guards; keys are added by migration |
| `config_outbox` | `src/config/config_service.py` | no reader |
| `controlled_vocabulary` | no writer (migrations) | CVR codes |
| `vocabulary_group` | no writer (migrations) | |
| `vocabulary_group_member` | no writer (migrations) | |
| `dlq_events` | no writer | streaming path removed (audit A1) |
| `service_health_events` | `services/service_auditor.py` | auditor stopped (todo 693) |
| `shadow_registry` | no writer | retained history |

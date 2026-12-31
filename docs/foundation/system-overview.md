# System overview

**Status:** current
**Tags:** overview, pipeline, layers, rings, fact owners

One page that places every part of the system and names the one file that owns each fact. It holds no
values, counts or run ids: those are kept in the owner file named in the last section. The adopted design is
`docs/plans/2026-09-26-unified-research-to-production-design.md`; this page is the map, the design is the
argument. For a reader who has not seen the code, start with
[how the system works](how-the-system-works.md).

## Pipeline

Data flows one direction. Each box writes through one module per table (`docs/foundation/layer-map.md`).
Dashed boxes are not built.

```mermaid
flowchart LR
    subgraph ingest
        V[Massive nightly<br/>Alpaca nightly] --> RAW[(ohlcv_raw)]
        RAW --> SEL[bar_selection<br/>bar_derivation]
        POL[(bar_source_policy)] --> SEL
        SEL --> CAN[(market_data_ohlcv)]
    end
    CAN -->|market_data_ohlcv_tradeable| FEAT[feature<br/>feature_vectors<br/>market_regimes]
    FEAT --> MEAS[measure<br/>ic_measure<br/>feature_ic_scores]
    MEAS --> RES[research<br/>S0 panel, S1 target, S2 families,<br/>S3 guards, S7 combiner,<br/>construction rule, S8 book test]
    RES --> LED[(S6 ledger<br/>research_run)]
    LED --> BOOK[frozen book]
    BOOK -.-> FWD[forward runner<br/>BookTracker<br/>BookPositionWriter]
    FWD -.-> CAP[capital]
```

- ingest: vendor answers are stored whole in `ohlcv_raw`; the canonical table is a rebuildable selection
  from raw plus the source policy. Rules per timeframe and date: `docs/foundation/canonical-truth-registry.md`.
  Capture entry points: `scripts/ops/bars/ops_bar_nightly.py` (Alpaca) and
  `scripts/ops/bars/ops_massive_nightly.py` (Massive).
- feature: kernels in `src/intelligence/features/kernels/`, written by `services/backfill_feature_factory.py`.
  The corpus run (next section) is the counted way to rebuild the stored features.
- measure: `services/ic_measure.py` writes `feature_ic_scores`. Rules: `docs/foundation/ic-measurement-methodology.md`.
- research: `src/intelligence/research/`; every backtest goes through the runner and is counted. The S6 ledger
  (`src/intelligence/research/ledger.py`) is the sole writer of `research_run`.
- book, forward, capital: design sections 4, 7.3 and 16; promotion rules in `docs/operations/operations-promotion-protocol.md`.

## Corpus run

The corpus run is the fingerprinted rebuild of stored features and the IC measure under one run id. States
are the steps of `build_steps` in `services/corpus_rerun.py`; a run of scope `1d` has no span steps. The full
procedure, gates and recovery are in `docs/foundation/corpus-run-lifecycle.md`.

```mermaid
stateDiagram-v2
    [*] --> data_gate
    data_gate --> pin_gate
    pin_gate --> pilot: hold opens when pin_gate completes
    pilot --> stage_1d
    stage_1d --> feature_complete: scope 1d
    stage_1d --> span_steps: scope all
    span_steps --> feature_complete
    feature_complete --> ic_measure
    ic_measure --> d19_bound: hold released after the last held-window reader
    d19_bound --> canary
    canary --> [*]
```

Every step refuses unless its upstream step of the same run is completed, and a completed step re-invoked is
a no-op. Between `pin_gate` and the release after the last held-window reader (the record, in the counted flow), the blocking timers are held so no bar moves.

## Layers and rings

Two separate maps. Rings say what a module may import; layers say where a unit sits in the service DAG.

```mermaid
flowchart TB
    subgraph R2[Ring 2: daemons and batch writers]
        S[services/]
    end
    subgraph R1[Ring 1: domain]
        I[src/intelligence/]
    end
    subgraph R0[Ring 0: portable infrastructure, no domain vocabulary]
        C[src/core/]
        O[src/observability/]
    end
    S --> I
    S --> C
    I --> C
    S --> O
    I --> O
```

- Rings and naming: `docs/foundation/naming-system.md`. Ring 0 never imports from `services/`.
- Layer order of the pipeline (reference, capture, canonical, universe, feature, measure, research, book,
  forward, capital) and each layer's tables and writers: `docs/foundation/layer-map.md`.
- Layer number of each systemd unit: `production/dag_manifest.yaml`. Lower is upstream.
- Scripts under `scripts/` and tools under `tools/` are operator entry points; they call the same writers and
  never add a second writer for a table.

## Fact owners

Update the owner and nothing else; every other document links.

| Fact | Owner |
|---|---|
| Unit list, DAG layer, agent id | `production/dag_manifest.yaml` (the unit files are under `production/systemd/`, `production/standby/` and `tools/systemd-user/`) |
| Schedules | the `.timer` files in those directories |
| Which timers a corpus run holds | APR key `infra.corpus_rerun.blocking_timers` |
| Table to writer | `docs/foundation/layer-map.md`, enforced by `tests/unit/test_layer_map.py` |
| Numeric values and switches | APR `config_state`; docs cite the key (`docs/foundation/adaptive-parameter-registry.md`) |
| Vendor truth per timeframe and date | `bar_source_policy` (read `bar_source_policy_current`) and `docs/foundation/canonical-truth-registry.md` |
| Step order and pin checks of a corpus run | `services/corpus_rerun.py` (`build_steps`, `CorpusRerun.pin_checks`), explained in `docs/foundation/corpus-run-lifecycle.md` |
| Counting rules (what is a look, vintage, selection) | design section 7 and `docs/plans/methodology-change-ledger.md` |
| Running state: active run, counts, holds, who is on which lane | `.planning/STATE.md` |
| Terms | `docs/foundation/glossary.md` |
| Package map of the domain code | `src/intelligence/CLAUDE.md` |
| Todo priorities and critical path | `.planning/todos/PRIORITIES.md` |

## Canonical documents

Foundation:
[principles](principles.md), [design principles](design-principles.md), [north-star truths](north-star-truths.md),
[glossary](glossary.md), [naming system](naming-system.md), [layer map](layer-map.md),
[canonical truth registry](canonical-truth-registry.md), [APR](adaptive-parameter-registry.md),
[IC measurement methodology](ic-measurement-methodology.md), [unified concept registry](unified-concept-registry.md),
[instrument tag registry](instrument-tag-registry.md), [controlled vocabulary registry](controlled-vocabulary-registry.md),
[security classification hierarchy](security-classification-hierarchy.md), [instrument data model](instrument-data-model.md),
[instrument onboarding SOP](instrument-onboarding-sop.md), [harness improvement SOP](harness-improvement-sop.md),
[documentation system](documentation-system.md), [Musk 5-step process](musk-5-step-process.md),
[performance investigation SOP](performance-investigation-sop.md),
[compressed column migration](timescaledb-compressed-column-migration.md), [business requirements](business-requirements.md),
[product laws](product-laws.md), [APR calibration backlog](apr-calibration-backlog.md),
[corpus run lifecycle](corpus-run-lifecycle.md), [counted-answer runbook](counted-answer-runbook.md),
[look counting](look-counting.md).

Operations:
[infrastructure](../operations/operations-infrastructure.md), [database](../operations/operations-database.md),
[observability](../operations/operations-observability.md), [disaster recovery](../operations/operations-disaster-recovery.md),
[security](../operations/operations-security.md), [promotion protocol](../operations/operations-promotion-protocol.md),
[corpus rerun runbook](../operations/corpus-rerun-runbook.md), [guarded run runbook](../operations/guarded-run-runbook.md),
[corpus first-run disclosures](../operations/corpus-first-run-disclosures.md),
[post-rerun regime and concept prep](../operations/post-rerun-regime-and-concept-prep-runbook.md),
[stage 2 membership rebuild](../operations/stage2-membership-rebuild-runbook.md),
[Massive step 7](../operations/massive-step7-runbook.md), [owner action sheet](../operations/owner-action-sheet.md),
[log artifact stubs](../operations/log-artifact-stubs.md).

Design and reference: [unified design](../plans/2026-09-26-unified-research-to-production-design.md),
[methodology ledger](../plans/methodology-change-ledger.md), [gotchas](../reference/gotchas.md),
[cheatsheet](../reference/cheatsheet.md).

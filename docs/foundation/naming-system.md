# Naming System

**Status:** current
**Last Updated:** 2026-09-04 (verification pass: §4 Domain Objects table — `AIContext`/`AIContextCache` rename to `SignalContext`/`SignalContextCache` confirmed complete in code, table updated; §4 Mechanical Derivation Table — `signal_tracker`'s topic/table/systemd-unit rows corrected against code then (no owned topic/table; its compute unit has since been removed); §4 Surface 7 abbreviation-floor note — `signals.py` cleanup item confirmed resolved. Prior: 2026-08-10, §4 added Surfaces 6-8 — REST API Routes, Functions and Methods, Module-Level Constants, derived from live codebase convention + REST/PEP 8 standards; Operational Files renumbered Surface 6→9; §7 added Volatility state domain-specific scale — `calm`/`elevated`/`turbulent` for `feature_vectors.regime_volatility`, Phase 172)
**Extended discussion:** `docs/reference/renaissance-naming-philosophy.md` (worked reasoning for the governing tests and model-evolution protocol only — not a second source of current naming fact; git history is the record of the 2026-05/06 vocabulary rename phase)

---

## Purpose

This document is the complete vocabulary system for the IndicAgent codebase. It is a portable foundation: when a new project is started, this document and `src/core/` travel with it unchanged.

The naming system is not a style guide. It is a mathematical specification of what kinds of objects exist in this system, how they are named, and how that naming is mechanically derived and enforced. Every name is a claim about what an object IS. Claims must be true.

---

## 1. Philosophy and Governing Tests

### The Core Principle

**The vocabulary IS the model. The model IS the vocabulary.**

When a senior quant reads a list of class names, they are reading the mathematical architecture. When names describe mechanism instead of role, the code has drifted from the model. Naming cleanup is not cosmetic — it restores the identity between model and code.

### The Invariant

> **A name is correct if and only if a domain expert who has never seen the implementation can correctly predict the object's mathematical role, its inputs, and its output contract from the name alone — without reading any code.**

This is the single criterion. The three governing tests are tools for applying it. When they conflict or leave a case unresolved, return to the invariant.

### Three Governing Tests

**The Whiteboard Test**
Write the name on a whiteboard in a mathematics seminar. Would a quant immediately understand what the object IS? `SkepticEvaluator` passes. `SkepticComputeAgent` fails. `context` passes. `ctx` fails.

**The Survival Test**
If you replaced the implementation tomorrow — swap the LLM for a neural net, swap Kafka for a message queue — would the name still be correct? `BarAggregator` survives. `BarAggregator` does not — `Compute` describes mechanism.

**The Portability Test** *(Ring 0 only)*
Could this name be extracted into a shared library and used unchanged in a credit risk system or options pricing engine? `BaseDaemon` passes. `AIContext` fails — it names a trading intelligence construct.

### What Fails All Three Tests

- **Mechanism words:** `Compute`, `Process`, `Handle`, `Manage`, `Execute`
- **Unearned role words:** `Agent` on a component that is called, not autonomous
- **`Base*` on domain objects:** `BaseGroupCoordinator` implies a non-base exists. `Evaluator` (abstract) is simply the type.
- **Code abbreviations:** `ctx`, `cfg`, `msg`, `sig`
- **Three unrelated semantic units:** three related words in a compound (`RegimeCoherenceAnalyzer`) are fine — the smell is *unrelated* concepts. The CI advisory check flags four or more PascalCase segments.

---

## 2. The Four Ring Architecture

Every file, class, and module belongs to exactly one ring.

```
Ring 0  src/core/, src/observability/, src/persistence/, src/monitoring/
        Portable infrastructure. No domain vocabulary.
        Travels to any new project verbatim.

Ring 1  src/intelligence/, src/config/, src/providers/, src/self_healing/, src/validation/
        Domain layer. IndicAgent-specific vocabulary is correct here.

Ring 2  services/
        Runtime processes (daemons). Pure role nouns.
        Location and BaseDaemon inheritance encode "this is a daemon."

Ring 3  src/api/, dashboard/, production/
        External interfaces. Follows surface-specific conventions.
```

**Outer rings depend on inner rings; inner rings must never depend on outer rings:**

```
Ring 0  →  no imports from Ring 1, 2, or 3
Ring 1  →  imports from Ring 0 only
Ring 2  →  imports from Ring 0 and Ring 1
Ring 3  →  imports from any ring
```

**Note on Ring 1 sub-modules:** Files within Ring 1 directories that contain purely generic patterns with no IndicAgent vocabulary may be factored into Ring 0 when they genuinely pass the portability test.

### Rings vs Intelligence Tiers

Rings and the I1–I8 tiers are orthogonal. Rings describe portability. Tiers describe position in the mathematical pipeline.

**File location encodes tier membership; class names do not repeat tier codes.**

In the removed v2.x tier layout, `rsi.py` under the `i1_indicators` directory held `RSIPlugin`, not `I1RSIPlugin`. Tier is structural metadata encoded in the directory. Exception: when tier membership is the concept itself (an object that manages tier boundaries), the tier code may appear in the name.

### Intelligence Tier Code Glossary

When tier codes appear in documentation or code, they map to these descriptive names:

| Code | Name | Purpose |
|------|------|---------|
| I1 | indicators | Technical indicators: RSI, MACD, ATR, ADX, etc. |
| I2 | composite_events | Composite event detectors: momentum acceleration, multi-timeframe signals |
| I3 | structure | Market structure: swing highs/lows, support/resistance levels |
| I4 | context | Context features: GARCH volatility, Kalman filters, VWAP, volume profile, regime |
| I5 | patterns | Chart patterns: head & shoulders, triangles, wedges |
| SMC | smart_money | Smart money concepts: BOS/CHoCH, order blocks, fair value gaps |
| I6 | confluence | Cross-timeframe confluence scoring for signal confidence |
| I7 | signals | Trading signal generation with entry/exit framing |
| I8 | AI_narrative | LLM-driven narrative generation and meta-analysis |

**Usage:** In docs, use first-mention expansion: "indicators (I1)" or "I1 indicators". After first mention, the code alone is sufficient.

### `Base*` Prefix Rule

- Ring 0 infrastructure bases keep `Base*`: `BaseDaemon`, `BaseWriter`, `BaseProvider`. They are shared implementation foundations.
- Mathematical abstract types drop `Base*`: the abstract class IS the type. `Evaluator`, not `BaseEvaluator`.

### `Agent` Retirement Rule

`Agent` is retired as a *mechanism word* — when it describes how something works rather than what it IS. `ComputeAgent`, `DataAgent`, `ProcessAgent`, `HelperAgent` all fail because they describe mechanism, not role.

`Agent` is **correct** when the object genuinely IS an autonomous AI agent: an LLM-driven worker that acts on its own judgment to produce a scored output. `AgentRegistry` (the registry of AI agents), `AgentSpec` (the YAML spec for an AI agent), `self._agents` (the list of AI agents in a group coordinator), and `agent_id` are all correct because the things they name are or directly describe AI agents.

The test: can you replace "agent" with a more specific mathematical role name (`Evaluator`, `Synthesizer`, `Analyzer`) without losing meaning? If yes — use the specific name. If no — the object IS an agent and `agent` is appropriate.

**`agent_id` operational note:** The metric label `agent_id` and structlog field `agent_id` are preserved for compatibility with existing Grafana dashboards and OTel pipelines.

---

## 3. The Complete Taxonomy

Two vocabularies. Every object belongs to exactly one category in exactly one vocabulary.

### Vocabulary A — Mathematical Objects

Called, not run. No Kafka connection, no systemd unit, no daemon loop. Live in Ring 0 or Ring 1. Abstract types are the type itself — no `Base*` prefix.

| Category | Mathematical role | Output contract | Example |
|----------|-----------------|-----------------|---------|
| `Evaluator` | Evaluates from a specific perspective, produces a scored judgment | Score ∈ [0,2] or qualitative judgment | `SkepticEvaluator`, `RegimeCoherenceEvaluator` |
| `Analyzer` | Performs structured analytical computation | Structured typed result | `CorrelationAnalyzer`, `CrossAssetAnalyzer` |
| `Synthesizer` | Combines multiple signals into qualitative synthesis | Narrative or annotation | `NarrativeSynthesizer` |
| `Detector` | Detects presence or absence of a pattern or condition | Boolean or classified signal | `BreakoutDetector`, `RegimeDetector` |
| `Classifier` | Assigns inputs to mutually exclusive categories | Enumerated category | `SessionClassifier`, `VolatilityClassifier` |
| `Aggregator` | Combines multiple numerical inputs into a unified measure | Scalar or vector | `ConfluenceAggregator`, `CISAggregator` |

### Vocabulary B — Runtime Processes

Run autonomously. Have a daemon loop, systemd unit, Kafka subscription or timer trigger. Live in Ring 2. `BaseDaemon` inheritance and `services/` location encode daemon nature; the name encodes role only.

| Category | Role | I/O | Example |
|----------|------|-----|---------|
| `Provider` | Ingests from external source → stream | External → Kafka | `IBKRProvider`, `BarReplayProvider` |
| `Merger` | Combines multiple streams into one | Kafka × N → Kafka | `ProviderMerger` |
| `Aggregator` | Aggregates streaming data into higher-level events | Kafka → Kafka | `BarAggregator` |
| `Analyzer` | Computes analytical metrics as a daemon | Kafka / Timer → Kafka | `MacroAnalyzer`, `SignalMetricsAnalyzer` |
| `Writer` | Persists from stream to storage | Kafka → DB | `FeatureWriter`, `SignalWriter` |
| `Tracker` | Manages business object state over time | Kafka → State + Kafka | `SignalTracker` |
| `Auditor` | Validates data integrity, self-heals | DB → Corrections | `SignalAuditor`, `BarAuditor` |
| `Monitor` | Watches conditions, dispatches alerts | Kafka / DB → Alerts | `AlertMonitor` |
| `Orchestrator` | Coordinates multi-step batch workflows | Timer → Jobs | `MLOrchestrator` |
| `Trainer` | Executes model training | Data → Model artifact | `MLTrainer`, `HMMTrainer` |
| `Publisher` | Reads from DB/outbox and emits to stream | DB → Kafka | `OutboxPublisher` |

### Disambiguating Shared Suffixes

`Aggregator` and `Analyzer` appear in both vocabularies. **Ring determines vocabulary.** A class in Ring 0/1 is a mathematical object — called, stateless. A class in Ring 2 is a daemon — autonomous, owns a lifecycle. `BaseDaemon` inheritance is the mechanical boundary.

### Plain Role Nouns (Ring 2 exemption)

Some Ring 2 daemons are the concept itself — no category suffix adds precision. Listed explicitly and exempt from the taxonomy suffix requirement:

| Name | Reason |
|------|--------|
| `IntelligencePipeline` | IS the pipeline — any suffix would misrepresent the unified I1-I7 compute process |
| `AlphaSwarm` | IS the swarm — the swarm is the architectural concept |
| `NarrativeSwarm` | Same pattern — group coordinator IS the swarm |
| `AlphaEngine` | Legacy (retired 2026-09-26 by `docs/plans/2026-09-26-unified-research-to-production-design.md` section 15.2): was the IC measurement + ensemble alpha generation system. No new code uses it; kept in the list only for historical class names. The forward runner is `BookTracker` (compute, `Tracker` suffix) plus `BookPositionWriter` (persistence) |
| `PrecedentEngine` | IS the retrieval engine — the pgvector k-NN historical-retrieval layer that produces precedent-derived predictors that enter books as family members (re-scoped 2026-09-26 by the unified design; the ensemble machinery is deleted). Not a second system (D4 rescope, `docs/research/intel-precedent-engine.md`) — never call it "System 2" or "independent." Renamed twice: `AnalogEngine` → `CaseSubstrate` (2026-07-09) — "analog" collided with the electronics sense of the word given this codebase's dense signal-processing vocabulary (see naming-system.md §1 Whiteboard Test). `CaseSubstrate` → `PrecedentEngine` (2026-07-13) — "Substrate" was a generic materials/infra metaphor that didn't itself pass the Whiteboard Test (a quant reading it cold wouldn't know it's a k-NN retrieval index); "Precedent" is plain English that states the question the system answers ("has this happened before, what followed") without requiring case-based-reasoning domain knowledge, and avoids two collisions "Pattern"/"History" alternatives would have hit (existing I5 Pattern Recognition tier; existing historical-backfill pipeline vocabulary). |

New plain role nouns require explicit addition to this table. The anti-creep rule applies.

### The Composability Principle

A composition earns its own name when it has a **stable mathematical identity that outlives its current members**: if members can be replaced without changing what the composition IS, the name is correct.

Rules:
1. **Name by role, never by members.** `AlphaSwarm` not `SkepticCorrelationCounterfactualGroup`.
2. **A composition that IS its pipeline does not earn a separate name.**
3. **Coordinators name separately from members.** `NarrativeSwarm` (Ring 2 daemon) is distinct from `NarrativeSynthesizer` (Ring 1 mathematical object).

### Taxonomy Governance

**Anti-creep rule:** A new category requires at least two distinct existing objects that share the same mathematical role and fit no current category. One object maps to the nearest existing category.

**Governance:** Taxonomy additions require the proposer to demonstrate the three governing tests pass and the anti-creep rule is satisfied, reviewed by at least one engineer with domain knowledge. The spec is the decision framework — not a vote.

### Machine-Readable Taxonomy Block

```yaml
taxonomy:
  mathematical_objects:
    suffixes: [Evaluator, Analyzer, Synthesizer, Detector, Classifier, Aggregator]
    rings: [0, 1]
    no_base_prefix: true
  runtime_processes:
    suffixes: [Provider, Merger, Aggregator, Analyzer, Writer, Tracker, Auditor, Monitor, Orchestrator, Trainer, Publisher]
    plain_role_nouns: [IntelligencePipeline, AlphaSwarm, NarrativeSwarm, AlphaEngine, PrecedentEngine, ICEngine]
    rings: [2]
    inherits: BaseDaemon
  infrastructure_bases:
    classes: [BaseDaemon, BaseWriter, BaseProvider, BaseAIWorker, BaseGroupCoordinator]
    rings: [0, 1]
    base_prefix: permitted
    note: >
      BaseGroupCoordinator lives in Ring 1 (src/intelligence/ai/group_coordinator.py) because
      it carries domain-specific shadow_registry and LLM chain wiring. All others are Ring 0.
  behavioral_mixins:
    suffix: Mixin
    rings: [0, 1]
    rule: provides methods only — no persistent state of its own
  enumerations:
    suffix: none — PascalCase singular noun
    rings: [0, 1, 2]
    members: UPPER_SNAKE_CASE
  configuration_objects:
    suffix: Config
    rings: [0, 1]
    rule: component-scoped only — global singleton is Settings
  retired:
    suffixes: [ComputeAgent, MultiplierAgent, GroupService, Agent]
    words: [Compute, Handler, Helper, Util, Utils, Manager, Processor, Agent]
    note: >
      Agent is fully retired — including from infrastructure base class names.
      Exception: agent_id metric label and structlog field preserved for operational compatibility.
```

---

## 4. The Eight Surfaces

One concept name mechanically derives all surface names. No judgment calls, no lookup tables.

### Surface 1 — Python Classes

| Object type | Pattern | Example |
|------------|---------|---------|
| Ring 2 daemon | `PascalCase(concept)` + category suffix | `SignalTracker`, `BarAggregator` |
| Ring 2 daemon (plain role noun) | `PascalCase(concept)` — no suffix | `IntelligencePipeline`, `AlphaSwarm` |
| Ring 1 mathematical object | `PascalCase(concept)` + category suffix | `SkepticEvaluator` |
| Ring 0/1 abstract math type | Category suffix alone | `Evaluator`, `Synthesizer` |
| Ring 0 infrastructure base | `Base` + `PascalCase(role)` | `BaseDaemon`, `BaseWriter` |
| Behavioral mixin | `PascalCase(capability)` + `Mixin` | `IncrementalMixin`, `ConfigConsumerMixin` |
| Enumeration | `PascalCase` singular noun | `MarketRegime`, `SignalStatus`, `AssetClass` |
| Component config | `PascalCase(concept)` + `Config` | `EvaluatorConfig`, `PipelineConfig` |
| Plugin | `PascalCase(concept)` + `Plugin` | `ADXPlugin`, `VWAPPlugin` |
| Protocol | `PascalCase(concept)` + `Protocol` | `AIWorkerProtocol` |
| Result / output model | `PascalCase(concept)` + `Result` | `SkepticResult`, `SignalMetricsResult` |
| Context carrier | `PascalCase(concept)` + `Context` | `SignalContext`, `WorkerContext`, `SMCContext` |
| Repository | `PascalCase(concept)` + `Repository` | `SignalLedgerRepository` |
| Error | `PascalCase(concept)` + `Error` | `ConfigValidationError`, `CircuitOpenError` |

**Mixins:** Provide behavioral capability through methods. No persistent state of their own — if state is needed, the capability belongs in a base class, not a mixin. Same ring as the domain they serve.

**Enumerations:** Members are `UPPER_SNAKE_CASE`. Type name is singular — `MarketRegime` not `MarketRegimes`. Same ring as the domain they describe.

**Component config:** A component gets its own `*Config` only when configuration is meaningfully distinct from global `Settings` and must be passed explicitly (tests, parameterized instantiation, reuse across contexts). Components that read directly from `Settings` at construction do not get a `*Config`.

### Surface 2 — File Names

File location encodes both ring and intelligence tier. File name encodes the concept only. The `_agent` suffix is retired.

| Object type | Pattern | Example |
|------------|---------|---------|
| Ring 2 daemon | `services/<concept>.py` | `services/ic_measure.py` |
| Ring 1 domain | `src/intelligence/<module>/<concept>.py` | `src/intelligence/measure/proposer.py` |
| Ring 0 infrastructure | `src/core/<module>/<concept>.py` | `src/core/agent/base_batch.py` |
| Feature kernel | `src/intelligence/features/kernels/<concept>.py` | `src/intelligence/features/kernels/dividend.py` |

The v2.x rows (Ring 1 AI evaluator under `src/intelligence/ai/`, the I1-I5 plugin directories `i<N>_<tier_name>/`) were removed with the AI stack and the tier layout; neither directory exists.

The tier subdirectory (`i1_indicators`, `i3_structure`, etc.) encodes tier membership. File names do not repeat the tier: `rsi.py` not `i1_rsi.py`.

### Surface 3 — Kafka Topics

| Layer | Pattern | Example |
|-------|---------|---------|
| Topic function | `topic_<concept>()` in `stream_keys.py` | `topic_signal_tracker()` |
| Topic string | `<env>.<domain>[.<sublayer>]` — dots only, never colons | `prod.signals.tracker` |
| Consumer group | `<concept>_consumer` | `signal_tracker_consumer` |

Domain abbreviations permitted in topic strings when universally understood in quantitative finance: `htf`, `stf`, `mtf`.

### Surface 4 — Database Tables and Columns

| Object | Pattern | Example |
|--------|---------|---------|
| Table | `snake_case` stable relation name | `signal_ledger`, `intelligence_features` |
| View | `<source_table>_<qualifier>` | `signal_ledger_full`, `ohlcv_15m` |
| Migration | `NNN_description.sql` | `095_signal_ledger_split.sql` |
| Timestamp column | Always `ts` | `ts` |
| Timeframe column | Always `tf` | `tf` |
| All other columns | Full `snake_case` noun phrase | `exit_reason`, `pnl_r` |

Table naming uses stable relation names, not strictly grammatical pluralization. Event-store and ledger tables (`signal_ledger`, `llm_calls`) follow conventions already established.

### Surface 5 — Variables, Arguments, and Labels

| Surface | Rule | Example |
|---------|------|---------|
| Function arguments | Full descriptive name | `context`, `signal`, `timeframe` |
| Local variables | Full descriptive name | `signal_context`, `audit_result` |
| Structlog field names | Full descriptive name | `daemon_id`, `symbol`, `failure_reason` |
| Metric label: liveness/DLQ/crash | `agent_id` (legacy compatibility) | `agent_id` |
| All other new metric labels | Full descriptive name | `symbol`, `timeframe`, `job` |
| Enum members | `UPPER_SNAKE_CASE` | `REGIME_TRENDING`, `PENDING` |
| Mathematical variables in formulas | Single-letter mathematical convention | `n`, `x`, `y`, `i`, `j`, `t`, `p`, `r` |

### The Mechanical Derivation Table

Given concept `signal_tracker`, the surfaces that are concept-owned (class, file, log, metric prefix,
`daemon_id`, variable name) derive mechanically as shown. `signal_tracker` does not own a dedicated
input topic or table — it consumes shared upstream topics and its output is persisted by a separate
writer into the shared SLA schema, not a `<concept>s` table — so those two rows are marked N/A rather
than showing an invented value; the general derivation pattern (topic string `<env>.<domain>.<concept>`
via `topic_<concept>()`, table `<concept>s`) still applies to concepts that own their own topic/table
(verified 2026-09-04 against the `signal_tracker` and `lifecycle_writer` services, both since deleted):

| Surface | Result |
|---------|--------|
| Daemon class | `SignalTracker` |
| File name | `signal_tracker.py` in `services/` (removed) |
| Systemd unit | the signal tracker compute unit (removed) |
| Topic function | N/A — consumes `topic_market_bars()`, `topic_market_bars_htf()`, `topic_intelligence_i7_signals()`; publishes `topic_lifecycle_transitions()`; DLQ `topic_signal_tracker_dlq()` |
| Topic string | N/A (see above — no single owned topic) |
| DB table | N/A — `LifecycleWriter` persists lifecycle transitions into the shared `signal_events`/`trade_frames`/`trade_executions` SLA schema, not a `signal_trackers` table |
| Log file | `logs/signal_tracker.log` |
| Metric prefix | `signal_tracker_` |
| Structlog `daemon_id` value | `signal_tracker` |
| Variable name | `signal_tracker` |

### Surface 6 — REST API Routes (Ring 3)

FastAPI routers in `src/api/routes/`. Endpoint naming follows REST resource conventions
(Microsoft REST API Guidelines / Google API Design Guide) — the path names a resource, the HTTP
method supplies the verb. This is the same discipline as §1's Whiteboard Test one layer up: a
path is a claim about what resource it addresses, not about the operation performed on it.

| Element | Pattern | Example |
|---------|---------|---------|
| Collection resource path | Plural noun, no verb | `/instruments`, `/signals` |
| Instance resource path | `/<collection>/{<snake_case_id>}` | `/instruments/{symbol}`, `/signals/{signal_id}` |
| Multi-word path segment | `kebab-case` | `/market-data/{symbol}`, `/signals/edge-series` |
| Router file | `src/api/routes/<resource_plural_snake_case>.py`, one `APIRouter()` per file | `signals.py`, `instruments.py` |
| Route handler function | `<crud_verb>_<resource>`: `list_`, `get_`, `create_`, `update_`, `delete_` | `list_instruments`, `get_instrument`, `create_instrument` |
| Query parameter | `snake_case`; `alias=` permitted only for an external-spec-mandated name or a Python-reserved-keyword collision, never as a stylistic choice | `symbol`, `timeframe`; `alias="lastEventId"` (SSE/EventSource spec), `alias="from"` (reserved word) |
| Request/response model | `<Concept>Request` / `<Concept>Response` — mirrors Surface 1's `<Concept>Result` (internal computation output), with `Response` reserved for the wire/API boundary and `Result` for internal computation | `NarrativeResponse` |

**HTTP method → action mapping (no exceptions):** `GET` reads, `POST` creates, `PUT` replaces,
`DELETE` removes. A verb never appears in the path itself — `/instruments`, never
`/getInstruments` or `/instruments/create`.

**Prefix rule:** every router mounts under `/api` (`app.include_router(<router>, prefix="/api",
...)`) with exactly one exception — `health.router` mounts bare at `/health`. Health/liveness
checks are an infrastructure surface polled directly by load balancers and orchestrators, not a
domain resource (see CLAUDE.md: "API health router prefix is `/health` not `/api/health`" — this
section is that rule's canonical home; CLAUDE.md's line is a pointer, not a second source of
truth).

**Current conformance note (2026-08-10):** 1 of 29 route handlers uses a typed `response_model=`
(`NarrativeResponse`); the rest return raw `dict`. The table above is the target convention for
new and touched routes, not a claim about universal current state — it is not a mandate to
retrofit every existing route in one pass.

### Surface 7 — Functions and Methods

PEP 8 / Google Python Style Guide baseline (`snake_case`, verb or verb phrase), sharpened with
this codebase's already-consistent role-prefix vocabulary — the same "name states the role"
discipline as §1's governing tests, applied one level below the class.

| Role | Prefix | Example |
|------|--------|---------|
| Boolean predicate | `is_`, `has_`, `should_` | `is_connected`, `has_alpha`, `should_skip_plugin` |
| Factory / constructor function | `make_` or `create_` — both in live use (`make_worker_pool`, `create_pool`), no repo-wide preference established between them; do not invent a third prefix | `make_signal_id`, `create_pool` |
| Simple accessor (no meaningful computation) | `get_` | `get_active_contracts`, `get_tracer` |
| Derived / computed value (real computation, may be expensive) | `compute_` or `calculate_` | `compute_quality_weight`, `_compute_ic_rolling_metrics` |
| Module-private helper (not part of the module's public API) | leading `_` + full descriptive `snake_case` | `_build_obs_matrix`, `_check_occupation_gate` |
| Public function (importable by other modules) | `snake_case`, no leading underscore | `get_active_contracts`, `format_iso_ts` |
| Test function | `test_<unit_under_test>_<expected_behavior>` — full descriptive phrase, never abbreviated | `test_label_map_assigns_trending_up_to_highest_mean` |

**The `get_`/`compute_` distinction matters and is enforced by the Survival Test:** a `get_`
function's cost and behavior must survive any internal reimplementation unnoticed by the caller —
the same contract as a plain attribute access. A `compute_`/`calculate_` function is allowed to be
expensive, and its name is a signal to the caller not to invoke it in a hot loop. Renaming a
function from `get_` to `compute_` (or back) is a real API contract change, not a style fix.

**Abbreviation floor:** single- or double-letter function names are prohibited outside the
mathematical-variable exception already granted in Surface 5 — a private float/str/int coercion
helper is named `_to_float`/`_to_str`/`_to_int`, never `_f`/`_s`/`_i`. the signals route module (since removed)
now conforms (`_to_float`, `_to_str`, `_to_int`, `_to_timestamp`, verified 2026-09-04) — the
cleanup item this note previously tracked is resolved.

### Surface 8 — Module-Level Constants

PEP 8 baseline (`UPPER_SNAKE_CASE`), split by visibility exactly as Surface 7 splits functions —
the same public/private distinction, not a separate rule.

| Visibility | Pattern | Example |
|-----------|---------|---------|
| Public (imported by other modules) | `UPPER_SNAKE_CASE`, no leading underscore | `REGIME_WRITER_OWNED_COLUMN_NAMES`, `FEATURE_VECTOR_UPSERT_SQL` |
| Private (module-internal only) | `_UPPER_SNAKE_CASE`, leading underscore | `_JOB`, `_DEFAULT_TFS`, `_MIN_OBS_FACTOR_DEFAULT` |
| Enum members | `UPPER_SNAKE_CASE` (Surface 5, unchanged) | `REGIME_TRENDING`, `PENDING` |

**A hardcoded numeric constant on this surface is presumptively an APR violation, not a naming
question.** CLAUDE.md's Adaptive Parameter Registry mandate governs *whether* a threshold,
weight, period, count, or seed may exist as a Python constant at all — this surface only governs
the identifier *if* the constant legitimately belongs here: structural values APR itself exempts
(label strings, job/service identifiers, frozensets of column names, DAG topology, and
statistical-definition numbers under naming-system.md §7's `momentum_z_5` rule). Do not cite this
section to justify a constant that APR migration should have absorbed instead.

---

## 5. Model Identity and Evolution

### Names Encode Role, Not Version

A class name is a claim about mathematical role. When an evaluator's internal model changes but its role is unchanged, the name does not change. `SkepticEvaluator` evaluates from an adversarial skeptic perspective and produces a confidence multiplier — that role is stable across LLM provider changes, prompt rewrites, and algorithmic improvements. Internal evolution is tracked by `prompt_version` and equivalent version attributes.

### The Model Evolution Protocol

| Case | Description | Response |
|------|-------------|----------|
| Implementation changes, role unchanged | Prompt rewrite, provider swap, algorithm improvement | Increment `prompt_version`. Class name unchanged. |
| New mathematical approach to the same role | Different technique, same analytical question | New class starts in shadow mode. Old class runs in parallel. When graduation criteria met, new class promoted, old deprecated then deleted. |
| New mathematical role | Genuinely different evaluation perspective, different output contract | New class with a new name derived from its new role. Old class continues independently. |

**Version numbers in class names are prohibited in all three cases.** `SkepticEvaluatorV2` implies `V1` exists simultaneously — either they serve different roles (give them different names) or one is in shadow mode (use `shadow_only`, not a version suffix).

### Shadow Mode Is Runtime State, Not Mathematical Identity

`shadow_only = True` does not create a different type of evaluator. A `SkepticEvaluator` in shadow mode and one in production are the same mathematical object in different operational states. The graduation system (`shadow_registry`) manages the boundary.

Consequences:
- No shadow-suffixed class names — never `SkepticEvaluatorShadow`
- Promotion requires no renaming — `shadow_only` flips, nothing else changes

### Retirement Protocol

When a class is replaced:
1. Add a deprecation note citing the replacement and target removal date.
2. Run in parallel for one deployment cycle to confirm stability.
3. Delete the class. No zombie classes, no `_deprecated` suffixes.

---

## 6. The Abbreviation Policy

### Tier 1 — Always Permitted

**Quantitative finance:**
`pnl` `pnl_r` `mae` `mfe` `ts` `tf` `vol` `vix` `poc` `vah` `val` `beta` `alpha` `sharpe` `drawdown` `htf` `stf` `mtf` `ohlcv` `vwap` `twap` `macd` `rsi` `ema` `sma` `wma` `atr` `adx` `obv` `cci` `aroon` `sar` `obb` `stoch`

**Statistics and mathematics:**
`std` `corr` `cov` `mse` `rmse` `aic` `bic` `hmm` `ks` `cusum` `pdf` `cdf`

**Mathematical variables in computation:**
`n` `x` `y` `i` `j` `k` `t` `p` `r`

**Computer science:**
`id` `url` `api` `db` `io` `sql` `json` `xml` `http` `https` `tcp` `udp` `uuid` `regex` `sdk` `cli` `sse` `llm` `gpu` `cpu` `otel` `rpc` `jwt` `ssl` `tls` `dns`

### Tier 2 — Specific Surfaces Only

| Code | Permitted where |
|------|----------------|
| `i1`–`i8` | Topic strings, metric labels |
| `smc` | Topic strings, JSONB keys |
| `agent_id` | Metric labels, structlog fields (legacy family only) |

### Tier 3 — Never Permitted

`ctx` → `context` | `cfg` → `config` | `msg` → `message` | `evt` → `event`
`sig` → `signal` | `dep`/`deps` → `dependency`/`dependencies` | `impl` → name by role
`obj` → name by type | `res` → `result` | `req` → `request` | `resp` → `response`
`tmp` → name by what it holds | `err` → `error` | `exc` → `exception`
`fn` → name by role | `num` → `count` or `number` | `idx` → `index`
`buf` → `buffer` | `e` in `except Exception as e` → `error` or `exception`

**`val`:** Tier 3 when meaning "value". Tier 1 when meaning value area low. Enforcement is by code review, not grep.

### The Test

Would a practitioner write this on a whiteboard in a mathematics, finance, or CS seminar and have every peer read it without decoding? If yes — permitted. If no — not permitted.

---

## 7. Gradient Scale Vocabulary

When a column name, APR key, or variable name contains a scale qualifier — a word describing where on a spectrum the value falls — only terms from this table are permitted. Adding a new gradient term requires updating this section first.

### Canonical Terms — Generic Scales

Domain-agnostic scales. Reusable across any future magnitude/speed/rank tiering regardless of what quantity is being tiered — the terms carry no field-specific meaning of their own.

| Scale | Approved terms | Typical use |
|-------|---------------|-------------|
| Speed / horizon (2-level) | `fast`, `slow` | `aroon_fast`, `aroon_slow` |
| Speed / horizon (3-level) | `fast`, `mid`, `slow` | `rsi_fast`, `rsi_mid`, `rsi_slow` |
| Speed / horizon (4-level) | `fast`, `mid`, `slow`, `extended` | IC lookahead horizons (`return_extended`) |
| Magnitude / intensity | `low`, `mid`, `high` | Threshold tiers, confidence bands |
| Rank / quality | `primary`, `secondary` | Signal tiers, confirmation layers |

### Canonical Terms — Domain-Specific Scales

A quantity being tiered may use its own field-standard vocabulary instead of a generic scale when the terms meet the **same bar as Section 6's Abbreviation Policy**: universally recognized, whiteboard-testable finance terminology — not frequency of reuse within this codebase. Repo reuse count is not the test; a term used exactly once still qualifies if it is standard field vocabulary a domain practitioner would recognize unprompted. Each domain-specific scale requires its own row here, added deliberately — never invented ad hoc inside a single plan or module docstring.

| Scale | Approved terms | Typical use | Why domain-specific, not generic |
|-------|---------------|-------------|-----------------------------------|
| Curve shape | `steep`, `flat`, `inverted` | Yield-curve spread tiers (e.g. TLT-SHY z-score) | Standard fixed-income terminology; "high/mid/low curve" is not recognizable without translation |
| Term structure shape | `contango`, `neutral`, `backwardation` | Futures/commodity term-structure tiers | Standard commodities terminology; distinct field convention from curve shape even though both tier the sign of a spread |
| Credit spread state | `tight`, `wide` | Credit spread tiers (e.g. HYG-LQD z-score) | Standard credit terminology ("spreads tightening/widening") |
| Currency strength | `strong`, `weak` | Dollar/currency direction tiers (e.g. UUP z-score) | Standard FX/macro terminology ("strong dollar", "weak dollar") |
| Risk sentiment | `risk_on`, `risk_off` | Cross-asset carry/sentiment tiers | Universal trading-desk terminology; broader than any single asset class |
| Volatility state | `calm`, `elevated`, `turbulent` | Idiosyncratic (per-symbol) HMM volatility tiers (`feature_vectors.regime_volatility`, Phase 172) | Standard vol-desk terminology ("calm markets," "elevated vol," "turbulent conditions"); the field already has established language for this exact tiering rather than a generic magnitude label |

A quantity that is structurally a magnitude tier (a continuous score threshold-bucketed) but has **no established field-specific naming convention** must use the generic Magnitude/Intensity scale (`low`/`mid`/`high`), not an invented term. Domain-specific status is earned by the term already being standard usage in the field — it is not granted because a name "sounds more precise" for the case at hand. When evaluating a candidate domain-specific term, check composition first: if the value already decomposes into an existing generic scale (e.g. direction × `primary`/`secondary` rank), use the composition — do not invent a new word to say what existing approved terms already say together.

### Rule

Only terms from the tables above may appear as scale qualifiers in column names, APR keys, and variable names. Numbers in names are valid **only** when the number defines the statistical concept — `rsi_14` means "14-period RSI"; changing it to 9 or 21 produces a different statistic, not a recalibrated version of the same one <!-- src: src/intelligence/schemas.py rsi_14 field -->. When the number is a tunable calibration parameter, use a gradient term instead: `momentum_z_fast` column + `feature.momentum.window_fast` APR key <!-- src: src/intelligence/features/feature_vector.py momentum_z_fast field; production/migrations/155_foundation_hardening.sql --> — the tunable-calibration side of the `momentum_z_5` → `momentum_z_fast` rename recorded in the historical note below. (The former `return_fast` + `alpha.ic.lookahead.{tf}.fast` exemplar retired with the old IC stack, phase 186 plan 23.) See CLAUDE.md §APR for the full pattern.

**Historical note:** `momentum_z_5` was this section's original immutable-case example. It no longer exists — migration 155 renamed it to `momentum_z_fast` once the "5" was recognized as a tunable calibration window rather than a fixed statistical definition, and it is now backed by `feature.momentum.window_fast` in APR <!-- src: production/migrations/155_foundation_hardening.sql; src/intelligence/schemas.py momentum_z_fast field -->. This is the rule working as intended, not a counterexample to it — but it means `momentum_z_5` can no longer illustrate the immutable side of the contrast, hence the swap to `rsi_14` above.

**Prohibited:** inventing terms outside these tables (`near`, `ultra`, `short`, `long`). `tight`/`wide` are permitted *only* within the Credit spread state domain-specific scale above — never as a generic magnitude qualifier elsewhere (use `low`/`high` for any non-credit magnitude tiering). If a new gradient term is genuinely needed — generic or domain-specific — update this table first; this section is the single source of truth.

---

### 7a. Calendar Primitive Naming

Calendar primitives (glossary: `calendar primitive`) use a fixed form vocabulary - one of four shapes, no exceptions:

| Form | Convention | Example |
|------|-----------|---------|
| Cyclical coordinate | `<cycle>_sin` + `<cycle>_cos`, always shipped as a pair | `quarter_cycle_sin`, `quarter_cycle_cos` |
| Linear position | `<cycle>_position`, bounded [0, 1] | `month_position`, `quarter_position` |
| Session membership | `in_<session>` | `in_ny_session`, `in_overlap` |
| Event flag | `<event>_flag`, permitted at `composition='interaction'` only, never `base` | `opex_flag`, `quad_witching_flag` |

The cycle name states the period in words, never numbers (`quarter_cycle`, not `cycle_63`), the same number-free rule Section 7 applies to gradient columns. Event flags are prohibited at tier 0 by the calendar-primitive doctrine (`docs/research/signal-temporal-atomic-primitives.md`): coordinates span cycles, flags select points, and point selection is a hypothesis that must be declared at tier 1.

---

## 8. The Ring 0 Portability Contract

### What Ring 0 Exports

```
src/core/
  agent/
    BaseDaemon             daemon lifecycle, Kafka, systemd, OTel, watchdog
    BaseWriter             writer pattern: DLQ, batch, parse contract
    BaseProvider           ingestion pattern: reconnect, gap detection
  ai/
    BaseAIWorker           LLM generation, audit trail, typed output
    BaseGroupCoordinator   group coordinator for parallel evaluator dispatch
    AgentDependencies      typed DI container for AI agent construction
    WorkerContext          frozen execution context for one evaluator run
    LLMAdapter             Pydantic AI Model protocol bridge
    AIWorkerProtocol       protocol interface for AI workers
    Evaluator              abstract: evaluate → scored judgment
    Synthesizer            abstract: synthesize → qualitative output

src/observability/         OTel, metrics, spans, circuit breaker
src/persistence/           generic repository pattern, connection pool
src/monitoring/            CUSUM, KS drift — statistical monitors
```

**`BaseAIWorker` is interim.** Ring 1 mathematical objects (`SkepticEvaluator`, `CorrelationAnalyzer`) currently inherit from a daemon base. Separating the evaluator class hierarchy from the daemon hierarchy is Phase 2 architectural work — required before the evaluator pattern is reused in a new project.

### Domain Objects That Belong in Ring 1

| Object | Correct location | Reason |
|--------|-----------------|--------|
| `SignalContext` | Ring 1 (`src/intelligence/`); the class and its module were deleted with the v2.x AI stack | Trading intelligence state fails the portability test, so it belonged in Ring 1, not Ring 0. Renamed from `AIContext` (2026-09-04); no code remains. |
| `SignalContextCache` | Ring 1 (`src/intelligence/`); deleted with the v2.x AI stack | Domain cache tied to intelligence tiers. Renamed from `AIContextCache`. |

### Boundary Enforcement

Ring 0 has zero dependencies on outer rings. Any file in `src/core/` importing from `src/intelligence/`, `src/config/`, `src/providers/`, `src/self_healing/`, or `services/` is a boundary violation caught in CI.

---

## 9. CI Enforcement

The taxonomy is only durable if violations fail the build.

**Implementation:** The grep checks below are advisory pre-checks. For durable enforcement, implement an AST-based Python linter using the `ast` module for class name checks and an import graph checker for boundary violations. Extract the taxonomy YAML block in Section 3 into a standalone `taxonomy.yaml` as the single source of truth for both.

### Check 1 — Retired Mechanism Words

```bash
grep -rn "class.*ComputeAgent\b\|class.*\bManager\b\|class.*\bHelper\b\|class.*Utils\b\|class.*\bHandler\b\|class.*\bProcessor\b\|class.*\bAgent\b" \
  src/ services/ --include="*.py"
```

Exceptions: `Handler` in `src/api/` (HTTP handlers). `Manager` for genuine resource managers — requires explicit taxonomy note. Test files excluded.

### Check 2 — Banned Code Abbreviations

```bash
grep -rn "\bctx\b\|\bcfg\b\|\bmsg\b\|\bevt\b\|\bdeps\b\|\btmp\b\|\berr\b\|\bexc\b\|\bres\b\|\bsig\b\|\breq\b\|\bresp\b\|\bidx\b\|\bbuf\b\|\bfn\b\|\bobj\b\|\bnum\b" \
  src/ services/ --include="*.py" | grep -v "test_\|#\|\".*\"\|'.*'"
```

Not applied to single-letter mathematical variables. `val` ambiguity requires human review.

### Check 3 — Ring 0 Boundary Violation

```bash
grep -rn "from src\.intelligence\|from src\.config\|from src\.providers\|from src\.self_healing\|from services" \
  src/core/ src/observability/ src/persistence/ src/monitoring/ --include="*.py"
```

### Check 4 — Taxonomy Coverage for New Classes

Every new class in `services/` or `src/intelligence/ai/` must end with a suffix from `runtime_processes.suffixes` or `mathematical_objects.suffixes`, or be listed in `runtime_processes.plain_role_nouns`. Implemented as a pre-commit Python script.

### Check 5 — Segment Count (Advisory)

```python
import re
def segment_count(name): return len(re.findall(r'[A-Z][a-z0-9]+', name))
# flag if segment_count(class_name) >= 4
```

Four or more segments is a strong signal the concept hasn't been named precisely or the object has too many responsibilities.

---

## 10. Stable Conventions

These do not change as part of any rename or refactor:

- **Kafka topic strings** — current pattern is correct
- **DB table names** — `signal_ledger`, `intelligence_features`, `llm_calls` stay
- **DB column quant codes** — `ts`, `tf`, `pnl_r`, `mae`, `mfe` stay
- **Plugin naming** — `PascalCasePlugin` stays
- **Intelligence tier codes** — `i1`–`i8` stay in topic strings, metric labels, and directory names; not permitted as DB column names
- **Ring 0/1 `Base*` prefix** — `BaseDaemon`, `BaseWriter`, `BaseProvider`, `BaseAIWorker`, `BaseGroupCoordinator` keep `Base*`
- **`agent_id` metric label and structlog field** — stays for operational compatibility
- **Systemd unit names** — updated mechanically when class/file names change, never independently

---

## 11. Operational Files — Surface 9

These are the non-code file categories that appear at the project root and in supporting directories. Each has a single canonical location and a deletion rule.

### The Renaissance Deletion Principle

> **A file with no permanent operational use is deleted the day its job is complete. Git history is the archive. There are no archive folders.**

An `archive/` subdirectory signals uncertainty about whether work is truly finished. That uncertainty is noise. Delete the file; the commit that removed it records what it was and why.

### Migration Files

| Location | Rule |
|----------|------|
| `production/migrations/<NNN>_<description>.sql` | Canonical home for all migrations. Numbered sequentially. Applied once; never modified after apply. |

A Phase 104 attempt to consolidate onto a separate `db/migrations/` directory was never completed — `production/migrations/` kept receiving new files the entire time and remains the sole actively-applied directory. The abandoned `db/migrations/` directory was removed 2026-07-12 (todo 095); its two genuinely-applied files were renumbered into `production/migrations/` (227, 228), and its stale pre-092 baseline snapshot was deleted since `production/migrations/` already independently carries that history.

**Naming:** `NNN_description.sql` where `NNN` is globally unique. Duplicate numbers are a violation — they are the artifact of parallel development without coordination and must be resolved.

### Operational Tools — `tools/`

Permanent utilities used on a recurring basis to operate, validate, or analyze the live system.

| Pattern | Example | Rule |
|---------|---------|------|
| `<concept>_<verb>.py` | `validate_skeptic.py` | Validates a live component against a baseline |
| `<concept>_<noun>.py` | `feature_selection.py` | Applies a quantitative decision rule |
| `backtest_<concept>.py` | `backtest_i6_plugin.py` | Replays historical data against a plugin |
| `check_<concept>.py` | `check_duplicate_tests.py` | Diagnostic or integrity check |
| `compute_<concept>.py` | `compute_skeptic_baseline.py` | Computes a baseline or reference value |
| `scan_<concept>.py` | `scan_binary_patterns.py` | Pattern sweep across data or code |

A tool belongs in `tools/` only if it will be run again. If it answers a one-time question, it is deleted after use — not committed. If it was already committed, delete it in the next cleanup pass.

`tools/` has no subdirectories. A `tools/backtest/` or `tools/archive/` is a signal that the directory is being used as a graveyard.

### Operational Scripts — `scripts/`

Long-running or periodic operational scripts that are part of the deployed system — backfills, replays, batch jobs. These are not tools; they are part of the production workflow.

| Pattern | Example |
|---------|---------|
| `<verb>_<concept>.py` | `run_historical_pipeline.py`, `lifecycle_replay.py` |
| `<concept>_<verb>.sh` | `db_setup.sh`, `ensure_topics.sh` |

Subdirectories add their own prefix on top of the pattern (`scripts/infrastructure/kafka/infrastructure_enforce_topic_retention.py`, `scripts/ops/alpha/ops_canary_integrity_assert.py`) — the directory name, not the filename, carries the layer.

One-off scripts used during a phase (data migrations, schema repairs, investigation queries) are deleted when the phase closes. They are not committed unless they are part of a repeatable production operation. If already committed and the job is done, delete on next cleanup pass.

`scripts/infrastructure/archive/` is prohibited. Delete, don't archive.

### Schema Reference Files — `production/schemas/`

Monolithic schema snapshots (`create_schema.sql`, `signal_ledger_migration.sql`) are an anti-pattern once a migration sequence exists. The migrations ARE the schema. A snapshot that is not continuously maintained diverges from reality and becomes noise.

**Rule:** No schema snapshot files. The current schema is reconstructed by applying all migrations in sequence. If a snapshot is needed for onboarding, generate it from the live database — do not commit a hand-maintained copy.

### Systemd Unit Files — `production/systemd/`

Every `.service` and `.timer` file in `production/systemd/` corresponds to a deployed or deployment-ready service. A unit file for a service that has been permanently abandoned is deleted immediately — not commented out, not renamed with `.disabled`.

A unit file for a service that is implemented but not yet installed is legitimate — it is the deployment artifact waiting for the install step. The distinction: **planned vs abandoned**. Planned services have a live Python implementation in `services/`. Abandoned services have neither a live implementation nor a phase that will deploy them.

---

*When the taxonomy grows, update Section 3 and the YAML block. When a new surface is added, update Section 4. The spec grows; the principle does not.*

# IndicAgent

A quantitative market research platform built to one standard: nothing is believed until it is measured. A person proposes what to measure, the data decides what predicts, and every result, including every refusal, is kept so the next proposal starts better.

It is a research system first. Trading is one possible output of it, and the larger aim is an intelligence layer that improves its own machinery: the measurements it takes, how often and over what windows, and how the results are combined.

The discipline is borrowed on purpose from two places. From Renaissance Technologies and Jim Simons, proof before belief: intuition proposes and measurement decides. From Elon Musk's five-step process, question first, delete second, simplify third, and only then speed up and automate.

## Cloud native, AI native, API first

- **API first.** Everything the platform knows is served over a FastAPI service: REST for queries, and Server-Sent Events for live streams. Market data, health, drift, validation and the controlled vocabulary each have their own routes, configuration has its own HTTP API, and a Next.js dashboard is just another client. Nothing is reachable only from inside a script.
- **Cloud native, self-hosted.** It is built the way cloud systems are: containerized infrastructure, a durable and replayable event bus (Redpanda, Kafka-compatible) so any service can fail and resume from its offset, a dependency graph that orders restarts, health checks and watchdogs on every service, scaling driven by measured consumer lag, and full observability (OpenTelemetry, Prometheus, Grafana, Loki, Tempo, Alertmanager). It runs on one self-hosted server today and moves to a cloud without a redesign.
- **AI native.** It is designed, built, reviewed and operated with AI agents working under the same rules as the code: planning and execution workflows, independent cross-model reviews before a design is adopted, and documentation written to be read by agents as well as people. The research direction is agentic too (see Where it is going), inside the same evidence gates.

---

## Where it stands

Stated plainly, because the rigor below only means something if it is applied to this project's own claims. Figures are as of 2026-12-12 (the instrument counts 2026-12-03) and come from the database and `.planning/STATE.md`.

- **Feature-level evidence is real; a tradeable construction is not yet proven.** Individual measurements show statistically real, replicated predictive power. No book has yet passed confirmation net of trading costs, and none trades capital.
- **The platform is mid-rebuild.** Milestone v3.5 (Unified Research Pipeline) replaces the earlier ensemble chain with one pipeline from raw data to a frozen book.
- **The data layer is large.** The database holds 35,388 US-listed instruments, active or gone (35,366 equities), as of 2026-12-03. The Massive archive of day and minute bars from 2003-09-10 is loaded raw and is canonical to 2026-11-16, then Alpaca carries the forward tail nightly; IBKR is removed. A point-in-time liquidity rule, applied each month-end, admits 12,857 of those securities as research members, survivorship-free.
- **The registry governs 326 features** (288 active, 18 candidate, 20 deprecated as of 2026-12-12), each with a recorded lifecycle.

Current status: [`.planning/STATE.md`](.planning/STATE.md). Frozen research verdicts to 2026-10-28: [`docs/research/construction-verdict-ledger.md`](docs/research/construction-verdict-ledger.md); later attempts are in `research_run`.

---

## The north star

Twenty-two truths in four groups. Full text, with where each one is enforced in the code: [`docs/foundation/north-star-truths.md`](docs/foundation/north-star-truths.md).

**What counts as true**

1. Proof before belief. Intuition proposes; measurement decides.
2. The default is no edge. Every positive result carries the burden of proof.
3. Judge only what could have been traded: prices someone could actually have had, after cost.
4. Only what was knowable at the time enters a test. Nothing borrows from the future.
5. Unseen data is spent once. Searching is a screen; confirmation happens once, on data nobody has searched.
6. Every look is counted. Each pass over the data spends some credibility.
7. Tests that cannot answer the question are not run.
8. Measure outcomes, not activity.

**Where edge comes from**

9. Edge is discovered, not designed. If the answer to "who decides what matters here?" is the researcher, the design is wrong.
10. Many small edges, combined. No single measurement is the insight.
11. Every edge has a counterparty: name who is on the other side, and why they are wrong.
12. The market is taken out. A result is what is left once the tide is removed.
13. Stability counts as much as size.
14. Condition on context; never discard it.

**How the practice runs**

15. Influence is earned and can be lost, with hysteresis: recovery needs new proof.
16. What was turned down is data. Refusals are kept, and failures are studied.
17. Nothing is overwritten, and every result can be reproduced.
18. Every source clears the same bar. A new kind of data gets no exemption.
19. The vocabulary is the model. A term has one meaning.
20. Question first, delete second, simplify third. Speed and automation come last.

**How risk is held** (designed; the risk layer is not built yet)

21. Risk sits above the forecast. Limits can halt the book, and nothing in the research can override them.
22. No single bet matters. Many small positions, sized from the cautious end of the evidence.

---

## The pipeline

```
ingest -> feature -> measure -> research -> frozen book -> forward run -> capital
```

| Stage | What it does |
|---|---|
| **Ingest** | Bars from the Massive flat-file archive (day and minute aggregates, 2003-09-10 to 2026-11-16) and Alpaca (nightly), written through one ingress contract. Every vendor row is kept under its supplier's label; missing data stays missing. |
| **Feature** | Measurements computed on every bar, unconditionally, with no directional opinion. Point in time: universe, classification, tags and parameters as of the bar. |
| **Measure** | Information coefficient of every feature against executable forward returns (open to open), per symbol and pooled, conditioned on regime, on non-overlapping windows. |
| **Research** | Panel, residualized target, pre-registered families, mechanical guards, a walk-forward combiner that sets member weights, a construction rule, and a book test. Every run is recorded in `research_run`. |
| **Frozen book** | A book's members, combiner, construction rule and horizon rule are frozen with a spec hash in the registry. Any change makes a new book version. |
| **Forward run** | Frozen books run forward in sealed shadow on data nobody has searched (phase 188, designed). |
| **Capital** | Sized net of costs from the low end of the evidence, after confirmation (designed). |

Design of record: [`docs/plans/2026-09-26-unified-research-to-production-design.md`](docs/plans/2026-09-26-unified-research-to-production-design.md).

---

## How an idea is tested

The pipeline above is how data moves. This is how a belief has to move before money follows it.

```
idea -> written down -> looks declared -> counted run -> StepM over every look -> book, frozen -> forward span, once -> capital
```

| Step | What happens | Why it exists |
|---|---|---|
| **Written down** | An idea is captured ([planning flow](.planning/PLANNING-SYSTEM.md)). Before it reads real data it is pre-registered: a family with its mechanism, counterparty and falsification condition, or a ledger entry for a sweep. | A rule chosen after seeing the result fits that result. |
| **Looks declared** | What will be measured is stated before the run. For a sweep the number of looks goes in the [ledger](docs/plans/methodology-change-ledger.md), and the recorder refuses a batch that differs. | The number of tries is the price of the search, so it cannot be settled afterwards. |
| **Counted run** | Every run that yields a number a person can see is recorded with its full series. A book test too weak to answer its question is refused before it reads real data. | An unrecorded look cannot be priced, and a weak null reads like evidence of no edge. |
| **StepM over every look** | Romano-Wolf StepM judges everything tried on the searched data together. | Try enough things and some look good by chance, so the best of many is judged against all of them. |
| **Book, frozen** | A book is built from what survived and from pre-registered families, and each construction is another counted attempt. It is frozen with a spec hash, and only a book with positive net expectation goes on to confirmation. | What trades is exactly what was tested, and an edge that loses to costs is not promoted. |
| **Forward span, once** | One confirmation on data nobody looked at while shaping the book. | A search cannot confirm what it found, and people adapt their next try to the last one. |
| **Capital** | Starts small, sized from the low end of the evidence, and scales on realized net results. | An estimate is not a fact. |

**Single features and books.** The unit that earns capital is a book, never a lone feature or idea. A sweep of single features is still part of the test: each feature and horizon is recorded as a long and a mirrored short look, in the same selection universe as every book (E21). A selected cell is a candidate member, not a result. A book built from it is a further attempt, so both the choice of the feature and the construction around it are charged. The first counted answer is a sweep of this kind on daily bars; its state is in [`.planning/STATE.md`](.planning/STATE.md).

Costs never enter a test statistic, so a real edge is not rejected early; they decide promotion. The freeze, sealed shadow, forward run and capital steps are designed and not built.

The rules of record are the [evidence framework](docs/plans/2026-09-24-evidence-framework.md) and [section 7 of the unified design](docs/plans/2026-09-26-unified-research-to-production-design.md). Mechanics: [look counting](docs/foundation/look-counting.md) and the [counted-answer runbook](docs/foundation/counted-answer-runbook.md).

---

## The research program

Twelve families of ideas are designed or under study, each with a stated mechanism, a named counterparty and a falsification condition. They include same-time-of-day periodicity, overnight versus intraday returns, short-term reversal, residual and industry momentum, fund-to-constituent and cross-asset lead-lag, period-end marking, window dressing and tax-loss flows, options expiry, index reconstitution, price anchoring, volume and order flow, and a governed generative grammar over price and volume primitives.

Many earlier ideas have been retired, and the reasons are kept: look-ahead found in a join, a real signal that did not survive cost, a market tilt mistaken for skill, a result that held only on the data it was fitted to, and a data fault that made a model look stronger than it was. The first family studied shows how the bar works: its timing effect is statistically strong, but the edge sits at the opening and closing auction prints and no variant tried is net positive at measured spreads, so its book was refused. The scorecard and the frozen verdicts to 2026-10-28 are in the [research ledger](docs/research/construction-verdict-ledger.md) and the [edge source thesis](docs/research/data-edge-source-thesis.md).

---

## Where it is going

The aim is for agentic workflows to drive the research inside the same gates as everything else: a population of candidate ideas generated, tested on data it has not seen, and selected with no person in the loop. The narrow first step, evolving the parameters in the Adaptive Parameter Registry, is designed in [`docs/ideas/eai-apr-parameter-evolution.md`](docs/ideas/eai-apr-parameter-evolution.md); the original design is archived in [`docs/research/archive/ai-03-evolvable-ai-agents.md`](docs/research/archive/ai-03-evolvable-ai-agents.md). None of it is built yet.

Further information domains are designed to clear the same measurement before they matter: institutional flow and positioning, derivatives, news and narrative, and fundamentals.

---

## Keeping a growing system legible

- **Naming with a falsifiable test.** A name is right if an expert who has never seen the code can predict the object's role from it. One concept name derives every layer's label. [`naming-system.md`](docs/foundation/naming-system.md)
- **One definition per term.** When code and the glossary disagree, the glossary wins. [`glossary.md`](docs/foundation/glossary.md)
- **One lifecycle for every governed concept.** The Unified Concept Registry runs `candidate -> shadow_only -> active -> deprecated`, and only its service flips a status. [`unified-concept-registry.md`](docs/foundation/unified-concept-registry.md)
- **No hard-coded numbers.** Every tunable value is a versioned row in the Adaptive Parameter Registry, with who changed it and why. [`adaptive-parameter-registry.md`](docs/foundation/adaptive-parameter-registry.md)
- **Research invariants enforced in code:** temporal integrity, determinism (bit-exact reproduction), single writer per table, no filled data, point-in-time reads, lineage, and asset-agnostic computation.

---

## The stack

Python (async), PostgreSQL with TimescaleDB, and Redpanda as a durable, replayable event bus. Services run under systemd with dependency order derived from a declared DAG. Observability through OpenTelemetry, Prometheus and Grafana. Market data from Massive (archive) and Alpaca. Every tunable value lives in the Adaptive Parameter Registry, not in code.

---

## The first generation: built, now archived

The first generation, a real-time pipeline of hand-designed setups scored by an agent council, ran in early 2026 and was archived in October 2026 (phase 185, plan 45) when the work moved to measurement-first discovery. The engineering held up; the method did not, because setup rules written by people can only find edges someone already believes in. Code and design documents are in the pre-removal tree, commit `12518ef9d`.

---

## Documentation

Docs in `docs/foundation/` carry a verification contract: a document marked `Status: current` has had its claims traced to code, tables or live state as of its date.

| Document | Covers |
|---|---|
| [North star truths](docs/foundation/north-star-truths.md) | The twenty-two truths and where each is enforced |
| [Principles](docs/foundation/principles.md) | The detailed principles, design frame and decision heuristics |
| [Look counting](docs/foundation/look-counting.md) | What a look is and how the count is declared and checked |
| [Evidence framework](docs/plans/2026-09-24-evidence-framework.md) | Book-level tests, every look counted, one confirmation on unsearched data |
| [Unified design](docs/plans/2026-09-26-unified-research-to-production-design.md) | The one pipeline from data to capital |
| [Research ledger](docs/research/construction-verdict-ledger.md) | Frozen verdicts to 2026-10-28; later attempts are in `research_run` |
| [Edge source thesis](docs/research/data-edge-source-thesis.md) | Who is on the other side of each proposed edge |
| [Naming system](docs/foundation/naming-system.md) and [glossary](docs/foundation/glossary.md) | The controlled vocabulary |
| [Five-step process](docs/foundation/musk-5-step-process.md) | Question, delete, simplify, accelerate, automate |
| [Rigor playbook](docs/renaissance-rigor-playbook/README.md) | A portable version of these standards for other projects |

For AI assistants: [CLAUDE.md](CLAUDE.md) holds architecture, commands and conventions.

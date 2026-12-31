# IndicAgent

A quantitative market research platform built to one standard: nothing is believed until it is measured. A person proposes what to measure, the data decides what predicts, and every result, including every refusal, is kept so the next proposal starts better.

It is a research system first. Trading is one possible output of it, and the larger aim is an intelligence layer that improves its own machinery: the measurements it takes, how often and over what windows, and how the results are combined.

The discipline is borrowed on purpose from two places. From Renaissance Technologies and Jim Simons, proof before belief: intuition proposes and measurement decides. From Elon Musk's five-step process, question first, delete second, simplify third, and only then speed up and automate.

## Cloud native, AI native, API first

- **API first.** Everything the platform knows is served over a FastAPI service: read-only REST for queries. Market data, health, drift, validation and the controlled vocabulary each have their own routes, configuration has its own HTTP API, and a Next.js dashboard is just another client. Nothing is reachable only from inside a script.
- **Cloud native, self-hosted.** It is built the way cloud systems are: containerized infrastructure, a durable and replayable event bus (Redpanda, Kafka-compatible) so any service can fail and resume from its offset, a dependency graph that orders restarts, health checks and watchdogs on every service, scaling driven by measured consumer lag, and full observability (OpenTelemetry, Prometheus, Grafana, Loki, Tempo, Alertmanager). It runs on one self-hosted server today and moves to a cloud without a redesign.
- **AI native.** It is designed, built, reviewed and operated with AI agents working under the same rules as the code: planning and execution workflows, independent cross-model reviews before a design is adopted, and documentation written to be read by agents as well as people. The research direction is agentic too (see Where it is going), inside the same evidence gates.

---

## Where it stands

Stated plainly, because the rigor below only means something if it is applied to this project's own claims.

- **No edge is established yet, and nothing trades capital.** The first counted screen of single daily features is recorded; what it selected are candidates, not results. No book has passed confirmation.
- **The first complete book is in the checks that come before its one counted test.**
- **The data layer is large.** Day and minute bars for active and delisted US-listed securities from September 2003, with new days captured nightly, and a rule applied each month-end that decides which securities belong to the research universe.
- **The steps after a counted book test are designed, not built:** the frozen book's forward run, risk limits and capital.

The dated picture with its numbers and known limits is [how the system works](docs/foundation/how-the-system-works.md). Day to day: [`.planning/STATE.md`](.planning/STATE.md).

---

## The north star

Twenty-two truths in four groups: what counts as true, where edge comes from, how the practice runs, and how risk is held. Six lead:

- Proof before belief. Intuition proposes; measurement decides.
- The default is no edge. Every positive result carries the burden of proof.
- Unseen data is spent once. Searching is a screen; confirmation happens once, on data nobody has searched.
- Many small edges, combined. No single measurement is the insight.
- Every edge has a counterparty: name who is on the other side, and why they are wrong.
- Influence is earned and can be lost.

All of them, with where each one is enforced: [`docs/foundation/north-star-truths.md`](docs/foundation/north-star-truths.md).

---

## How it works

```
ingest -> feature -> measure -> research -> frozen book -> forward run -> capital
```

Data moves one way through that pipeline, and a belief has to move through a stricter one before money follows it: written down, checked on made-up returns, run once and counted, judged against every counted try, frozen, and confirmed once on data nobody has searched. The last three stages of the pipeline are designed and not built.

[How the system works](docs/foundation/how-the-system-works.md) explains both, with the reasons, a worked example and the known limits. For contributors: the [system overview](docs/foundation/system-overview.md) maps the code and names the owner of each fact, and the [unified design](docs/plans/2026-09-26-unified-research-to-production-design.md) is the design of record.

---

## The research program

Twelve families of ideas are designed or under study, each with a stated mechanism, a named counterparty and a falsification condition. They include same-time-of-day periodicity, overnight versus intraday returns, short-term reversal, residual and industry momentum, fund-to-constituent and cross-asset lead-lag, period-end marking, window dressing and tax-loss flows, options expiry, index reconstitution, price anchoring, volume and order flow, and a governed generative grammar over price and volume primitives.

Many earlier ideas have been retired, and the reasons are kept: look-ahead found in a join, a real signal that did not survive cost, a market tilt mistaken for skill, a result that held only on the data it was fitted to, and a data fault that made a model look stronger than it was. The first family studied shows how the bar works: its timing effect is statistically strong, but the edge sits at the opening and closing auction prints and no variant tried is net positive at measured spreads, so its book was refused. The scorecard and the frozen verdicts to 2026-10-28 are in the [research ledger](docs/research/construction-verdict-ledger.md) and the [edge source thesis](docs/research/data-edge-source-thesis.md).

---

## Where it is going

The aim is for agentic workflows to drive the research inside the same gates as everything else: a population of candidate ideas generated, tested on data it has not seen, and selected with no person in the loop. The narrow first step, evolving the parameters in the Adaptive Parameter Registry, is outlined in [`docs/ideas/platform-blueprint.md`](docs/ideas/platform-blueprint.md) (section 14). None of it is built yet.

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
| [How the system works](docs/foundation/how-the-system-works.md) | The architecture, the process and their reasons, for a reader who has not seen the code |
| [North star truths](docs/foundation/north-star-truths.md) | The twenty-two truths and where each is enforced |
| [Principles](docs/foundation/principles.md) | The detailed principles, design frame and decision heuristics |
| [Look counting](docs/foundation/look-counting.md) | What a look is and how the count is declared and checked |
| [Evidence framework](docs/plans/2026-09-24-evidence-framework.md) | Book-level tests, every look counted, one confirmation on unsearched data |
| [Unified design](docs/plans/2026-09-26-unified-research-to-production-design.md) | The one pipeline from data to capital |
| [Research ledger](docs/research/construction-verdict-ledger.md) | Frozen verdicts to 2026-10-28; later attempts are in `research_run` |
| [Edge source thesis](docs/research/data-edge-source-thesis.md) | Who is on the other side of each proposed edge |
| [Naming system](docs/foundation/naming-system.md) and [glossary](docs/foundation/glossary.md) | The controlled vocabulary |
| [Five-step process](docs/foundation/musk-5-step-process.md) | Question, delete, simplify, accelerate, automate |

For AI assistants: [CLAUDE.md](CLAUDE.md) holds architecture, commands and conventions.

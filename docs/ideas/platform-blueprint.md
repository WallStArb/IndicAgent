# Platform blueprint: from idea to trade and back

Status: Idea. Unreviewed first draft, 2026-12-23. Nothing here is adopted, scheduled or built unless the "Today" column says so. It extends the adopted unified design (`docs/plans/2026-09-26-unified-research-to-production-design.md`), which wins on conflict. Component designs iterate against this document; revise it, never add a parallel one.

Owner direction, 2026-12-23: an end-to-end design with a concrete blueprint first, then component designs refined against it; a unified data bus; API first; AI native; headless; end-to-end agentic.

## 1. Summary

An idea is written down as an exact recipe, tested and counted by the research machine, and, if it survives, frozen as a book. A frozen book runs forward unchanged and publishes the positions it wants. Portfolio, risk and order services act on those positions. Results flow back as evidence, which decides whether the book stays, changes or retires.

Every service is headless: it is used through typed events and APIs, and any screen is one more client. Agents do the legwork (find ideas, write specs, run tests, explain results, raise problems). Scoring, counting, limits and order checks are fixed code that agents call and cannot change (lead recommendation).

```mermaid
flowchart LR
    I[idea] --> S[spec and recipe]
    S --> T[counted tests and selection]
    T -.-> B[frozen book]
    B -.-> F[forward runner]
    F -.-> P[portfolio]
    P -.-> R[risk]
    R -.-> O[orders]
    O -.-> K[(broker)]
    K -.-> E[fills and performance]
    E -.-> D{keep, change, retire}
    D -.-> I
```

Solid arrows exist today. Dashed arrows are design only.

## Scope: a front-to-back investment platform

Owner 2026-12-23: data, ideation, trading, portfolio, risk, compliance and the like, comparable to Charles River IMS (portfolio management, order and execution management, compliance, risk) but more sophisticated. The difference intended here: it starts before the portfolio, at data and ideas; every position traces to counted evidence; and agents work it through the same contracts as services.

| Domain | Covered by (section 3) |
|---|---|
| data and security master | ingest; instrument registries |
| ideation and research | feature and measure, research |
| portfolio management | forward, cost model, portfolio |
| compliance | compliance |
| risk | risk |
| order and execution management | orders |
| post-trade: reconciliation, performance, attribution | orders, evaluation |
| books of record: positions, cash, corporate actions, tax lots | accounting (proposed) |

## 2. Principles

1. One-way flow. Data moves from research toward trading; evidence returns as new records, never as edits to old ones.
2. One owner and one writer per record. Compute never persists its own output.
3. Contracts before services. A service is split out when it has a real consumer or its own failure or scaling needs.
4. The database is the record. The bus carries events. A cache holds state that can be rebuilt.
5. One implementation of each calculation. Forward positions come from the code that was tested; no consumer re-implements a recipe.
6. Every order traces to a book, a recipe version, its test runs and its data.
7. Missing or stale input stops new risk. It never reuses the last value silently.

## 3. Services

"Today" means code that runs now. "Owns" names the record; per DAG invariant 3 a separate writer persists it, and compute never writes its own output. Names marked (proposed) are not in the glossary yet.

| Service | Job | Owns (sole writer) | In | Out | Today |
|---|---|---|---|---|---|
| ingest | Vendor data to canonical bars | raw and canonical bars | vendors | bars | built, nightly batch |
| feature and measure | Features, regimes, IC | feature and IC tables | bars | features | built |
| research | Specs, tests, selection | attempts and recipes (S6 ledger), registry | features, ideas | frozen book | built to selection; no book frozen |
| forward (`BookTracker`, `BookPositionWriter`) | Run frozen books | `book_position` | frozen book, data | positions wanted | designed, phase 188 |
| cost model | Price spread, fees, impact, borrow | cost estimates | market data, fills | cost inputs | designed (todo 437) |
| portfolio (proposed) | Capital per book, netting, target holdings | allocations, targets | positions, limits | target holdings | 2026 idea (PrimeAgent); not designed |
| risk (proposed) | Limits, halts, pre-trade check | limits, breaches, halts | targets, fills | approve, block, halt, reduce | idea (AegisAgent); not designed |
| compliance (proposed) | Rules before and after a trade; restricted list; audit trail | rules, rule results, audit log | targets, orders, fills | pass, block, breach | not designed |
| accounting (proposed) | Positions, cash, lots, corporate actions, profit and loss | books of record | fills, broker statements, dividends | positions, cash, P&L | not designed; dividend data exists |
| orders (proposed) | Orders, broker adapter, reconciliation | orders, fills | approved targets | fills | idea (TradeAgent); not designed |
| evaluation (proposed) | Realized against expected, decay alarms | performance records | fills, positions, book card | alarms | designed in part (design 8, 13) |

Failure behaviour: a service that cannot read a required input produces nothing and raises an alarm. Orders does not send without a risk approval and a compliance pass.

Compliance and risk are separate: risk limits say how much can be lost, compliance rules say what is allowed at all (restricted names, short locate, account margin and day-trading rules, wash sales, broker terms). Both must pass before an order is sent, both are fixed code with owner-changed rules, and every check, pass or fail, is written to an append-only audit log. For one person trading their own money the rule set is small; the service is shaped so it can grow.

### Live data

Owner 2026-12-23: live data streams will be reintroduced. Today data is a nightly batch and the old streaming path is deleted (`docs/plans/archive/2026-12-13-streaming-path.md`). The live path is a new one, design only until a consumer needs it: intraday books, fill quality and intraday risk limits are the likely first.

- Feed handlers (proposed), one thin adapter per vendor on a shared base that holds reconnect backoff, gap fill and health metrics.
- One writer publishes live bars to the bar topic (DAG invariant 1). No consumer reads a raw vendor stream.
- Fail over to another feed after a stated number of silent bars, switch back, and record both events. Detect gaps against the market calendar and request the missing bars again.
- A live bar is what was known then; the canonical bar after the nightly load is the record. Differences are measured, not overwritten.
- Replaying history through the live path must give the same values as research, checked as a test. Placeholder bars are never replayed as trades.
- Keep failed messages queryable and do not deduplicate them. Self-healing acts only on a measured prior state, repeats safely and is rate limited from a durable ledger.
- A book trades on live data only if it was tested on data with the same timing. A daily book does not become intraday because a feed exists.
- A stale or gapped feed stops new risk for the books that depend on it.

### Data plumbing

Owner 2026-12-23: "normalization reconciliation etc". Most of this runs today for bars; the owner file per fact is `docs/foundation/canonical-truth-registry.md`.

| Concern | Today | Still design |
|---|---|---|
| raw capture and normalization | every vendor answer stored whole in raw; canonical bars are a rebuildable selection by a dated source policy; 15m and 1h derived from 5m | the same shape for new sources (quotes, trades, live bars, fundamentals) |
| symbol and contract identity | instrument registry and ticker history | one identity service covering broker symbols and contracts |
| corporate actions | splits and dividends recorded append-only, split feed audited | other actions (spin-offs beyond the listed exclusions, mergers, symbol changes) as records that accounting reads |
| calendars and time | UTC everywhere, exchange session calendar | one calendar contract for live and order services; clock sync for live data |
| quality checks | scrub flags and quarantine, never delete; nightly bar integrity verdicts that gate consumers | the same verdict gate on live data and new sources |
| gaps and backfill | coverage ledger and nightly capture | gap detection and re-request on the live path |
| vendor reconciliation | canonical recompute, seam and split-continuity checks in the nightly audit | cross-vendor comparison when a second live feed exists |
| broker reconciliation | none | positions, cash and fills against broker statements (accounting) |

### Semantic layer

Owner 2026-12-23: "semantic layer", "ontology layer or service". One shared set of definitions of entities, metrics and relationships that services, APIs and agents all use, so a name means one thing. Detail: `docs/ideas/platform-semantic-and-entity-layer.md`.

- A layer, not a service: versioned definitions in the registries, served read-only through the API. A separate service only when a consumer needs relationship queries or it has its own failure or scaling needs (principle 3). No ontology store or catalog product; the glossary records why.
- The glossary wins on a term. An API schema, a metric and an agent tool use its names; no second definition.
- Exists: glossary and its checker (terms), classification schemes (taxonomy), unified concept registry (the nearest to an ontology), controlled vocabularies (codes), the data dictionary of features and columns with its checker and CI gate (todo 806a).
- Design: one entity key for issuer, listing and ticker history (todo 810); metric definitions (what each performance, risk and cost number means); relationships agents can query.
- "Ontology" is used in prose only; it has no glossary entry yet, and one is added before it names anything.

### Capabilities and guards

Distilled 2026-12-23 from two platform catalogs the owner supplied (trading path; API-first, AI-native components), under the project's design rules. Each row is a requirement on a service above, not a new service.

| Capability | Requirement | Service |
|---|---|---|
| point-in-time inputs | every input carries an as-of time; one adapter contract; a source is added only when a counted test needs it | ingest |
| feature and universe reads | versioned features; universe queries by liquidity, size and sector as of a date; a read API over existing tables, no second store | feature and measure |
| building blocks | filters, entry and exit rules and factor definitions as typed schemas agents inspect and compose; every composed or changed variant is a counted attempt | research |
| lineage | hypothesis, data version, parameters and code commit for every attempt, dead ends included, on the existing ledger and recipes | research |
| simulator parity | research replays the portfolio and order contracts, with cost, borrow and partial fills | research, orders |
| robustness reads | stress periods, parameter sensitivity, resampling; declared in the spec before the read, never used to select | research |
| book comparison | rank, correlate and allocate across book return series, once a second book exists | portfolio |
| targets and limits | weights to target holdings under position, sector, leverage and turnover limits | portfolio, risk |
| pre-trade checks | order size, gross and net exposure, buying power, input-error bounds; synchronous fixed code | risk, compliance |
| kill switch | one owner-reachable stop, and automatic halts on drawdown, stale data and runaway orders | risk |
| reconciliation and execution quality | records against broker statements; fill against decision and arrival price, feeding the cost model | accounting, evaluation |
| observability and drift | latency, staleness, rate limits, feature and performance drift, loud alarms | every service |

Two guards are part of the contracts and are enforced by the service that owns the record, which is its only writer, so no client can bypass them:

- Idempotency: every order, rebalance and other change request carries a key unique in the owner's store; a repeat returns the first result. Agents retry, so this is required.
- Approval: a move to paper or capital needs a recorded owner approval naming the book, version and limits. The owning service checks it, and no agent holds the means to create it.

Every result on real data that a person or agent sees is counted (design 7.1), so a robustness read, a replay that shows performance and a comparison of books are declared and counted like any attempt. A parity replay compares positions only and shows no performance. A change made because of a read is a new version and a new attempt.

Not planned unless a requirement appears: kdb+, Kubernetes, colocation, C++, FIX, GraphQL or gRPC beside OpenAPI, and a separate experiment tracker or feature store. The trading horizon is minutes to days with one user. Optimizers beyond simple allocation, VaR and scenario analytics, execution algorithms, multi-broker routing and machine-learned signals wait for a consumer; signals of any kind enter through the counted path.

## 4. Lifecycle

| Step | Gate | Evidence | Who advances it |
|---|---|---|---|
| idea to specified | a spec that validates | hypothesis and mechanism | agent or owner |
| specified to tested | data gate; look declared before the read | attempt row | fixed code; an agent may launch within declared budgets |
| tested to selected | StepM over every attempt | selection read | fixed code |
| selected to frozen | card complete, test date set | book card | owner |
| frozen to sealed shadow | parity with research; every book in the selection set (design 7.3.6) | parity check | automatic |
| promotion | positive net expectation at a conservative quantile; the one book to confirm is named before its span is read; a test date more than 3 years out refuses (design 7.3) | cost model | owner |
| shadow to confirmed | one test on the unseen forward span, at its set date | confirmation record | fixed code |
| confirmed to paper, then capital | owner approves and sizes | risk limits in place, paper record | owner |
| running to new version | paired test at a fixed date (design 8) | both books' series | owner |
| running to retired | decay alarm or limit | alarm record | a halt is automatic; retirement is the owner's |

## 5. Contracts

Versioned schemas; additive changes only, else a new version. All carry book, recipe version and as-of time; every change request also carries an idempotency key.

| Contract | From, to | Key fields |
|---|---|---|
| book card (todo 825) | research to all | spec and recipe hashes, code commit, inputs, universe, timing, holding, cost and capacity, retirement conditions, evidence ids, test date, seal state |
| owner approval | owner to the owning service | book, version, limits, scope, time, expiry |
| positions wanted | forward to portfolio | symbol, target weight, data freshness |
| target holdings | portfolio to risk | symbol, quantity, contributing books |
| risk decision | risk to orders | approve, block or reduce, the limit hit, expiry |
| compliance result | compliance to orders and evaluation | rule id and version, pass or block, order or account, reason |
| order and fill | orders to evaluation | order id, broker, price, quantity, decision price |
| alarm | any to all | severity, scope, what must stop |

The read API needs the invariant change in section 9; until the owner decides it, it is a proposal. Transport: events on Redpanda topics (keys from `stream_keys.py`, names to be designed) for things that happened; a read API for questions; a change is requested only from the owning service. No service reads another's tables. Redis or DragonflyDB is added when a consumer needs low-latency current state; neither is deployed.

API style (owner 2026-12-23, "open api"; read here as OpenAPI-described APIs, not public access): every read and owner-service request API is HTTP described by an OpenAPI document generated from the versioned schemas, so agents, screens and services use one description. Lead recommendation: describe the bus events with AsyncAPI from the same schemas.

Scope of the bus: it starts at the frozen book and runs outward. Inside research, compute stages stay in-process, as the DAG invariants require.

Streams and hot state (owner 2026-12-23: "dragonflydb redpanda streams might be useful"). Redpanda topics carry the streams; DragonflyDB holds current state that live consumers read quickly (latest bar, positions, limit usage) and is rebuilt from the database and topics after a restart, with the live path as its likely first consumer. Stream processing on the bus is not adopted (lead recommendation): the DAG invariants keep computation in-process, in the one tested implementation, so research and forward values cannot diverge. A transform on the bus may only reshape or route a message. Revisit if a live consumer shows a latency that in-process services cannot meet.

Front door (owner 2026-12-23 asked about central authentication, authorization and an API and MCP gateway; lead recommendation: yes). One entry point with an identity for every person, service and agent, scoped permissions, rate limits and an access log, built with the first API slice. MCP tools are served through it from the same definitions. It is not the only check: the writer of each record still enforces approvals, limits and idempotency, and database roles still enforce the seal, so a path around the gateway gains nothing. Today there is no central identity; the existing API's authentication has not been reviewed.

Database access (owner 2026-12-23 asked about row-level security). First, separate database roles with least privilege: no service or agent connects as the superuser, which bypasses row-level security. Row-level security only where rows of one table need different readers (sealed positions, unseen spans). Whether it works on compressed TimescaleDB tables is to be checked before any design relies on it (believed restricted, not verified); a separate table or view with its own grants is the fallback.

### Sealed shadow

Design 7.3.6: until a book's test date, `book_position` is readable only for loss-limit monitoring. So an open positions topic, API, screen or agent reader would leak confirmation data, and so would anything computed from the positions: fills, profit and loss, breaches, decay alarms, realized against expected, a paper account. The seal covers all of them. A sealed book's positions are not published to the bus; only the loss-limit monitor and the confirmation test read them, and the monitor reports a breach without the figures. Portfolio, paper orders and evaluation start after confirmation.

An API rule is not enough, since scripts, database access and tools go around it, and the existing forward-span guard is a tripwire. Agents and services get their own database roles that cannot read sealed tables, or bars and features on the unseen span, from which a recipe could rebuild the positions. That denial is a requirement to meet before any agent has access; it is not built.

## 6. Agents

Agents use the same typed contracts as services, through APIs or MCP tools.

| Area | May read | May propose or do | May never |
|---|---|---|---|
| research | features up to the unseen-span boundary, ledger, results | ideas, specs, test launches within budgets | score, count, edit the ledger, read unseen spans, promote |
| books | cards, alarms | a new version, a retirement | edit a frozen book |
| portfolio and risk | state and breaches | allocations, a tighter limit, a halt | loosen a limit, lift a halt |
| orders | fills and errors | explanations, a cancel | send outside an approved target |
| operations | logs and metrics | diagnosis, a restart under a runbook | change its own permissions |

Automated ideation multiplies attempts. Every evaluation goes through the research runner and the ledger, with no side route to results or to unseen data, so selection prices every try. A per-agent budget of attempts is part of the research design.

Autonomy: agents run the loop inside limits the owner sets. Capital and broker steps stay the owner's (objective O4). Anything wider is an owner decision (section 9).

### Verification gates for agent changes

Agents will change specs and code, so the checks that protect results are callable gates, run by fixed code and recorded with the attempt or landing. An agent may run them and may not waive, edit or skip them.

- A new or changed spec passes the look-ahead and data guards before its look is declared.
- A code change under research or statistics passes the determinism proof (`tools/gate.py`) and review before it lands; new code paths widen the captures.
- Lineage carries the data version and the random seed beside the code commit and parameters.
- Today these exist inside research as tests, guards and the gate script. Their coverage, look-ahead checks first, has not been audited as a whole; that audit comes before agents get write access.
- Broker credentials get a secrets vault when a service first holds them; until then configuration stays as it is.

### Agent memory

Owner 2026-12-23 asked about it. Two kinds, kept apart.

- Shared memory is the record itself: ledger, recipes, dead ends, book cards, decisions, alarms. Agents read it through the API, so there is no second copy to drift. "Have we tried this" is one query.
- Agent notes are working memory: each carries author, source ids, date and expiry. A note is never treated as a fact, never enters a gate or a calculation, and never stands in for an approval or an attempt count. A note worth keeping is promoted into a record through the owning service.
- Nothing about unseen spans or sealed books is written to memory, since a note would carry a look past the seal. The database roles above enforce this, and the read API never serves it.
- A vector or semantic index over records is a rebuildable search aid, added when lookup by id and fields stops being enough (see the semantic layer idea, `docs/ideas/platform-semantic-and-entity-layer.md`).

## 7. One book, traced (hypothetical)

An agent proposes a family with a stated mechanism. It is specified, the runner tests it, and the attempts are counted. StepM selects a book; the cost model shows positive net expectation; the owner freezes it. It runs sealed until its test date and passes once. The owner sizes it. Each night the forward runner publishes positions, portfolio nets them with other books, risk approves, orders trades and records fills. Evaluation compares realized with expected. An order leads back by id to the risk decision, target, position, recipe version, attempts and data.

Halting means four separate things, each set by risk: no new positions; cancel open orders; keep or reduce holdings; risk-reducing exits stay allowed.

## 8. Build order

1. Contracts and the book card (todo 825), on paper.
2. Forward feed (todo 650 phase 2) and the forward runner minimum slice (todo 745, deferred until the owner opens the capital phase; `docs/plans/2026-12-05-path-to-first-frozen-book.md`): the smallest vertical slice, ending in sealed positions.
3. Cost model first cut (todo 437).
4. Risk and compliance contracts with their limit and rule tables, then accounting and orders against a paper account with reconciliation.
5. Portfolio allocation, once more than one book exists.
6. Evaluation and agent surfaces on the APIs that then exist.

The live path is not in this order: it is built when its first consumer is named, and no data is bought before that.

Deferred until they have a consumer: the cache, multi-broker routing, multi-tenant features, fund reporting, portfolio optimization beyond simple allocation.

This direction changes one earlier assessment. The todo 059 review found an in-process risk gate enough for one user, and research review F9 called a portfolio track with no code premature. A platform with several consumers argues for risk as its own service with its own authority (the AegisAgent principle). It is designed now and built only when orders exist.

First slice that exercises bus, API and an agent end to end, before any book is frozen: a read-only OpenAPI service over the research ledger and recipes, one event when an attempt is recorded, and an agent that consumes both and reports. It reads only what a person may already read and changes nothing. It is not scheduled, and it waits while the research path needs the capacity.

## 9. Owner decisions

| Decision | Recommendation |
|---|---|
| Amend the DAG invariant "topics are the only coupling" to allow read APIs and owner-service requests beyond the frozen book | Yes |
| Make the platform step the next roadmap phase after the first counted read, with design running now | Yes; research still comes first in the heavy slot |
| Agent autonomy beyond proposing, for capital or orders | No for now; revisit after a paper-trading record |
| Risk as an independent service | Yes, designed now, built with orders |
| Repository visibility before recipes and book cards accumulate | Owner 2026-12-23: not private yet. Recipes and cards stay out of the repository until it is |

## 10. Component designs still to write

In order: book card and contracts; forward runner; risk; compliance; accounting; live data path; orders and broker; cost model; portfolio; evaluation; agent surfaces and permissions; bus topics, API gateway and authentication; where shared schemas live without putting domain terms in Ring 0.

## Sources

Unified design (sections 3, 7.3, 8, 9, 13, 16); `docs/research/archive/vision-01-aegisagent.md`, `vision-03-primeagent.md`, `vision-05-tradeagent.md`; `docs/research/trade-construction-layer.md`; `docs/plans/2026-12-05-path-to-first-frozen-book.md`. Todo 826 checks these and the rest for ideas this draft missed.

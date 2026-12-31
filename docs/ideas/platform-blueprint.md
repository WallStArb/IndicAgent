# Platform blueprint: from idea to trade and back

**Where it lands (lead 2026-12-26):** not one phase. Reusable certification is todo 859, the sealed forward run is todo
745, the feasibility check is the retest screen, and the trading side waits for a confirmed book.

Status: Idea, second draft, 2026-12-23. Not adopted or scheduled; no independent review yet. It extends the adopted unified design (`docs/plans/2026-09-26-unified-research-to-production-design.md`, "the design" below), which wins on conflict. Component designs iterate against this document; revise it, never add a parallel one.

Owner direction, 2026-12-23: an end-to-end design with a concrete blueprint first, then component designs refined against it; a unified data bus; API first; AI native; headless; end-to-end agentic.

## 1. Summary

An idea is written down as an exact recipe, tested and counted by the research machine, and, if it survives, frozen as a book. A frozen book runs forward unchanged under seal and is confirmed once on data nobody has seen. Portfolio, risk and order services then act on its positions, and results return as new evidence.

Four conclusions order the work:

1. Confirmation is a tighter constraint than selection (section 2). A book can be selected at a screen Sharpe near 0.9 to 1.2 but needs about 2.9 to be confirmed in three years. The way through is several weakly correlated books combined as a pod book, more breadth, and forward records that start early.
2. Certification is the likely limit on speed of testing. Recorded and planned null batteries take 16 to 47 hours of the heavy slot, and an unrelated code edit can void it.
3. The tested statistic is not money. The step from one to the other needs its own contract (section 5).
4. The trading side can start as one nightly batch with strict record ownership. The contracts are worth writing now; most of the services are not worth building until a book is confirmed.

```mermaid
flowchart LR
    I[idea] --> S[spec and recipe]
    S --> T[counted tests and selection]
    T -.-> B[frozen book]
    B -.-> F[sealed forward run]
    F -.-> C[one confirmation]
    C -.-> P[portfolio]
    P -.-> G[risk and compliance gate]
    G -.-> O[orders]
    O -.-> K[(broker)]
    K -.-> A[books of record]
    A -.-> E[evaluation]
    E -.-> I
```

Solid arrows exist today; dashed arrows are design only. The loop closes across days, never inside a run: a decision at time t reads only state committed before t.

### Scope: a front-to-back investment platform

Owner 2026-12-23: data, ideation, trading, portfolio, risk, compliance and the like, comparable to Charles River IMS (portfolio management, order and execution management, compliance, risk) but more sophisticated. The intended difference: it starts before the portfolio, at data and ideas; every position traces to counted evidence; and agents work it through the same contracts as services.

## 2. The binding constraint

A book must clear two bars. Selection prices it against every counted look (StepM at family-wise 0.05). Confirmation is one test on its own forward span, on a date that gives 80 percent power for half the Sharpe seen in the screen, refused if that date is more than three years out.

| Bar | Annualized excess Sharpe needed in the screen |
|---|---|
| Selection, 1,897 looks, 5,355 sessions | about 0.9 |
| Selection, 1,897 looks, 2,870 sessions (the 442 draft's tested span under today's declared memory) | about 1.2 |
| Selection at ten times the looks, 5,355 sessions | about 1.0 |
| Confirmation within three years | about 2.9 |

Years to confirm, by screen Sharpe: 25 at 1, 6.2 at 2, 2.7 at 3, 1.5 at 4, 0.7 at 6.

Assumptions: independent sessions, a normal approximation, gross returns, and Bonferroni as an upper bound on StepM's bar. The figures rank constraints; the research runner's own power calculation decides.

What follows:

- Ten times the looks raises the selection bar by about 13 percent. Counting is cheap; forward time is not.
- Fast books reach a high Sharpe but tend to fail costs. Slow books pass costs but tend to fail the three-year limit. A single slow book is therefore an unlikely first success.
- Combining works. Nine equal books with pairwise correlation 0.1 multiply Sharpe by about 2.2, so each needs about 1.3 instead of 2.9. At correlation 0.2 each needs about 1.5; sixteen books at 0.1 need about 1.1. A pod book is its own counted attempt.
- An idea is worth what it adds to the books already held, so expected correlation with them belongs in the ranking of ideas beside its prior and its cost.

None of this argues for loosening the half haircut, the three-year limit or the look count. Those rules are what make a pass believable. Sequential confirmation (stopping early when evidence is strong or hopeless) stays a study: it needs a power check under autocorrelation and its own ledger entry.

## 3. Principles

1. One-way flow. Data moves from research toward trading; evidence returns as new records, never as edits to old ones.
2. One owner and one writer per record. Compute never persists its own output.
3. Contracts before services. A service is split out when it has a real consumer, or its own failure, authority or scaling needs.
4. The database is the record. The bus carries events. A cache holds state that can be rebuilt.
5. One implementation of each calculation. Forward positions come from the code that was tested; no consumer re-implements a recipe.
6. Every order traces to a book, a recipe version, its test runs and its data.
7. Missing or stale input stops new risk. It never reuses the last value silently.
8. Authority is separated from convenience. The code that wants a trade cannot approve it, and the code that approves it cannot send it.

## 4. Research machine: what to improve

Each item states what it unlocks. None changes an evidence rule unless it says so.

### 4.1 Certification as a reusable asset

A certificate should cover a declared range of settings (horizon, construction, memory class) rather than one book. This changes an admission gate: each range needs a ledger entry, declared before its battery, that fixes the range, the cells that bound it and the pass rule; until then a new spec needs its own certificate. Two steps: narrow the persistent StepM attestation's hash to the functions that compute the statistic (todo 820; the E17 certificate is already hashed by function), then use idle heavy-slot time to certify the ranges the next families need. Report two numbers each week: heavy-slot hours per counted answer, and the share spent recertifying. Unlocks: throughput.

### 4.2 One feasibility check before any look

One function that reads no strategy return replaces the power scripts now written per family. It refuses for one reason only: the book cannot detect the effect its preregistration assumes, which is the runner's existing power stage, run earlier. It reports two more numbers, for ranking and never as a refusal: years to confirm, alone and inside the pod it would join, and assumed cost at its expected turnover. Costs do not gate discovery (E18), and a book too weak to confirm alone may be what a pod needs. It never applies to single members, because weak members combined are the point. Unlocks: slots not spent on tests that cannot succeed.

### 4.3 Holding, entry and exit time

Owner wish: optimize holding times and entry and exit times. The origin and the declared grid are in the [idea notes](idea-notes.md#holding-horizon-and-entry-and-exit-timing-study) and its preregistration draft. Three refinements:

- Two forms exist. A grid charges every cell and shows the whole surface. A nested form chooses the holding period inside each training fold from a fixed menu, as the ridge penalty is chosen, so the search is one counted attempt. The nested form needs its own certificate, a memory that covers the longest horizon on the menu, and a report that does not show the per-horizon results; showing them makes each one a look. Recommendation: nested form first for slower books; the grid for `intraday_periodicity`, where the question is the timing itself.
- When the forecast pays and how the order is filled are different questions. The first reads returns and is counted. The second (spread by time of day, auction cost) can be measured from quotes without reading a strategy return.
- Kappa, the partial-adjustment rate, stays a cost device derived from the cost model. It is not a second way to search holding periods.

### 4.4 Calibrate our own priors

Each preregistration states a probability and an effect size before its result. Scoring those statements against outcomes shows whether the ranking of ideas has skill, by source (literature, model, person). It reads only recorded results. Unlocks: better use of scarce slots. It says little until about twenty outcomes exist.

### 4.5 Silent biases to close

| Bias | How it enters | Guard |
|---|---|---|
| Model hindsight | A language model that proposes or shapes a book may have trained on text about the book's forward span | Owner ruled 2026-12-23: that book's span starts at the latest of every start already set for it and the training cutoff of every model that shaped it (ledger 2026-12-23b defines the terms) |
| Too good to be true | A leak reads as a strong effect | A result above a bound declared before the read is traced for look-ahead before it is relied on; an audit trigger, never a selection rule; the bound lives in APR |
| Winner's curse at promotion | Net expectation built from the selected in-sample mean is too high | Declare a shrunk gross figure in the promotion rule before any promotion |
| Dead effects | A full-span average can select an effect that ended years ago | Show the recent-period estimate beside the test date; disclosure only, never a second selection |
| Repeated confirmations | Each confirmation is a test at 0.05, so twenty worthless books give one false pass on average | Publish the running count of confirmations and expected false passes |
| Restated inputs | Vendors revise history silently | Event, availability and capture time on every fact (section 7); instrument tags get dated history before they condition a test |
| Shared blind spots | An agent that writes a spec, its test and its review makes one mistake three times | Independent review, null batteries and planted effects, which do not depend on the author |

### 4.6 Machine-generated ideas

Automated ideation multiplies attempts, and the statistics can bear it (section 2). What must hold: a proposer never sees IC, verdicts or returns; each proposal is a timestamped spec with a mechanism; every evaluation goes through the runner and the ledger; heavy-slot time, not the look count, is the budget. The design is [base feature scouting](base-feature-scouting-and-the-research-ladder.md) (todo 603); the alpha queue is `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md`. Signal ideas live there, not here.

## 5. From statistic to money

The tested series is a residual, demeaned timing return. An account earns something else. Before promotion the book card must state each difference, and net expectation is computed on the traded book:

- hedge legs: which market and sector exposure the residual target removed, and what trading that hedge costs;
- static tilt: how much of the return a fixed holding of the same names would have earned;
- scale: overlapping holds carry several tranches, so capital and turnover are stated per unit of capital actually used;
- borrow: availability and fee for shorts, with names that cannot be borrowed removed;
- fills: auction or continuous, at a stated size, with capacity;
- drift: target weights against holdings after partial fills, rounding and price moves.

A forecast is not a trade. The same forecast can be traded per name, as a long-short book, with an index hedge, or as a tilt on a passive holding; each is its own construction and its own attempt.

The cost model (todo 437) returns a distribution, promotion uses a conservative quantile, and real fills correct it later. Costs never enter a test statistic.

## 6. Lifecycle

| Step | Gate | Evidence | Who advances it |
|---|---|---|---|
| idea to specified | a spec that validates; enough power for the assumed effect | hypothesis and mechanism | agent or owner |
| specified to tested | data gate; certificate; look declared before the read | attempt row | fixed code; an agent may launch within declared budgets |
| tested to selected | StepM over every attempt | selection read | fixed code |
| selected to frozen and sealed shadow | card complete, test date set, parity with research; every book in the selection set (design 7.3.6) | freeze record | automatic |
| promotion | the book is picked by pre-declared net expectation, on the shrunk gross figure, positive at a conservative quantile; its costed construction is itself an attempt in the selection set; it is named before its span is read; a test date more than three years out refuses (design 7.3) | cost model | owner approves or refuses the book the rule picks |
| shadow to confirmed | one test on the unseen forward span, at its set date | confirmation record | fixed code |
| confirmed to paper, then capital | owner approves and sizes | risk limits in place, paper record | owner |
| running to new version | paired test at a fixed date (design 8) | both books' series | owner |
| running to retired | decay alarm or limit | alarm record | a halt is automatic; retirement is the owner's |

The first draft made freezing an owner step. The design runs every selected book in sealed shadow automatically, so the owner's gates are promotion and capital.

The freeze record comes first in the build. It is a dated record that cannot be altered: spec hash, code commit, member list, inputs, every model that shaped the book with its training cutoff, forward start, test date. A forward record counts from it. Two things cannot be recovered later: the freeze date, and inputs as they were known on the day (todos 650 and 792). Positions can be recomputed from those two with the same code, so the runner itself is less urgent than either.

## 7. Services and records

Separate records, contracts and authority from the start; separate processes only when needed. "Today" means code that runs now. Names marked (proposed) are not in the glossary yet.

| Domain | Job | Owns (one writer each) | Runs in | Today |
|---|---|---|---|---|
| ingest | vendor data to canonical bars; security master | raw and canonical bars, instrument registries | nightly batch | built |
| feature and measure | features, regimes, IC | feature and IC tables | nightly batch | built |
| research | specs, tests, selection | attempts and recipes (S6 ledger), registry | research runner | built to selection; no book frozen |
| forward (`BookTracker`, `BookPositionWriter`) | run frozen books | `book_position` | nightly batch | design, phase 188 |
| cost model | spread, fees, impact, borrow | cost estimates | library | design (todo 437) |
| portfolio (proposed) | capital per book, netting, target holdings | allocations, targets | nightly batch | not designed |
| risk (proposed) | how much can be lost: limits, halts, pre-trade check | limits, breaches, halts | the gate, its own process | not designed |
| compliance (proposed) | what is allowed at all: restricted names, short locate, margin and day-trading rules, wash sales, broker terms | rules, rule results, audit log | the gate, same process | not designed |
| orders (proposed) | orders, broker adapter | orders, fills | its own process; sole holder of broker credentials | not designed |
| accounting (proposed) | positions, cash, lots, corporate actions, profit and loss, reconciliation | books of record | nightly batch | not designed; dividend data exists |
| evaluation (proposed) | realized against expected, attribution, decay alarms | performance records | nightly batch | designed in part (design 8, 13) |

That is three trust zones: forward and portfolio, which want trades; the gate, which allows them; and orders, which sends them. Risk and compliance keep separate rule tables and separate results, and both must pass; they share a process because one user needs only one gate. Either can move out later without a contract change.

### One day, for a daily book

1. After the close, ingest loads the day and the data verdicts pass.
2. Accounting reconciles positions and cash with the broker as of day t-1. A break stops new risk.
3. Forward computes the positions each confirmed book wants. Portfolio nets them into target holdings.
4. The gate checks each proposed order and records an approval that names it, its limits and its expiry, or a refusal with the rule.
5. Orders sends only what holds a live approval, then records fills.
6. Evaluation compares realized with expected, measures fills against decision and arrival price for the cost model, and writes new evidence.

Approvals are recorded events with an expiry, so no service calls another in the order path. An order without one cannot be sent, and a gate that is down approves nothing.

### Failure behaviour

| Failure | Response |
|---|---|
| input missing, stale or gapped | dependent books take no new risk; alarm |
| gate unavailable | no orders; approvals expire |
| broker timeout, order state unknown | query by the order's own key before any retry; never resend blind |
| broker connection lost, or restarted on a schedule | reconnect and resume, tested before any live capital: a missed exit costs money, a stale measurement does not |
| partial or missed fill | record it; the next run starts from holdings, not from targets |
| reconciliation break | stop new risk until explained; holdings are never adjusted to fit |
| runaway orders | rate and value caps in orders, independent of the gate |
| one position held for several books | fills are divided by a rule fixed in advance, so attribution cannot be chosen afterwards |

Halting means four separate things, each set by risk: no new positions; cancel open orders; keep or reduce holdings; risk-reducing exits stay allowed. Halts are graduated (drawdown, stale data, runaway orders), the owner can trigger one in one step, and only the owner lifts a full halt. Automation may tighten a limit and never loosen one.

The gate checks order size, position, sector, gross and net exposure, leverage, turnover, buying power and overnight margin, a minimum position size, input-error bounds, the same bet held in several books, and stress scenarios on the resulting holdings. It reads fills and holdings itself, so it works when portfolio is down.

Sizing and concentration read a covariance of holding returns, never the combiner's covariance among signals, which answers a different question. Sizing correlated names one by one overstates diversification. Evaluation scores execution apart from the signal (realized against the fill the book assumed), so a bad fill is not blamed on the signal and a lucky one does not hide a weak signal.

Every refusal, override and halt goes in a decision journal with what would otherwise have been done, so the value of each rule can be measured later.

A plumbing book tests this path before any real book needs it: fixed or random weights, one-share orders on a paper account, no performance shown. It proves orders, reconciliation and halts without a look. It builds on `docs/plans/2026-11-01-own-flow-slippage-instrumentation.md` (todo 522, deferred).

### Live data

Owner 2026-12-23: live data streams will be reintroduced. Today data is a nightly batch and the old streaming path is deleted (`docs/plans/archive/2026-12-13-streaming-path.md`). The new path is built when its first consumer is named: intraday books, fill quality or intraday risk limits.

- Feed handlers (proposed): one thin adapter per vendor on a shared base with reconnect backoff, gap fill and health metrics.
- One writer publishes live bars to the bar topic (DAG invariant 1). No consumer reads a raw vendor stream.
- Fail over after a stated number of silent bars, switch back, and record both. Detect gaps against the market calendar and request the missing bars again.
- A live bar is what was known then; the canonical bar after the nightly load is the record. Differences are measured, not overwritten.
- Replaying history through the live path must give the values research has, checked as a test. Placeholder bars are never replayed as trades.
- Failed messages stay queryable and are not deduplicated. Self-healing acts only on a measured prior state, repeats safely and is rate limited from a durable ledger.
- A book trades on live data only if it was tested on data with the same timing.

### Data plumbing

Owner 2026-12-23: "normalization reconciliation etc". Most of this runs today for bars; the owner file per fact is `docs/foundation/canonical-truth-registry.md`. Data that is not price (filings, insider trades, statements): [one data layer](platform-new-data-layer.md), design only.

| Concern | Today | Still design |
|---|---|---|
| raw capture and normalization | vendor answers stored whole; canonical bars are a rebuildable selection by a dated source policy; 15m and 1h derived from 5m | the same shape for quotes, trades, live bars, fundamentals |
| as-known history | capture kept in raw | three times on every fact: event, availability, capture; a selection-time record for bars (todo 792) |
| identity | instrument registry and ticker history | one entity key (todo 810), then broker symbols and contracts |
| corporate actions | splits and dividends append-only, split feed audited | spin-offs, mergers and symbol changes as records accounting reads |
| calendars and time | UTC everywhere, exchange session calendar | one calendar contract for live and orders; clock sync for live data |
| quality checks | scrub flags and quarantine, never delete; nightly verdicts gate consumers | the same verdict gate on live data and new sources |
| gaps and backfill | coverage ledger and nightly capture | gap detection and re-request on the live path |
| vendor reconciliation | canonical recompute, seam and split-continuity checks | cross-vendor comparison when a second live feed exists |
| broker reconciliation | none | positions, cash and fills against broker statements |

### Semantic layer

Owner 2026-12-23: "semantic layer", "ontology layer or service". One shared set of definitions of entities, metrics and relationships that services, APIs and agents all use, so a name means one thing. Detail: [semantic and entity layer](platform-semantic-and-entity-layer.md). Trigger: the first counted test that reads filing text or fields, or 10-K or 8-K data as a feature input; its first step, the data dictionary, is done.

- A layer, not a service: versioned definitions in the registries, served read-only through the API. It becomes a service only if a consumer needs relationship queries (principle 3). No ontology store or catalog product.
- The glossary wins on a term. API schemas, metrics and agent tools use its names. "Ontology" is prose only until it has a glossary entry.
- Exists: glossary and checker, classification schemes, unified concept registry, controlled vocabularies, the data dictionary with its CI gate (todo 806a).
- Design: the entity key (todo 810); metric definitions (what each performance, risk and cost number means); relationships agents can query.

### Capabilities and guards

Distilled 2026-12-23 from two platform catalogs the owner supplied (trading path; API-first, AI-native components). Each is a requirement on a domain above, not a new service. A source is added only when a counted test needs it, through one adapter contract.

| Capability | Requirement |
|---|---|
| feature and universe reads | versioned features; universe queries by liquidity, size and sector as of a date; a read API over existing tables, no second store |
| building blocks | filters, entry and exit rules and factor definitions as typed schemas agents inspect and compose; every variant run is a counted attempt |
| lineage | hypothesis, data version, parameters, random seed and code commit for every attempt, dead ends included |
| simulator parity | one path from forecast to position for research and forward; research replays portfolio and order contracts with cost, borrow and partial fills; no client builds its own replay |
| robustness reads | stress periods, parameter sensitivity, resampling; declared before the read, never used to select |
| book comparison | rank, correlate and allocate across book return series, once a second book exists |
| observability | latency, staleness, rate limits, feature and performance drift, loud alarms |

- Idempotency: every change request carries a key unique in the owner's store; a repeat returns the first result. Agents retry, so this is required.
- Approval: a move to paper or capital needs a recorded owner approval naming book, version and limits. The owning service checks it, and no agent can create it.
- Counting: every new result series on real data that a person or agent can see is a counted attempt (design 7.1), including a replay that shows performance or a changed parameter. A further read of a series already charged adds no look only if it is declared before it is read and selects nothing (ledger 2026-11-23b). A parity replay compares positions only.

Not planned unless a requirement appears: kdb+, Kubernetes, colocation, C++, FIX, GraphQL or gRPC beside OpenAPI, a separate experiment tracker or feature store. The horizon is minutes to days with one user. Optimizers beyond simple allocation, VaR and its exceedance tests, execution algorithms, multi-broker routing, multi-tenant features and fund reporting wait for a consumer; signals of any kind, machine-learned included, enter through the counted path.

## 8. Contracts

Versioned schemas; additive changes only, else a new version. All carry book, recipe version and as-of time.

| Contract | From, to | Key fields |
|---|---|---|
| book card (todo 825) | research to all | spec and recipe hashes, code commit, inputs, universe, models that shaped it and their cutoffs, forward start, timing, holding, hedge legs, cost and capacity, retirement conditions, evidence ids, test date, seal state |
| owner approval | owner to the owning service | book, version, limits, scope, time, expiry |
| positions wanted | forward to portfolio | symbol, target weight, data freshness |
| target holdings | portfolio to gate | symbol, quantity, contributing books |
| gate decision | gate to orders | order key, risk result, compliance result, rule ids and versions, expiry |
| order and fill | orders to accounting and evaluation | order key, broker id, decision time and price, fill time, price, quantity |
| holdings and cash | accounting to portfolio, gate and evaluation | as-of time, reconciled or not |
| alarm | any to all | severity, scope, what must stop |

Transport. Events travel on Redpanda topics (keys from `stream_keys.py`) for things that happened. People, agents and screens ask questions through a read API. A change is requested only from the owning service. A trading service does not read another's private tables; it reads a published, versioned view or an event. Research stages keep sharing the research tables, as the design has them.

API style (owner 2026-12-23, "open api"; read here as OpenAPI-described APIs, not public access): every read and request API is HTTP described by an OpenAPI document generated from the versioned schemas, and bus events are described with AsyncAPI from the same schemas.

Streams and hot state (owner 2026-12-23: "dragonflydb redpanda streams might be useful"). Redpanda carries the streams. DragonflyDB holds current state that live consumers read quickly (latest bar, positions, limit usage), is rebuilt from the database and topics after a restart, and arrives with the live path. A transform on the bus may only reshape or route a message; computation stays in the one tested implementation, so research and forward values cannot diverge.

Scope of the bus: it starts at the frozen book and runs outward. Inside research, compute stages stay in-process. Sealed books are the exception: their positions reach `BookPositionWriter` in-process, never through a topic.

Front door (owner 2026-12-23 asked about central authentication, authorization and an API and MCP gateway; recommendation: yes). One entry point with an identity for every person, service and agent, scoped permissions, rate limits and an access log, built with the first API slice; MCP tools are served through it from the same definitions. The writer of each record still enforces approvals, limits and idempotency, so a path around the gateway gains nothing.

Database access (owner 2026-12-23 asked about row-level security). First, separate database roles with least privilege. Row-level security only where rows of one table need different readers (sealed positions, unseen spans). Whether it works on compressed TimescaleDB tables is to be checked before any design relies on it; a separate table or view with its own grants is the fallback.

### The seal

Until a book's test date, `book_position` is readable only for loss-limit monitoring (design 7.3.6). Anything computed from the positions would leak the same data: fills, profit and loss, breaches, decay alarms, a paper account. The seal covers all of them. A sealed book's positions are not published to the bus; the monitor reports a breach without the figures; portfolio, paper orders and evaluation start after confirmation.

The nightly sealed run shows people only four things: that it ran, its input coverage, a digest of its output, which later proves the record was not rewritten, and a loss-limit breach as a bare flag. The seal is enforced by database roles that cannot read sealed tables, or bars and features on the unseen span, from which a recipe could rebuild the positions. This is a requirement to meet before any agent gets data access.

## 9. Agents

Agents use the same typed contracts as services, through APIs or MCP tools. They do the legwork: find ideas, write specs, run tests, explain results, raise problems. Scoring, counting, limits and order checks are fixed code that agents call and cannot change.

| Area | May read | May propose or do | May never |
|---|---|---|---|
| research | features up to the unseen-span boundary, ledger, results (a blind proposer sees no results) | ideas, specs, test launches within budgets | score, count, edit the ledger, read unseen spans, promote |
| books | cards, alarms | a new version, a retirement | edit a frozen book |
| portfolio and risk | state and breaches | allocations, a tighter limit, a halt | loosen a limit, lift a halt |
| orders | fills and errors | explanations, a cancel | send outside an approved target |
| operations | logs and metrics | diagnosis, a restart under a runbook | change its own permissions |

Autonomy has three modes per action: advise, act after approval, act alone inside limits. An action moves up a mode on its record, by the owner's word. Capital and broker steps stay the owner's (objective O4).

A loop in which a model edits the research harness against a score is a different thing and stays not planned (arXiv 2604.21003, conceptual, and 2606.09498, empirical, neither about finance; if ever adopted, E15 to E18 apply, every candidate is a counted look, the forward span stays out of the proposer's reach, and the papers' non-regression promotion rule is too weak). Here agents propose; the evidence rules do not move.

Gates for agent changes, run by fixed code and recorded; an agent may run them and may not waive, edit or skip them:

- A new or changed spec passes the look-ahead and data guards before its look is declared.
- A code change under research or statistics passes the determinism proof (`tools/gate.py`) and review; new code paths widen the captures.
- The coverage of these guards, look-ahead first, is audited as a whole before agents get write access.
- Text from filings, news or the web is data, never instructions, and tools accept typed arguments only.
- Broker credentials get a secrets vault when a service first holds them.

Agent memory (owner 2026-12-23 asked about it). Two kinds, kept apart:

- Shared memory is the record itself: ledger, recipes, dead ends, book cards, decisions, alarms, read through the API. "Have we tried this" is one query.
- Agent notes are working memory with author, source ids, date and expiry. A note is never a fact, never enters a gate or a calculation, and never stands in for an approval or an attempt count. One worth keeping is promoted into a record through the owning service.
- Nothing about unseen spans or sealed books is written to memory.
- A vector or semantic index over records is a rebuildable search aid, added when lookup by id and fields stops being enough.

## 10. Priority order

The outline proposed on 2026-12-23, kept for what each step unlocks. It sets no order: `.planning/todos/PRIORITIES.md` does. Research keeps the heavy slot throughout, and nothing here lifts the owner's hold on look-charging runs.

| # | Step | Unlocks | Cost | Starts when |
|---|---|---|---|---|
| 1 | Narrow the persistent StepM hash (todo 820), then certificate ranges by ledger entry | tests that start without a new battery | small build, one battery rerun | with a batch that already forces the rerun |
| 2 | Feasibility check (4.2) | no slot spent on hopeless tests | small; reads no returns | now |
| 3 | Book card and freeze record schema (todo 825) | the forward clock and every later contract | paper, then one table and writer | now, on paper |
| 4 | As-known forward inputs (todo 650) | a valid forward record | medium | after the 442 read |
| 5 | Sealed forward run, minimum slice (todo 745) | parity proof, loss-limit monitoring under seal | medium | now (owner 2026-12-23) |
| 6 | Cost model first cut (todo 437) | promotion | medium | now; reads no strategy return |
| 7 | Second and third weakly correlated books, then the pod | confirmation within three years | heavy slot | hold lifted |
| 8 | Holding-period study, nested form (4.3) | the owner's timing question | one certificate, one attempt | after the 442 read |
| 9 | Read-only API slice over ledger and recipes, one event, one agent that consumes both | bus, API and agent proven end to end | small | when research can spare the hands |
| 10 | Gate, orders and accounting contracts, then the plumbing book on paper | a tested trading path | medium | contracts: a book is in sealed shadow; building, the plumbing book included: a book is confirmed, or the owner's word |
| 11 | Portfolio allocation and evaluation | capital across books | medium | a book is confirmed |
| 12 | Live path and cache | intraday books | large | first consumer named |

What to skip if time is short: 9, 11 and 12 change no counted answer. Steps 1 to 7 do.

## 11. Owner decisions

Owner 2026-12-23, relayed by the chief of staff (typed before 02:51Z): "yes 1-7, no 8", after the chief described the table below. 1 to 7 are decided as recommended; 8 stays no: no agent autonomy over capital or orders for now. The ledger entry for 2 and 6 is not yet filed.

| # | Decision | Recommendation |
|---|---|---|
| 1 | Split the sealed forward run (todo 745) from the deferred capital phase. This reopens the 2026-12-05 deferral | Yes, in two parts: the freeze record and input capture first, the runner ready by the first selection. It places no order and spends no money. No book is selected yet, so no forward time is being lost today |
| 2 | A model-shaped book's forward span starts after the training cutoff of the models that shaped it (4.5) | Yes, as a tightening, by ledger entry before the first such book is frozen. Cost: it bites on E18's price-only families (`intraday_periodicity`, `overnight_intraday`), which lose the months between 2025-12-24 and the cutoff of any model that shaped them; other books already start later |
| 3 | First form of the holding-period study | Nested form for slower books, grid for `intraday_periodicity`, both after the hold lifts |
| 4 | Amend the DAG invariant "topics are the only coupling" to allow read APIs for people, agents and screens, and requests to an owning service | Yes, in that narrow form; the order path needs no exception |
| 5 | Risk and compliance as an independent gate | Yes, one process with separate rules and results; designed now, built with orders |
| 6 | A shrunk gross figure in the promotion rule (4.5) | Yes, declared before any promotion |
| 7 | Make the platform step the next roadmap phase after the 442 counted read, with design running now | Yes; research still comes first in the heavy slot |
| 8 | Agent autonomy beyond proposing, for capital or orders | No for now; revisit after a paper-trading record |
| 9 | Repository visibility before recipes and book cards accumulate | Owner 2026-12-23: not private yet. Lead recommendation: new recipes and book cards stay out of the repository until it is. Already committed: the specs in `research/specs/` and the results in `docs/research/research-ledger.md` |

Earlier assessments this changes: the todo 059 review found an in-process risk gate enough for one user, and review F9 called a portfolio track with no code premature. The gate becomes its own process because authority must be separate (principle 8), not for scale. F9 still holds for building: the bar in `docs/foundation/principles.md`, "Earn the right through proof", keeps portfolio modules out before a book passes, so this document stops at contracts.

## 12. Open questions, with a default

| Question | Default until answered |
|---|---|
| Does an existing certificate cover a new holding period? | No, until its battery says so |
| Where do shared schemas live without domain terms in Ring 0? | Ring 1, beside the recipes |
| How is capital split? | Inside a pod, the weights the confirmed pod was tested with. Across separately confirmed books: open, decided with the second one |
| What does the existing API (`src/api/`) become? | The first read API behind the front door, extended rather than replaced |
| How do consumers see `book_position`? | Through a versioned view, never the table |
| What triggers a second live feed? | A measured outage cost on the first |
| How does capital ramp after approval? | Undesigned: stated steps and limits in each owner approval (the design's track F names a ramp and no rule) |
| Does a slow source tilt a decision or enter as a measured feature (section 14, "Module kinds and information vectors")? | A feature, counted like any other; a tilt that no test measured is not allowed |
| Where do lots and tax records live? | With accounting, designed with it |

Component designs still to write, in order: book card and freeze record; sealed forward run; cost model; gate; accounting; orders and broker; portfolio; evaluation; API, gateway and identities; bus topics; live path.

## 13. Sources and what was carried

"Left for the owner" marks ideas that are neither carried nor retired; section 14 states each one in full.

| Source | Carried here | Left for the owner, or superseded |
|---|---|---|
| `docs/research/archive/vision-01-aegisagent.md` | independent authority, fail-safe block, graduated halts, stress and overnight margin in the pre-trade check, same bet across books (7) | left: volatility and option exposure limits, continuous VaR, forced reduction as margin tightens |
| `docs/research/archive/vision-03-primeagent.md` | capital per book, netting, one position for several books, attribution (7) | left: option exposure totals, multi-account and investor reporting, Kelly inputs, allocation that shifts with regime (in tension with the design, where regimes are disclosed and never gate) |
| `docs/research/archive/vision-05-tradeagent.md` | order trace, unknown-state handling, rate caps, autonomy modes, typed tool arguments (7, 9) | left: a model that takes or skips trades (in tension with fixed-code checks), an agent control panel, generated reports and trade journal, weights that learn from outcomes (here only as a new book version), separating system positions from other activity in a shared broker account, trade groups and position fractions, confidence-to-size curve, rule-based broker routing, futures roll, scale-in and scale-out |
| `docs/research/trade-construction-layer.md` | a forecast is not a trade, static tilt (5) | left: trading only ranking changes that clear a cost floor, the shuffled-ranking construction null, the fixed-membership attribution check; superseded: its gate verdicts |
| `docs/research/platform-canonical-simulator.md` | one path, no client replay (7) | left: the three owners of point-in-time correctness, and promoting the one-path rule to `principles.md`; superseded: the deleted frames ledger |
| `platform-service-contracts.md` (deleted; in git history) | contract first, one writer, explicit failure, its open questions (3, 8, 12) | nothing |
| the review of the intel-10 and intel-11 ideas, the governance monitor design and the symbol state query design (`docs/research/`, stubs) | gate, monitoring and state-query ideas (14) | superseded: separate confluence events, tracks and portfolio track (design, `principles.md`); lifecycle and shadow recovery rules stay in `docs/research/archive/v3-era-intel-governance-backlog-stub.md` and the registry docs |
| the archived research notes (`docs/research/archive/`) | leak-bound audit (4.5), proposer population, event limit, joint loss, simpler model wins (14) | the deleted signal tier is not carried |
| `docs/ideas/platform-semantic-and-entity-layer.md` | summary only (7) | filing-tag detail stays there |
| the design, sections 3, 7 to 9, 12, 13, 16; `docs/plans/2026-12-05-path-to-first-frozen-book.md` | gates, seal, build order | the adopted text rules |
| the design, section 18 | execution-measurement program and execution routing (14) | nothing |
| ROADMAP phases 156 to 159, removed when folded into 188 (`git show 438872b97^:.planning/ROADMAP.md`) | one writer for portfolio state, covariance of holding returns, minimum size, reconnect before capital, execution scored apart from the signal (7); realized fills correct the cost model (5) | superseded: emission thresholds on `alpha_score` (books replace them), market orders at the next open (5 leaves the fill type to the book card), regime-sized caps (14, in tension with the design) |
| the business requirements page (`git show 36ff55c42:docs/foundation/business-requirements.md`) | the bar before building (11), the slow-source question (12), module kinds, vector table and open questions (14) | nothing; merged here and deleted 2026-12-31 |
| `docs/ideas/ranked-backlog-2026-11-15.md` | survivorship panel (14) | merged into the hypothesis queue and deleted 2026-12-24 (`git show 9bc8020be:docs/ideas/ranked-backlog-2026-11-15.md`) |

No source is deleted on this table alone. The research stubs above were deleted on 2026-12-23 after review; read them with `git show 483a90e2a:docs/research/<name>.md`. References as of 2026-12-23:

- The live citations of the three vision docs and the simulator design now point here. Completed todos, milestone records, review records and one migration comment keep theirs as history. `SHADOW-REVIEW.md` (protected) names the simulator design without a path, so it needs no edit.
- `trade-construction-layer.md` stays: it is already a stub, and the glossary and `data-edge-source-thesis.md` cite it for the full detail (the 2026-08-04 lookahead correction).
- The three vision docs and the simulator design were deleted on 2026-12-23 after the lead's ruling and an Opus review of this area; read them in git history (last on main at `6bd27b9db`).

## 14. Deferred ideas

Ideas from earlier documents that are neither built into this design nor rejected (lead ruling 2026-12-23: kept here so their sources can go). None is planned; each waits for a consumer or an owner word. For the checks each model class needs when it first arrives, see the [model validation kit](model-validation-kit.md) (reference).

### Module kinds and information vectors

Three kinds of module, different in scope and not three sizes of one thing. They meet at topics, never by direct calls (CLAUDE.md, DAG invariant 5, with its exception for read APIs and requests to the owner of a record), and a new module never needs a change to an existing one.

1. Intelligence: a validated view of expected forward return for one instrument from one data source. This is the whole system today. Each new data source is the same pattern pointed at different data. The earlier DerivAgent, QualAgent, FlowAgent and FundAgent ideas are future modules of this kind, not products.
2. Decision and action: takes one instrument's intelligence and decides whether and when to act (size, enter, exit). It consumes a frozen book's output and never changes its weights. TradeAgent and AegisAgent map here (sections 7, 9 and 13).
3. Portfolio: many instruments together, where correlation, capital allocation and risk budgets give a different answer from any single instrument's view. It is another consumer of the same intelligence, not a bigger decision module. PrimeAgent maps here (sections 7 and 13).

The bar before anything new is binding and stated in `docs/foundation/principles.md`, "Earn the right through proof": no such module is designed in detail until a price and volume book is confirmed. Every such choice is judged against "would I trust this with real money" (`.planning/PROJECT.md`, endgame).

Information vectors. The glossary recognizes V1, V3, V5 and V7 only; V2, V4, V6 and V8 are a proposal, never adopted.

| Vector | Domain | Cadence | State |
|---|---|---|---|
| V1 Quant | price and volume | every bar | built |
| V2 Microstructure | order flow imbalance, cumulative volume delta | every bar | inside V1's features; tick data would upgrade it |
| V3 Macro | volatility index, yield curve, breadth | every bar | inside V1's features |
| V4 Calendar | time structure | every bar | inside V1's features; needs no new data |
| V5 Flow and positioning | futures positioning reports, dark pools, short interest | own cadence | needs new data |
| V6 Derivatives | gamma exposure, volatility surface, variance risk premium | own cadence | needs new data |
| V7 Qualitative | news, sentiment, narrative | own cadence | needs new data |
| V8 Fundamental | earnings, macro releases | own cadence | needs new data |

A vector with its own cadence was meant to tilt the bar-by-bar decision up or down, with a `valid_until` time after which its score decays to neutral instead of holding a stale value. The default in section 12 is now that a slow source enters as a counted feature; the decay to neutral is the part worth keeping. No vector earns data spend until its score shows positive out-of-sample IC.

Open questions:

- Adopt V2, V4, V6 and V8 into the glossary, or fold them back into their parents? Which of the parked vision ideas owns V7 and V8 depends on this: one old plan gave them to QualAgent and FundAgent separately, another gave both to QualAgent.
- Is a portfolio module in scope before decision modules exist? It has no designed infrastructure, and personal capital implies few positions at once.
- Build order if new sources are pursued (`docs/research/data-alt-data-sources.md`): flows, then Kalshi as regime conditioning, then fundamentals, then qualitative.

### Risk limits and the rest

Risk limits (from the AegisAgent vision, 2026-03):

- Cap how much the portfolio can gain or lose from a change in volatility, and from options positions generally (net delta, theta and vega in AegisAgent, gamma in PrimeAgent).
- Estimate continuously the daily loss that would be exceeded only 5 percent or 1 percent of the time (value at risk) and act when it passes a budget.
- As margin use rises toward the broker's limit, close positions automatically before the broker forces it.
- Score how diversified the current holdings really are, using correlations that are refreshed during stress.
- Halt automatically on an exchange halt or circuit breaker, or when broker rejects and bad fills pass a threshold, and tell the owner through every channel.
- Run market shock scenarios (index gap, volatility jump or collapse, rate shift, a market that cannot be traded for an hour, a 40 percent market fall, a volatility index at 80) on the live portfolio continuously, not only before an order.
- Shrink position sizes when market volatility rises, and cut open positions on a volatility spike, an extreme event or a regime change (the regime part conflicts with the adopted design, where regimes are reported and never switch anything).
- Let the owner widen a risk limit only within fixed bounds, and never switch one off entirely.
- Let the pre-trade check approve a smaller size instead of only accepting or refusing.
- Warn when a limit is being approached, not only when it is breached.

Portfolio and reporting (from the PrimeAgent vision):

- Show one total across several brokers and accounts, run the same strategy in separately managed accounts, and produce investor reports and fees.
- Size a strategy's capital from its measured win rate and payoff (the Kelly rule).
- Shift capital between strategies as the market regime changes (this conflicts with the adopted design, where regimes are reported and never switch anything).
- Keep the combined direction of futures and options positions inside a target range, hedging by hand or automatically.
- Split profit by market regime, time of day, product and signal conviction, and compare results with a benchmark (alpha and beta).

Execution and operation (from the TradeAgent vision):

- Let a language model decide to take, skip or resize a trade, inside fixed limits (this conflicts with the rule that fixed code makes these checks and that agents get no authority over orders).
- Give the owner one screen that shows each service's state and recent decisions and can switch each one off.
- Produce a daily report and a trade journal that says what was traded and why.
- Let live results adjust capital, sizing curves and entry thresholds, only after a minimum number of trades and with rollback (here this can happen only as a new, separately tested book version).
- In a broker account shared with manual or other trading, tag or ledger the system's own orders so its positions and profit can be separated.
- Group positions into pairs, spreads or baskets, possibly splitting one position between groups, and measure, limit and close each group as a unit.
- Map signal confidence to a share of the maximum position size.
- Send orders to different brokers by rules on asset type, with a required default so no order is dropped silently.
- Roll futures contracts before expiry, automatically or on a suggestion.
- Enter and exit in parts instead of all at once.
- Manage open trades with stops that tighten as the trade moves in favor, stepping from short to longer bar intervals.
- Let the user restrict which symbols, asset classes, sectors and session times may be traded.
- Keep broker passwords encrypted and limited to trading only (no withdrawals), with connect, disconnect and test actions.
- Connect to a broker through its own MCP server, so broker code and credentials stay outside the platform.
- Write trading limits in plain language and compile them to fixed rules; require a second factor or a separate approval to relax a limit or add a broker.

Execution measurement (from the design, section 18; the owner called it a good concept and deferred it 2026-09-26):

- Trade the forward runner's shadow orders at a capped minimal size before any book is confirmed, to measure auction slippage, spread capture and fill rates a year before fills are calibrated. Lead ruling 2026-12-24 (owner veto): no real-size shadow orders for a book while its forward span is sealed, since fills reveal positions; fill and cost measurement comes after that book's sealed read, or from unrelated probe orders that do not mirror its positions. Orders stay an owner step either way.
- Execution routing (Nautilus Trader as the flagged candidate): an interface only, until a book passes confirmation.

Construction tests (from the trade construction layer, which stays as a stub):

- Rebalance only the ranking changes whose expected gain clears the cost of the trade.
- Compare a book against the same construction fed shuffled rankings, since construction alone can produce profit.
- Check that a book's profit is not explained by a fixed set of names held long or short.
- Regress a book's return on a factor set fixed before the read (market, size, value, momentum, low volatility, duration, credit, dollar, from funds already held); a return with no intercept left is harvested risk premium and is described and sized as that (`docs/research/data-edge-source-thesis.md`, horizon risk premium).

Simulation rules (from the canonical simulator design):

- Look-ahead is prevented in three separate places, each owned separately: how each fact is computed, the cut-off date that freezes measurement, and frozen claims scored only on later bars.
- Put "no check builds its own replay or counterfactual path" into `docs/foundation/principles.md` as a standing principle.

Measurement, monitoring and state queries (from research stubs deleted 2026-12-23):

- A joint condition over primitives (a confluence) is one more predictor, not a layer, and is missing, never zero, where the condition is absent. It earns a place only by adding over the calibrated, shrunk additive combination of its own parts (partial IC or incremental out-of-sample R2), the same gate any interaction candidate would face. Also required: shrinkage of the persisted estimate, an effective sample size that counts clustered occurrences once, calibration monitored per concept, occurrences outside scope recorded as free out-of-sample evidence, and several firing at once combined conservatively (minimum or shrunk pool, never a sum).
- Book health (beside decay alarms, section 7): three separate tests, not one score (stability over time; calibration by reliability curve and Brier score; shape of the output distribution), plus feature coverage; CUSUM as an earlier warning than a fixed threshold; input drift by KS windows within a regime and a signed Wasserstein distance. A frozen book is never retrained on an alarm; a change is a new version (section 6).
- A read API for "what is symbol X doing now". Descriptive only: it says where current numbers sit and forecasts nothing, so it needs no IC test; a predictive composite or one number across volatility, trend and volume is rejected. A magnitude measure (volatility) is one percentile against its own history, in [-1, +1]; a directional one is two numbers, direction and conviction, so quiet and cancelling signals stay distinct; a category (session, calendar, regime) is read as is. No new store: query features and regimes with a server-enforced time bound (measured 2026-07-31: 14,061 ms unbounded against 118 ms bounded). Every answer carries bar time, pipeline version and a coverage flag from `backfill_status`. It shares no name, table or endpoint with the gated predictive path.

Parameter search and self-improvement (idea documents merged 2026-12-23; full text in git history):

- Evolutionary search over APR values (owner origin 2026-08-03; a candidate is only a vector of APR values, no agent behavior). Legal only as one preregistered procedure, with the key space, fitness, generation count and selection rule fixed before the first fit: one declared look, the single winner confirmed forward before any write. Fitness is the research runner's existing gates; writes are `ml_learned` through `config_history` with a human gate; features under integrity review are excluded (a search converges on a leak). Waits for a first book and a named parameter whose sensitivity is the question.
- Self-evolving agent harness (parked 2026-11-09): if checking landed work by hand becomes the bottleneck, build trajectory capture alone first; only then compare a failed run with a good one at the first step they differ, group failures by root cause and propose a rule change that must pass a quality and a no-regression gate. Scoring harness edits against a noisy signal stays not planned (section 9).
- A population of proposer agents (the README states the aim): variants of instructions, tools and settings, made by mutation, recombination or a model, compete on counted outcomes only, with fixed code doing the selection and every proposer, a model making variants included, blind to results (4.6); rejected variants are kept with their lineage; a second agent argues against each proposal. Each evaluation is a counted attempt. Parked until outcomes per proposer exist (4.4).

From the archived research notes (merged 2026-12-23):

- A second, conventional signal path (the paused v2.x chain, kept at `12518ef9d`) revived beside the measured one (a 2026-08-01 note in a deleted platform doc). It conflicts with the one-model, one-book principle and needs an owner word.
- A new conditioning label is added beside the existing one, never in place of it, so the two can be compared.
- Limit new exposure ahead of a scheduled event (a rate decision, an inflation or jobs release, a held name's earnings date), from a calendar dated by when each date was published.
- When judging how diversified holdings are, count how often they lose together in the worst sessions, which average correlation understates.
- A more complex combiner or model replaces a simpler one only if a comparison declared before the read shows it better on the same sessions; a tie keeps the simpler one. The comparison is counted like any other attempt.

From the idea inbox (merged 2026-12-24, deleted 2026-12-26; the disclosure and break test was captured 2026-10-28, the book-stage, survivorship and sequential items 2026-11-09, the first two are undated; earlier text `git show c28961cec:.planning/IDEAS.md`):

- One orthogonality or redundancy gate: the same operation (residualize, measure incremental value, threshold) recurs at the feature, regime, prediction and portfolio layers (partial IC, incremental R2, effective N from eigenvalues). Share only the math, as a Ring 0 module, never a service or governance contract. Waits until the regime substitution test and the portfolio effective-N work have both shipped real, proven implementations. Earlier text: `git show 483a90e2a:docs/research/unified-orthogonalization-layer.md`; the effective-N design, not to be re-derived: `git show eac9f6c6a:docs/research/archive/analog-engine-correlation.md`.
- Backpressure: watch queue depth, adjust concurrency, and under load drop 4h and 1d processing first to protect 1m and 5m latency. It was written to apply to whatever is live, whatever the tier; since audit A1 removed the streaming path, nothing live needs it (noted 2026-12-24).
- Disclosure and break test: drawdown and time under water per regime in the design section 5.2 table, and a preregistered structural-break test (CUSUM or sup-F) on each member's contribution series beside the decay alarm (UD-10). Regimes stay disclosure only (UD-07).
- Book report, beside the test and never feeding its verdict (from the phase 179 diagnostics): one-way turnover by year; net Sharpe at 1, 3, 5 and 10 bp round trip; Sortino, maximum drawdown, skew, kurtosis and hit rate; excess by year and by regime; contribution by name; reference books (equal weight long only, a static tilt); each member's next-year IC against its training IC; days with no weights. Save the daily weights before the freeze, so a later report never touches the verdict.
- Drift checks compare like with like: a window conditioned on the regime, so a regime change is not read as drift. Feature drift and performance drift are two alarms. One monitoring service with separate modules (distribution drift, IC, book health), not a service for each; a status moves only on new evidence, compared with the last measurement.
- Text or judgement-based context is an extra layer: a quantitative outage must not stop its ingestion, nor the reverse.
- Book-stage disclosure and live controls (from a model-validation primer and a quantfinance.ai architecture diagram the owner pasted, 2026-11-09): value at risk and expected shortfall with Kupiec and Christoffersen exceedance tests once a book has forward P&L; volatility forecasting (GARCH style) scales risk only and is not a feature source; live-side controls of the same stage (pre-trade limits, exposure checks and a kill switch), then transaction cost analysis once orders flow. The primer's allocation half is the equal-risk-contribution construction variant (ledger, 2026-11-03); its execution half (Almgren-Chriss, reinforcement learning) stays out, since at personal capital with extend-horizon holds fixed cost plus slippage is enough for the net-expectation gate.
- Survivorship bias measured, not assumed: with delisted names in raw and point-in-time membership (todo 600's entity work), run one family on survivors only and on full membership and report the IC difference. It sizes how much pre-2016 survivor-only results were inflated. The form: a third panel of current names only beside the point-in-time and constant-core panels, on whichever family runs first; a disclosure that counts no selection look as long as it never feeds StepM or a promotion, which that family's registration states.
- Sequential confirmation of a book on its forward span: group-sequential or always-valid (e-value) testing, so a book stops early when the evidence is strong or hopeless instead of waiting for a fixed power-dated date (E18 refuses a date more than 3 years out). It attacks forward calendar time. Autocorrelated P&L under the E17 HAC statistic is the difficulty; needs a study, a synthetic power check and a methodology ledger entry before any use. After the first counted test.

From archived plan stubs (moved here 2026-12-26; stubs at `git show 5c39a310b:docs/plans/archive/<name>`):

- Feature scoring beyond IC (2026-06-29): score a feature by its marginal contribution over existing members, shrink every persisted estimate for selection bias and check calibration; mutual information, IC decay half-life, out-of-sample R2 and cross-symbol breadth complement IC.
- Combination and decay (from the retired IC methodology, 2026-12-01; none of it is built): empirical-Bayes shrinkage of each member's IC toward a leave-one-out peer-group prior, accepted only if it predicts a future window better out of fold; compare IC-proportional weights against mean-variance weights with a condition-number limit and a fallback, under a governed comparison, shrinking before combining; a rolling member-IC monitor (`measure/monitoring.py`) that triggers a re-solve and has a recovery rule; IC split by gap (after an overnight or holiday break the return distribution differs). Under the adopted design each of these enters only as a counted, preregistered change.
- Data layer (2026-11-10): keep each vendor response as served with endpoint, parameters without the key, date header and sha256, and type a table only when something consumes it; a reference row carries its domain date, `available_at` with its basis, and `served_at`; point-in-time membership means listed on date d, never "has bars in the files"; tick data is out of scope, and a reduced copy was rejected because it can never be recomputed; the vendor day files match the code calendar and serve as a witness for historical sessions.

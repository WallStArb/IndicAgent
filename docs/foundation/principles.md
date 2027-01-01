# Renaissance Principles

**Version:** 4.1
**Status:** current
**Last Updated:** 2026-12-31

## Why These Principles

This is a passion project, built to learn real architecture and to last. The north star is Renaissance and Jim Simons: not the trading strategies but the discipline applied to every layer, from how things are named to how evidence is judged and a model is promoted or rejected.

[The twenty-two truths](north-star-truths.md) are the plain statement of what we believe about evidence; this file holds the working detail and how we design.

## Principles

- **Instrument everything.** No data point left uncaptured. If it happened, it should be measurable.
- **Let the system run.** Don't override data with intuition. Build the automation, then trust it.
- **Earn the right through proof.** Nothing gets capital without a pre-registered, adequately powered test on data no one has searched: the forward span after the vintage cutoff, one confirmation per frozen book. Results on searched data decide what spends that span; they are not proof. Shadow mode first, always. Before a new intelligence, decision or portfolio module is designed in detail, the price and volume system must produce a book that is selected, has positive net expectation and is confirmed on its own forward span; until then such modules and new data sources are named, not built. Saving a new source's files is allowed (owner 2026-12-25); loading or modelling them waits. Price bars are not a new source. The steps and their reasons: [how the system works](how-the-system-works.md). (Revised 2026-09-25 from "p < 0.05, sufficient N"; `docs/plans/2026-09-24-evidence-framework.md`, methodology-change-ledger E15.)
- **Segment where the sample can carry it.** An effect can hold in one regime and not another, so ask "under what conditions does this hold?" Each split cuts the sample and adds looks, so it is declared before the test, and it comes after correctness, cost and new information.
- **Degrade gracefully, adapt automatically.** Systems that require manual tuning are fragile. Build feedback loops that self-correct.
- **Data quality over model complexity.** Clean, complete data beats a smarter model on dirty data every time.
- **Never drop data that could contain signal.** Raw market data and conclusions are kept for good; derived data (features, IC scores) is a cache that can be rebuilt from raw, and it must earn its compute and storage. What may be removed, and how, is CLAUDE.md, "Research invariants".
- **Edge is discovered, not designed.** People propose candidate features across unrelated domains; measurement decides what predicts, and the S7 combiner weights members. A layer that needs a human to say which combinations matter is researcher bias built into the architecture.
- **One model, one book.** One forecast per (symbol, tf, bar) is the end state. Research tracks may shadow-measure on their own, but nothing goes live as a second book. Every new forecasting proposal states at creation how it feeds the single forecast and the single P&L; "we'll integrate it later" is the failure this blocks.
- **Adversarial review is a cadence, not a one-off event.** Proposals are all positive, and nobody's standing job is to argue for their death. Per corpus epoch, run a red-team pass: for each top-weighted predictor or new measurement mechanism, give the strongest argument that its result is an artifact (leakage, session mask, synthetic bars, selection pressure, crowding, estimator bias) and a cheap test that would kill it. Run the cheap tests at once; file the rest.
- **Empirical over theoretical.** A result is trusted because it was measured with a documented, pre-registered method, not because the mechanism is intuitive.
- **Resist overfitting.** Every gate exists to catch a model or feature that memorized the past instead of learning something real. Counting every look, Romano-Wolf StepM over all of them, refusing underpowered tests, one confirmation on unsearched data and control columns that are never book members are load-bearing controls, not optional ceremony — skipping one to ship faster reintroduces exactly the failure mode the gate was built to catch. Walk-forward fitting sets a book's member weights; it is not a promotion gate.

## Design Decision Frame

When making architectural decisions, think as a council of senior engineers at a fund like Renaissance Technologies: absolute rigor, with data integrity first. The binding DAG invariants and the Done-Coding SOP are in root `CLAUDE.md`, which wins over this file; the order of thinking (question, delete, simplify, accelerate, automate) is `musk-5-step-process.md`.

### Components

- **Modules behind a defined interface.** A new capability is a new module that conforms to an existing interface (a kernel, a family, a writer), with no change to core infrastructure. If one change needs three components touched, the boundary is in the wrong place.
- **One job each.** Every component has one clear responsibility, coordination is separate from computation, and each service can be deployed, scaled and fail on its own. Dependencies flow inward, never in circles.
- **Coupled by records, not by calls.** Services meet at tables and topics, never by calling each other (the one exception is in CLAUDE.md, "DAG Invariants": read APIs, and requests to the service that owns a record). A stage can then fail, rerun and resume without the next one knowing.
- **Compute, persistence and transport are separate.** A compute component never persists its own output rows; a dedicated writer does. It may read the database for its own inputs. Each table has the writers `layer-map.md` names and no others.
- **The DAG is the architecture.** Data moves in one direction, with no shortcut that hides a coupling. Execution order is derived from declared inputs and outputs, and a cycle is an error at startup; a hand-kept startup list breaks when the next component arrives.
- **Schema is the contract.** Components exchange explicit schemas. "Pass a dict and hope the fields match" fails silently; a changed schema must fail loudly at the boundary.
- **Complete emission.** What a component writes is complete and usable as written. A gate belongs upstream of the write, not in a later enrichment step.
- **Fail loudly.** No swallowed exception, no default value that hides an error, no stale cache served as fresh. Services report their own health (`BaseDaemon`, the auditors); restarts belong to systemd.
- **Async I/O.** All I/O is async; a blocking call in the hot path is an architectural defect.
- **Efficiency with simplicity.** The most efficient system is one that can be understood, debugged and extended. Optimize the bottlenecks and keep the rest obvious. Compute and long-term maintenance are design inputs: saving 10 ms by doubling the maintenance is not a win.
- **Automate manual tasks.** Any task done by hand more than once is a candidate. Humans set policy; systems execute it.

### Code

- **Simple over clever.** Code is read more often than written. Write the obvious form.
- **Names.** One definition per term (`glossary.md`), one `snake_case` concept name from which every layer's name is derived (`naming-system.md`). A variable says what the thing is: `active_contracts`, not `items`, `data`, `values` or `temp`.
- **No magic numbers.** Tunable numbers live in the Adaptive Parameter Registry (`adaptive-parameter-registry.md`, with its list of what stays in code).
- **Comments say why.** Code shows what. A comment gives the reason, the rejected alternative or the failure it guards against.
- **One responsibility per function.** A function that does two things is split.
- **Abstract on the second case.** One implementation is a concrete class. Extract the shared form when a second real case exists.
- **Scripts explain themselves.** A script has a docstring with its usage and answers `--help`.

### Hygiene

- Generated files are not committed; a temporary file is removed before the work moves on.
- Nothing writes runtime state or logs under `.git/`; logs go to `logs/`.
- Dead code is deleted, not commented out; git history keeps it.
- A merged worktree is removed (rules for what may be removed: root `CLAUDE.md`, "Cleanup").
- When an algorithm is being improved, change one thing at a time, or the cause of a difference is unknown.
- A doc is fixed in the commit that changes what it describes (`documentation-system.md`).

Before committing to a design, ask the questions in root `CLAUDE.md`, "Design mindset", and two more: is this reusable or a one-off that will be copied, and what breaks if it is wrong?

**See also:** `eac9f6c6a:docs/research/archive/renaissance-01-simons-principles.md` for the full Jim Simons research and distilled trading-system principles.

## Laws We Guard Against

| Law | What it says | Guardrail | Sign it is being broken |
|---|---|---|---|
| Pareto | 80% of results come from 20% of the features; the rest is debt | Find the 20% that matters, cut the rest | Unused features pile up |
| Goodhart | A measure that becomes a target stops being a good measure | Track outcomes, not output | Metrics improve and nothing else does |
| Sturgeon | 90% of everything is poor, and AI makes that 90% cheaper to produce; it lowered the cost of building, not the cost of being wrong | Earn promotion through proof | Whatever AI generates gets promoted |
| Conway | A system copies the communication structure of those who build it | Single responsibility, one-way data flow | Tangled code, circular dependencies |
| Kidlin | A problem written down clearly is half solved | Write the problem before the solution | Solutions to unclear problems |
| Brooks | Adding hands to a late project makes it later; AI amplifies the way you work and does not repair it | Fix the process before automating it | Automation speeds up a mess |

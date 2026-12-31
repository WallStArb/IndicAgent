# Renaissance Principles

**Version:** 4.0
**Status:** current
**Last Updated:** 2026-12-31

## Why These Principles

This platform is a passion project — built to learn real architecture, apply new ideas, and improve by doing. The goal is not to ship features fast. The goal is to build something foundational: a platform rooted in institutional rigor that can be extended to other domains, other instruments, other forms of intelligence.

The north star is Renaissance Capital and Jim Simons. Not the trading strategies — the thinking. Renaissance succeeded not because they had better data or more compute, but because they applied mathematical discipline to every layer: how they named things, how they modeled signals, how they evaluated evidence, how they promoted or rejected a model. The vocabulary was the model. The rigor was total.

That discipline is what this project tries to internalize. Every design decision, every rename, every new principle is a chance to understand more deeply — and that understanding compounds. The platform gets better as the builder gets better. They are the same system.

The principles below follow directly from that. [The twenty-two truths](north-star-truths.md) are the plain statement of what we believe about evidence; this file holds the working detail and how we design.

## Principles

- **Instrument everything.** No data point left uncaptured. If it happened, it should be measurable.
- **Let the system run.** Don't override data with intuition. Build the automation, then trust it.
- **Earn the right through proof.** Nothing gets capital without a pre-registered, adequately powered test on data no one has searched: the forward span after the vintage cutoff, one confirmation per frozen book. Results on searched data decide what spends that span; they are not proof. Shadow mode first, always. Before a new intelligence, decision or portfolio module is designed in detail, the price and volume system must produce a book that is selected, has positive net expectation and is confirmed on its own forward span; until then such modules and new data sources are named, not built. The steps and their reasons: [how the system works](how-the-system-works.md). (Revised 2026-09-25 from "p < 0.05, sufficient N"; `docs/plans/2026-09-24-evidence-framework.md`, methodology-change-ledger E15.)
- **Segment relentlessly.** A rule that works globally is weaker than one that works in a specific regime. Always ask: "under what conditions does this hold?"
- **Degrade gracefully, adapt automatically.** Systems that require manual tuning are fragile. Build feedback loops that self-correct.
- **Data quality over model complexity.** Clean, complete data beats a smarter model on dirty data every time.
- **Never drop data that could contain signal.** Storage is the cheapest thing we own. Raw market data and conclusions are kept for good; derived data (features, IC scores) is a cache that can be rebuilt from raw. What may be removed, and how, is CLAUDE.md, "Research invariants".
- **Edge is discovered, not designed.** The researcher's job is to produce candidate features across orthogonal domains — not to define what combinations constitute a tradeable edge. Measurement arbitrates what predicts. The measurement discovers confluence and the S7 combiner weights members. Any layer that requires a human to define which feature combinations matter is a researcher bias encoded in architecture. Renaissance found thousands of features with IC 0.02-0.06 each and let one model combine them — no individual feature was the insight. The aggregate was.
- **One model, one book.** One forecast per (symbol, tf, bar) is the end state. PrecedentEngine scores and confluence predictors are *inputs* to one combined forecast, never parallel forecasts with separate consumers. Research tracks may shadow-measure independently, but nothing goes live as a second book; discrete events and portfolio positions ultimately settle into the same accounting. Every new forecasting proposal must state at creation how it feeds the single forecast and the single P&L — "we'll integrate it later" is the failure mode this principle exists to block. Medallion's under-appreciated property was the opposite of proliferation: a single integrated model, everything competing inside one framework. (Promoted 2026-07-03 from `eac9f6c6a:docs/research/archive/intel-11-dual-system-discrete-vs-portfolio.md`, per the intel-10/11 review R3, `483a90e2a:docs/research/fable-2026-07-03-intel10-11-review.md`.)
- **Adversarial review is a cadence, not a one-off event.** Selection machinery (look counting, StepM, the forward confirmation, control columns) is symmetric on evidence, but proposal flow is all-positive — people and models propose predictors and designs; nobody's standing job is arguing for their death. Per corpus epoch, run a red-team pass: for each top-weighted predictor (or newly-shipped measurement mechanism), produce (a) the strongest available argument its IC/result is an artifact (leakage, session mask, synthetic bars, selection pressure, crowding, an estimator bias), and (b) a concrete cheap test that would kill it. File the tests as todos; run the cheap ones immediately. This project's own track record is the evidence for adopting it: three real, corpus-wide bugs (the EIC-04 eligibility gate miscount, the alpha_events long-short imbalance, and the ic_sharpe stride/window-density bias) were all found by exactly this posture — refusing to accept a "confirmed" result at face value — not by building more. (Promoted 2026-07-12 from a since-closed todo, sourced from `docs/research/fable-2026-07-07-renaissance-layer-refinements.md` §11 G-3.)
- **Empirical over theoretical.** A result is trusted because it was measured against live or historical data with a documented method, not because the math looks right on paper or the mechanism is intuitive. Every "DEAD" and "confirmed" verdict in this project's research track (see `.planning/STATE.md`) traces to a pre-registered measurement, not a plausibility argument.
- **Resist overfitting.** Every gate exists to catch a model or feature that memorized the past instead of learning something real. Counting every look, Romano-Wolf StepM over all of them, refusing underpowered tests, one confirmation on unsearched data and control columns that are never book members are load-bearing controls, not optional ceremony — skipping one to ship faster reintroduces exactly the failure mode the gate was built to catch. Walk-forward fitting sets a book's member weights; it is not a promotion gate.

## Design Decision Frame

When making architectural decisions, think as a council of senior engineers at a fund like Renaissance Technologies: absolute rigor, with data integrity first. The binding DAG invariants and the Done-Coding SOP are in root `CLAUDE.md`, which wins over this file; the order of thinking (question, delete, simplify, accelerate, automate) is `musk-5-step-process.md`.

### Components

- **Modules behind a defined interface.** A new capability is a new module that conforms to an existing interface (a kernel, a family, a writer), with no change to core infrastructure. If one change needs three components touched, the boundary is in the wrong place.
- **One job each.** Every component has one clear responsibility, coordination is separate from computation, and each service can be deployed, scaled and fail on its own. Dependencies flow inward, never in circles.
- **Coupled by records, not by calls.** Services meet at tables and topics, never by calling each other (the one exception is CLAUDE.md, DAG invariant 5: read APIs, and requests to the service that owns a record). A stage can then fail, rerun and resume without the next one knowing.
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

**The decision heuristics (ask these before committing to a design):**

1. Would this survive 10x data volume without redesign?
2. Where does complexity live — is it in the right layer?
3. What fails silently here, and how would we know?
4. Is this reusable, or is it a one-off that will be copy-pasted?
5. What is the blast radius if this is wrong?
6. Does the DAG still hold after this change?

**See also:** `eac9f6c6a:docs/research/archive/renaissance-01-simons-principles.md` for the full Jim Simons research and distilled trading-system principles.

## The Mindset

- **Rigor over intuition.** Measure, instrument, and verify. Assumptions are liabilities.
- **Compounding quality.** Every refinement makes the next one easier. Shortcuts break that chain.
- **Ruthless simplicity.** Complexity is a cost paid forever. Remove it before it calcifies.
- **Bias awareness.** Hidden assumptions in data pipelines are the most dangerous kind of bug — they produce wrong answers silently.
- **Correct before clever, simple before comprehensive.**

## Laws We Guard Against

| Law | What it says | Guardrail | Sign it is being broken |
|---|---|---|---|
| Pareto | 80% of results come from 20% of the features; the rest is debt | Find the 20% that matters, cut the rest | Unused features pile up |
| Goodhart | A measure that becomes a target stops being a good measure | Track outcomes, not output | Metrics improve and nothing else does |
| Sturgeon | 90% of everything is poor, and AI makes that 90% cheaper to produce; it lowered the cost of building, not the cost of being wrong | Earn promotion through proof | Whatever AI generates gets promoted |
| Conway | A system copies the communication structure of those who build it | Single responsibility, one-way data flow | Tangled code, circular dependencies |
| Kidlin | A problem written down clearly is half solved | Write the problem before the solution | Solutions to unclear problems |
| Brooks | Adding hands to a late project makes it later; AI amplifies the way you work and does not repair it | Fix the process before automating it | Automation speeds up a mess |

## What These Principles Reject

- Clever code that requires a comment to understand.
- Abstractions added "for future flexibility" that don't serve a current need.
- Manual steps in critical paths (deploys, contract rolls, model promotion).
- Any component that does both compute and persistence.
- Hardcoded values where configuration belongs.
- Operational caution applied to a learning system — fail fast, learn, improve.

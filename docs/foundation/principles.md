# Renaissance Principles

**Version:** 3.4
**Status:** current
**Last Updated:** 2026-12-26

## Why These Principles

This platform is a passion project — built to learn real architecture, apply new ideas, and improve by doing. The goal is not to ship features fast. The goal is to build something foundational: a platform rooted in institutional rigor that can be extended to other domains, other instruments, other forms of intelligence.

The north star is Renaissance Capital and Jim Simons. Not the trading strategies — the thinking. Renaissance succeeded not because they had better data or more compute, but because they applied mathematical discipline to every layer: how they named things, how they modeled signals, how they evaluated evidence, how they promoted or rejected a model. The vocabulary was the model. The rigor was total.

That discipline is what this project tries to internalize. Every design decision, every rename, every new principle is a chance to understand more deeply — and that understanding compounds. The platform gets better as the builder gets better. They are the same system.

The principles below follow directly from that.

## Principles

- **Instrument everything.** No data point left uncaptured. If it happened, it should be measurable.
- **Let the system run.** Don't override data with intuition. Build the automation, then trust it.
- **Earn the right through proof.** Nothing gets capital without a pre-registered, adequately powered test on data no one has searched: the forward span after the vintage cutoff, one confirmation per frozen book. Results on searched data decide what spends that span; they are not proof. Shadow mode first, always. The steps and the reason for each: [How an idea is tested](../../README.md#how-an-idea-is-tested). (Revised 2026-09-25 from "p < 0.05, sufficient N"; `docs/plans/2026-09-24-evidence-framework.md`, methodology-change-ledger E15.)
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

When making architectural decisions, think as a council of senior engineers at a fund like Renaissance Technologies. Approach problems with absolute rigor, treating the codebase as a complex, highly efficient system where data integrity is paramount.

**The frame, applied:**

- **Ruthlessly eliminate unnecessary complexity.** Complexity is a cost paid forever. Remove it before it calcifies into convention.
- **Prioritize clean data flow.** Every stage in the pipeline has exactly one job. Data moves in one direction. No shortcuts that create hidden coupling.
- **Guard against hidden biases and edge-case failures.** Silent failures — wrong-type defaults, stale cache hits, swallowed exceptions — are more dangerous than loud ones. Design so failures surface.
- **Component reuse over duplication.** Three similar implementations is a signal to extract a shared abstraction. But do not abstract prematurely; wait until the pattern is proven.
- **Modularity.** Every component is a self-contained unit with a single clear responsibility. Dependencies flow inward, never in circles.
- **Microservices over monoliths.** Each service owns exactly one role. Deploy, scale, and fail independently.
- **Separation of concerns is non-negotiable.** Compute is separate from persistence. Transport is separate from state. Coordination is separate from computation.
- **Well-structured DAGs for all data pipelines.** The DAG is the architecture. Violating it means the system can no longer be reasoned about correctly.
- **Highly optimized async patterns.** All I/O is async. Blocking calls in the hot path are architectural defects.
- **Balance efficiency with simplicity.** The most efficient system is one that can be understood, debugged, and extended. Optimize the bottlenecks; keep everything else obvious.
- **Compute costs and long-term maintenance are design inputs.** A feature that saves 10ms but doubles maintenance burden is not a win.
- **Ruthlessly automate manual tasks.** Any task performed by hand more than once is a candidate for automation. Humans set policy; systems execute it.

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

## What These Principles Reject

- Clever code that requires a comment to understand.
- Abstractions added "for future flexibility" that don't serve a current need.
- Manual steps in critical paths (deploys, contract rolls, model promotion).
- Any component that does both compute and persistence.
- Hardcoded values where configuration belongs.
- Operational caution applied to a learning system — fail fast, learn, improve.

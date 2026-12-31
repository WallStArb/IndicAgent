---
objective: O4
gate: "the 442 read is done"
priority: P2
filed: 2026-12-23
source: owner 2026-12-23; platform-blueprint.md sections 11 and 12
claimable: false
---

# Platform component designs (documents only)

Owner wish: design how an idea becomes a strategy that the trading and portfolio services act on. Blueprint decisions 5
(risk and compliance gate, designed now) and 7 (platform step is the phase after the 442 read, design running now).

Documents only; no module, table or service. `docs/foundation/principles.md` ("Earn the right through proof") bars portfolio modules before a book passes.

- [ ] Components listed in blueprint section 12, in its order; the book card is todo 825 and the cost model todo 437.
- [ ] Uses the single source of truth from todo 826, not a parallel document set.
- [ ] After the 442 read, propose the platform phase for `ROADMAP.md`.
- [ ] One generalized, versioned parameter design (owner 2026-12-23), covering objectives, risk, portfolio, book and operational settings, each tagged with who may change it and how:
  - mandate (capital, return objective, maximum drawdown, shorting, leverage, horizon): owner only.
  - risk and portfolio (volatility target, position and gross limits, correlation and capital rules): guarded, owner approves a loosening.
  - edge-bearing (holding period, entry and exit, weights, thresholds, selection costs): frozen with the book; a change is a declared, counted test and a new book version.
  - operational (timeouts, retries, freshness): APR, free with history.
  Outcomes are stored against the parameter versions in force. Extend APR; no second store.

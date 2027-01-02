---
objective: O4
gate: "the next book's counted read (rule C)"
priority: P2
filed: 2026-12-23
source: owner 2026-12-23; platform-blueprint.md sections 11 and 12
claimable: false
---

# Platform component designs (documents only)

Absorbs 769.

## What it gets us

Owner wish: a design for how an idea becomes a strategy that the trading and portfolio services act on.

## Order and gates

- After the next book's counted read (rule C, `PRIORITIES.md`). Owner decisions 5 (risk and compliance gate, designed now) and 7 (platform step is the phase after
  the read, design running now), in `docs/ideas/platform-blueprint.md` section 11.
- Documents only; no module, table or service. `docs/foundation/principles.md` ("Earn the right through proof") bars
  portfolio modules before a book passes.
- Do not start a second document set: revise `docs/ideas/platform-blueprint.md`, the single source (todo 826 work, now
  in [827](../pending/827-project-housekeeping.md)).

## Done when

One design per blueprint component, no second document set.

## Open

- [ ] Component designs still to write, in the order of blueprint section 12: book card and freeze record (the old todo
      825, whose field list is in 745; blueprint sections 6 and 8); sealed forward run; cost model
      ([437](../pending/437-first-cut-cost-model-commission-and-spread.md));
      gate; accounting; orders and broker; portfolio; evaluation; API, gateway and identities; bus topics; live path.
- [ ] After that read, propose the platform phase for `ROADMAP.md`.
- [ ] One generalized, versioned parameter design (owner 2026-12-23), covering objectives, risk, portfolio, book and
      operational settings, each tagged with who may change it and how. Outcomes are stored against the parameter
      versions in force. Extend APR; no second store.
  - mandate (capital, return objective, maximum drawdown, shorting, leverage, horizon): owner only.
  - risk and portfolio (volatility target, position and gross limits, correlation and capital rules): guarded, owner
    approves a loosening.
  - edge-bearing (holding period, entry and exit, weights, thresholds, selection costs): frozen with the book; a change
    is a declared, counted test and a new book version.
  - operational (timeouts, retries, freshness): APR, free with history.

Old text: `git show fe1ec86f3:.planning/todos/deferred/834-platform-component-designs-docs-only.md`.

## From 769: session calendar as data, nullable trade_count and vw

Two items left open when todo 600 closed. Their gate (the first counted answer) is met. Both touch `ohlcv_raw`; the
note comes before any migration.

- [ ] A short design note states the calendar source of truth (the vendor session calendar held as data, not derived in
      code, so the audits and the raw capture read one source) and the column change (`trade_count` and `vw` as nullable
      raw columns so no vendor answer is dropped, raw capture rule 528), with the migration number and its test.
- [ ] The migration itself is follow-on work, outside this documents-only todo.

Old text: `git show fe1ec86f3:.planning/todos/deferred/769-session-calendar-as-data-nullable-trade-count-vw.md`.

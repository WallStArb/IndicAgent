---
objective: O4
gate: "a frozen book exists (phase 188, todo 745)"
priority: P2
filed: 2026-10-09
source: Alpaca integration pilot, Workstream B (docs/plans/archive/2026-10-09-alpaca-integration-pilot.md)
---

# Execution mechanics on paper and the measured cost of fills

Absorbs 855.

## What it gets us

A validated order path before any book routes an order, and the one number no backtest holds: realized slippage and
auction fill cost on our own flow. Paper only, zero canonical writes, no capital.

## Done when

Paper orders give measured fills, auctions included. The pilot's B2 criteria pass (terminal states, no orphans,
idempotent reconnect), and the instrumentation spec is a doc until a client build phase consumes it.

## Paper lifecycle and slippage

Bounds fixed by the preregistration: at most 20 orders, 1 share each, over 5+ names, all flat by EOD.

- [ ] Place, replace, cancel on paper; every order reaches a terminal state; zero orphaned open orders at EOD.
- [ ] Reconnect mid-lifecycle without duplicate orders (idempotency by `client_order_id`, exercised at least once).
- [ ] Every order record carries book decision id, decision-time mid, transmit time, fill time, fill price; realized
      slippage = fill price vs decision-time mid. The definition is fixed before the first measurement and is not
      redefined after it.
- [ ] Implement `run()` in `scripts/ops/alpaca_paper_lifecycle.py`: today it is a stub ending in
      `SystemExit("run: the measured protocol needs an open market; see the todo")`, so only `stage`, `check` and
      `status` work. Follow the file docstring and `docs/plans/2026-11-01-own-flow-slippage-instrumentation.md`
      (RUN_NAMES, IEX quote midpoint recorded before transmit, every order polled to a terminal state, leftovers
      cancelled, `slippage_bps` unchanged), then run it on a session day before 16:00 ET, then `check`. No measured
      order has been placed (0 of 20 used; ledger `data/scratch/alpaca-paper/orders.jsonl`).

Traps found in staging (2026-11-01, recorded in the spec): off-hours orders queue in `accepted` and refuse replace
(422); the open-orders list lags a cancel by seconds to minutes, so settle before asserting; client-order-id lookup is
the `orders:by_client_order_id` endpoint (a filter on the list endpoint is silently ignored). Decision-time mid is the
IEX mid, not SIP, because the paper account's licensed feed is IEX (SIP latest quotes 403).

Old text: `git show fe1ec86f3:.planning/todos/deferred/522-alpaca-execution-mechanics-shadow.md`.

## From 855: what an auction fill costs

Ledger 2026-12-19a charges a market-on-open book the open-window quoted half-spread, which an auction fill does not pay.
It bears on every daily book's promotion; no test statistic changes. Lead ruling 2026-12-25: keep the half-spread, file
nothing, so 2026-12-19a applies to 442 unchanged. The argument and what an amendment must meet:
[price and time ideas](../../../docs/ideas/2026-12-25-price-time-ideas.md), "Auction fills are costed with the wrong
model". The published impact is not clearly cheaper except for NYSE names (4 to 6 bp, against about 12.5 to 19 bp at
$25k and a 17.4 bp median half-spread). Draft ledger text if revisited: `logs/lead/855-ledger-DRAFT-1225.md`. Outside
sources: [Goyal, Jegadeesh and Wu](https://jfqa.org/wp-content/uploads/2026/01/25551_Price_Impact.pdf), Table 5;
[Alpaca order docs](https://docs.alpaca.markets/us/docs/orders-at-alpaca) for `opg` (routed to the primary exchange,
rejected 9:28 to 19:00 ET, unfilled cancelled, no fractional orders, whole-share `opg` marked "contact the sales team").

Revisit only with live auction fills or a dated size figure per name. Replacing the charge loosens a promotion gate and
needs the owner. Paper fills are not the live auction fills that ruling asks for.

- [ ] If revisited: a dated size figure per name, the account's `opg` access, live verification orders (owner step), fee
      rates (todo 437), the stored-open read.

Old text: `git show fe1ec86f3:.planning/todos/deferred/855-auction-fill-cost-for-daily-books.md`.

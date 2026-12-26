---
objective: O1
status: pending
priority: P1
filed: 2026-12-25
source: edge seat finding 2026-12-25; lead "open one todo", rule before the 442 read
claimable: false
---

# What an auction fill costs, ruled before the 442 read

## Why

Ledger 2026-12-19a charges a market-on-open book the open-window quoted half-spread, which an auction fill does not pay.
It bears on every daily book's promotion, 442 included. The argument, the scale and what an amendment must meet are in
[price and time ideas](../../../docs/ideas/2026-12-25-price-time-ideas.md), "Auction fills are costed with the wrong
model". The half-spread stays until an amendment is filed. No test statistic changes.

## Build items

Not started; the lead assigns them.

- [ ] Order size and impact term fixed numerically: size from a declared capital and the book's largest trades, the
      coefficient, its source, its band, the volatility estimator, and a cap on share of auction volume.
- [ ] Stored-open error against the official opening print, weighted by the book's trades. It reads the book's weights,
      so it is declared as its own read before it runs, with an upper bound for years without official opens.
- [ ] Auction routing and fills verified; missed and non-auction fills charged the half-spread.

Then the ledger amendment, independent review and the owner's yes (it loosens a promotion gate), all before the 442
result is read. If they are not ready by then, the registered half-spread rule applies to 442.

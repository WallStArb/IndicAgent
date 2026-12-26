---
objective: O1
gate: "live auction fills or a dated size figure per name; loosening the charge needs the owner"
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

## Drafted 2026-12-25 (not filed)

**Recommendation: keep the half-spread; file nothing.** The published auction impact is not clearly cheaper: at $25k,
Small-stock coefficients give about 12.5 bp for an equal NYSE and Nasdaq mix, and Micro coefficients, which apply while
we cannot date a name's size, about 19 bp, against 17.4 bp at the median name and 32.7 at p75. It is cheaper mainly for
NYSE names (4 to 6 bp). All of this must be filed before the 442 result is read, or the registered half-spread applies to
442.

Ledger text, kept in case this is revisited: `logs/lead/855-ledger-DRAFT-1225.md` on the primary host. Outside sources: opening-auction impact from
[Goyal, Jegadeesh and Wu](https://jfqa.org/wp-content/uploads/2026/01/25551_Price_Impact.pdf) (December 2025), Table 5;
[Alpaca order docs](https://docs.alpaca.markets/us/docs/orders-at-alpaca) for `opg` (routed to the primary exchange,
rejected from 9:28 to 19:00 ET, unfilled orders cancelled, no fractional orders, whole-share `opg` marked "contact the
sales team").

What each answer does:

| | 442 | Daily-book route |
|---|---|---|
| Either | Part C, statistic, selection and counts unchanged | Power blocks a second book first (todo 847) |
| Replace the charge | Nothing until they are met. Promotion at the open also needs a costed attempt on `book_eligible` with a certificate and a shrunk-gross method (ledger 2026-12-23b). On the scale table in the price and time ideas it helps only a very slow forecast or an NYSE-heavy book | Unchanged: the price-only screen stays at or under its cost |
| Keep it (recommended) | The open half-spread stands; what is left is close execution or a slower book | Same |

## Open items

- [x] Lead ruled 2026-12-25: keep the half-spread; nothing filed, so ledger 2026-12-19a applies to 442 unchanged.
      Revisit only with live auction fills or a dated size figure; replacing loosens a promotion gate and needs the
      owner.
- [ ] If revisited: a dated size figure per name, the account's `opg` access, live verification orders (owner step),
      fee rates (todo 437), the stored-open read.

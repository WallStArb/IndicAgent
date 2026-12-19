# Leveraged and inverse ETF pairs: short both legs and harvest the decay

**Status:** Idea, 2026-12-10. Owner origin: the owner ran a strategy that stayed short equal dollars of a long leveraged ETF and its inverse mirror, rebalanced daily at a fixed time. Nothing is queued or built; the data checks are in todo 766, the preregistration skeleton is `docs/plans/2026-12-10-leveraged-etf-pair-decay-prereg-skeleton.md`. The membership facts below were measured 2026-12-10 and not rechecked 2026-12-19.

## The behavior

A daily-reset fund with leverage L (negative for an inverse fund) compounds L times each day's index return. Over a span its log growth is about `L * r_index - (L^2 - L) / 2 * sigma^2`, so every such fund loses to the variance drag, the inverse funds more than the long ones at the same |L|. A long 3x fund and a -3x fund on the same index both decay towards zero in a choppy market, which is the effect the strategy sold.

## First question to settle on paper (derived, not measured)

With exactly opposite daily returns and an equal-dollar short in both legs reset every day, the first-order daily PnL is `-D * (r_bull + r_bear)`, which is zero before fees and tracking error. Equal-dollar daily rebalancing therefore cancels the drag it is meant to capture, and the return would come from something else:

- a rebalance time that differs from the funds' own reset (the funds reset at the close; a fixed intraday rebalance time holds an exposure that is not the fund's reset exposure);
- tracking error and creation or redemption effects at the close;
- a hedge ratio that is not equal dollars (for example a 3x leg against a 2x leg, or shares held fixed between rebalances, where the drag accumulates);
- borrow rebate and the financing side, which this system does not hold.

The owner's actual rule (rebalance time, leg ratio, pair list, holding rule) decides which of these applies. Write it into the preregistration before any real-data read.

## Fit with the system

- Universe: the stage 2 membership table holds TQQQ, SQQQ, UPRO, SPXU, SPXS, SOXL, SOXS, FAS, FAZ, TNA, LABU, LABD, TMF, TMV, UVXY and SVXY with ETF rows, but several stop well before the fund did (SQQQ at 2021-12), and the ETF rows of SDS and TZA look missing. Todo 766.
- Tags: the instrument tag registry has no leverage, inverse or pair-partner tag; the claim belongs there, set by a human row, never a hardcoded list.
- Executable returns: a fixed rebalance time needs the intraday clock; the kernel's market-on-open entry does not apply, so the entry and exit prices come from a declared bar time (5m or 15m) through the research kernel.
- Costs gate promotion, not the search, but this strategy is cost dominated: the short side needs borrow cost and availability, which the system does not hold (no data, so a net-of-cost promotion cannot be judged until it exists). Hard-to-borrow names and the pairs' delistings (survivorship in both directions) need disclosure.
- Holding horizon: a daily-rebalanced pair is high turnover. The owner's standing preference is to extend the horizon, so the test should include weekly and monthly rebalance variants of the same pair.
- Risk the test must show: the loss from a sustained one-way move when the shorts are not reset, a reverse split (these funds reverse split often), and a terminal event (a fund liquidation).

## Next

1. Todo 766 (data checks and the tag), then the owner's rule written as a preregistration.
2. Register as a family in `docs/ideas/2026-12-04-post-sweep-hypothesis-queue.md` once the preregistration exists; it counts against the budget like any other.

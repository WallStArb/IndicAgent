---
objective: O1
status: pending
priority: P3
filed: 2026-12-22
source: senior dev 7fbee6, todo 736 item (b), lead 29586f ruling 2026-12-22
claimable: true
---

# short_interest_source: order the read by ticker as well

End state: `src/intelligence/research/short_interest_source.py` reads versions in a total order, so two tickers mapped to one symbol on a settlement date can no longer tie in Postgres order.

Why: the read orders by `te.symbol, s.settlement_date, s.available_at, s.capture_id`. Two tickers whose Massive spans hold the same symbol on a settlement date, with the same availability and capture, tie, and Postgres may return them in either order; the panel's value for that symbol then depends on the plan. The count on 2026-12-13 was 0 overlapping spans, so no row is affected today, and the order is wrong the day one appears. `scripts/research/short_interest_nolook_probe.py` counts the tied keys once the table holds the captures.

Scope, checkable:

- [ ] Add `s.ticker` as the last `ORDER BY` key (after `s.capture_id`); the rule for which ticker's value the panel keeps on a tie is stated in the docstring (the later sorts last, so the kernel keeps the last version; decide and test it).
- [ ] A fixture test with two tickers on one symbol, same settlement date, availability and capture: the result is identical for both input orders.
- [ ] The query text is part of a pinned closure only if a fingerprinted run imports the module: measure the closure with `src.core.code_identity.import_closure` first and land after the run quiets (no edit while a fingerprinted run is live).

Gates: `tools/lint_env_check.sh`; `tests/unit/research/` tests of the source; one independent review round only if the closure measure shows a live run imports it.

## State 2026-12-23 (senior dev 332de5, claim released at a context clear)

Built, not landed: `origin/wip/824-short-interest-order` (7e2f46420), full gate passed, coverage waiver
`src/intelligence/research/short_interest_source.py:27`. The closure measure: it moves the persistent StepM hash
(cb9f083894cd) and the three ic_measure job keys, so it lands with todo 457 after the 442 counted read, with a gate
rerun at the landing head (lead ruling).

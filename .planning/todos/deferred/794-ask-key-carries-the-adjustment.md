---
objective: O1
gate: "the 20-name fill of ledger 2026-12-17e has run (the nightly change it needs has landed)"
priority: P2
filed: 2026-12-17
source: ledger 2026-12-17e, opus review finding M2 (0f15f1); lead ruling 2026-12-17
claimable: false
---

# The ask key carries the adjustment (migration 581 column and view)

Not claimable until the nightly ask follows the cutover record (ledger 2026-12-17e) has landed and the 20-name fill has run.

The resume rule of `ops_bar_nightly.py` (`_COMPLETE_ASKS_SQL`) keys on symbol, timeframe, source and route. Migration 581 gives `ohlcv_request` and the
`ohlcv_ask_current` view no adjustment column, and `route` is the feed name (`SIP`, constrained to `^[A-Z_]{2,16}$`, read by universe membership). So a
window answered `split` and a window answered `none` look the same to `--skip-complete`. Stopgap in the 2026-12-17e landing: `--skip-complete` refuses,
naming the symbols, any name that holds a cutover record, and `--as-traded` refuses `--skip-complete`.

Done when: a migration adds an `adjustment` column to `ohlcv_request`, the view groups and exposes it, the leaf writes it, the resume rule compares it, the
stopgap refusals are removed with their tests, and a history re-ask with `--skip-complete` of a cut-over name skips only windows answered as traded.

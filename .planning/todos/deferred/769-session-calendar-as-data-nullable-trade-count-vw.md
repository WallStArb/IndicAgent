---
objective: O1
status: deferred
gate: "the first counted answer"
priority: P3
filed: 2026-12-11
source: todo 600 closure (fa616a, lead 2026-12-11)
---

# Session calendar as data; trade_count and vw as nullable raw columns

## What

Two items left open when todo 600 closed: (1) the vendor session calendar held as data, not derived in code, so the audits and the raw capture read one source; (2) `trade_count` and `vw` kept as nullable raw columns so no vendor answer is dropped (raw capture rule 528). Needs a design note before any migration; both touch ohlcv_raw, so not before the first counted answer.

## Done when

- A short design note states the calendar source of truth and the column change, with the migration number and its test.

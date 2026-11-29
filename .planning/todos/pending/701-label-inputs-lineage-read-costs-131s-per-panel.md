---
status: pending
objective: O1
priority: P1
filed: 2026-11-29
source: lead 3d, measured on IC sweep dry run A of run be3a2921 (2026-11-29)
owner: lead
claimable: false
---

# The label inputs' rule-version read costs 131 s per 50-name panel

## What

`load_label_inputs` (`src/intelligence/bars/label_inputs.py`, `_D2_LINEAGE_SQL`) asks
`SELECT DISTINCT rule_version FROM canonical_bar_lineage` for each panel's symbols and span. That
view computes, for every canonical bar, the split scale (a lateral over `corporate_action_current`)
and the matching raw row (a join over `ohlcv_raw` with `ohlcv_request` or `ohlcv_load`). The query
uses neither: `rule_version` comes from the `bar_content_digest` lateral alone.

Measured on dry run A (pg_stat_statements, 2026-11-29 08:00Z): 208 calls, mean 131 s, 27,297 s in
total. That is essentially all of the run's 8 h wall time; the process itself used 2 min of CPU.
`infra.ic_measure.symbol_chunk_size` = 50 gives about 238 panels for the 1d corpus, so every 1d
sweep dry run and every 1d IC measure pays about 8.5 h for this read.

## Scope

1. A query that reads `market_data_ohlcv_tradeable` or `market_data_ohlcv` keys plus the
   `bar_content_digest` lateral only, and returns exactly the view's set, including NULL for a bar
   with no covering digest (the view's LEFT JOIN keeps it).
2. A live equivalence check against the view on sampled panels (old set == new set), then a unit
   test on the SQL shape.
3. It edits a file inside the `rebuild_code_key` closure, so it rides the next re-pin batch and
   never lands while a run that imports it is live or resumable.

## Done when

The new read returns the view's set on every sampled panel, a panel build's lineage read is under
5 s, and the change is in a re-pin batch with the suite and an independent review clean.

## Prediction

Cuts a 1d sweep dry run or IC measure from about 8.5 h to under 30 min of wall time.

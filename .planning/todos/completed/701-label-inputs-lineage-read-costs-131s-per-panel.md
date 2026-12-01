---
status: completed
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
   test on the SQL shape (`tests/unit/bars/test_label_inputs.py`).
3. Corrected 2026-11-29 (measured): `label_inputs.py` is not in `rebuild_code_key`'s closure (main's
   key stays 487f4ab434df); it is in the `ic_measure` job-key closure through `research.snapshot`, so
   the monitoring, proposer and regime_volatility job keys move. It lands on main, not in a re-pin
   batch, together with todo 704 scope 1, as soon as both converge (lead ruling 2026-11-29, 19:30Z):
   the sweep recorder's spec hash holds no code key, so the horizon recordings can run at a commit
   holding it, and their per-block digest match against dry run A proves the equivalence; the IC
   measure keeps its run's code_commit.
4. The read yields NULL for a bar no digest covers; `load_label_inputs` dropped it, so a panel partly
   without digests recorded a complete-looking rule set. It now records `no_digest` beside the rules
   (a disclosed limitation, D-04); 0 such 1d bars exist live (full scan 2026-11-29).

## Done when

The new read returns the view's set on every sampled panel, a panel build's lineage read is under
5 s, and the change is on main with the suite and an independent review clean.

## Prediction

Measured 2026-11-29 (todo 701 branch): the new read takes 0.17 s median and 1.2 s at most per
50-name panel (the full 2003 to 2026 span) against 131 s, so the read itself drops from about 8.5 h
to about 1 min per 1d sweep dry run or IC measure; the rest of the wall time is the panel build's
other reads and compute, unmeasured until the first run on this code.

## Landed 2026-11-29, equivalence recorded 2026-12-01

On main: the digest-only read in 386818b9a (the rule-version read takes `canonical_bar_lineage`'s digest lateral alone) and `no_digest` in d6b7d424a; the suite and an independent review were clean at landing. Measured at that code: IC measure 903dd334's whole `open_tf` for the 12,516-name 1d universe took 16.6 min (config loaded 07:11:33Z, feature names logged 07:28:07Z, 2026-11-30) against about 8.5 h at the old read.

Live equivalence check, 2026-12-01 03:15 to 03:25Z (read-only, `[2003-01-01, 2025-12-24 05:15Z)`, the old `canonical_bar_lineage` query against the new read, four panels): the dividend-name chunk A to ABCO (50 names, 115,120 bars; old 127.4 s, new 1.4 s), the last sparse chunk ZY to ZZ (7 names, 8,246 bars; 140.4 s against 0.1 s), the 25-name small set ACNT to FDML (65,828 bars; 128.6 s against 0.8 s) and a 50-name panel of the names with the most digests under an older rule version (PURR to PAG; 142.5 s against 1.4 s). All four old and new sets are equal. Caveat: every set is the single value `d2-v6`, because for every bar tested the newest covering digest is `d2-v6` (older rule versions d2-v1 to d2-v5 and tradier-v1 exist in `bar_content_digest` but are superseded), so live data holds no panel where the two reads could differ by rule version; the SQL shape, the NULL case (`no_digest`) and the ordering are pinned by `tests/unit/bars/test_label_inputs.py`. The lineage read is under 5 s per panel (0.1 to 1.4 s).

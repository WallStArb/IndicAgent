---
objective: O1
status: pending
priority: P1
filed: 2026-12-27
source: massive nightly drift report 2026-12-26 and 2026-12-27
claimable: false
---

# Massive republished its daily history

## Why

Every `us_stocks_sip/day_aggs_v1` file from 2003-09-10 to 2026-02-20 (5648 files) was rewritten by the vendor on
2026-12-14, and every one is larger than the copy we hold (the 2003-09-10 file: 127948 to 145388 bytes). Daily history
and the books built on it come from the old copies. Nothing was downloaded or loaded: the nightly takes new days only
and reports the drift (`data/massive/manifest/etag_drift_2026-12-27.json`), exiting 0.

## To do

1. After the 12-28 switch and the 442 read: fetch a few republished days into a separate directory (never over the
   held copy) and count added tickers, removed tickers, changed values and changed columns. Read-only.
2. Rule from the counts whether anything canonical changes. A change to bars a registered book or a counted run reads
   waits until that read is done.
3. Say in the nightly's output when drift is new or unexplained, so it is not a permanent line nobody reads.

Do not reload history before step 2.

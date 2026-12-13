---
objective: O1
status: deferred
gate: "30 Alpaca nights, about 2026-12-30"
priority: P3
filed: 2026-12-01
source: BOW hold (migration 643, ledger 2026-12-01a); scope (a) accepted by lead indicagent-7c 2026-12-01
---

# A session the vendor served nothing for, where Yahoo shows volume 0, has no answered-empty 1d record

## What

BOW has no 2026-11-30 bar: Alpaca served nothing and Yahoo lists open 34.05, close 34.05, volume 0 (a no-trade carry-forward). `session_coverage` counts a session answered only when it holds a bar or an `ohlcv_empty_history` record, and that table has no 1d record for BOW (its rows are 15m and 1h from IBKR). One missing session of about 632 is 0.99842 against 0.999, so d2_landed and the data gate refuse BOW until two held entries (migration 643) excuse it. The entries lapse only when BOW trades again or an answered-empty 1d record covers 2026-11-30; aging cannot clear them (a name under about 1,000 sessions stays under 0.999).

## Evidence (light reads, 2026-12-01)

Names with a canonical 1d bar on the previous session and none on this one, per night (market_data_ohlcv, timeframe 1d, 1,512 to 1,514 names since the 2026-11-16 archive end):

| night | names lost |
|---|---|
| 2026-11-17 to 2026-11-20 | 0 each |
| 2026-11-23 | 1 (BIPC, last bar 2026-11-20, absent every night since) |
| 2026-11-24, 11-25, 11-27 | 0 each |
| 2026-11-30 | 1 (BOW; the name returns only if it trades) |

So over the 10 sessions since the archive end, 2 names went vendor-absent: one permanently (BIPC, a probable listing end), one for a single session with volume 0 on Yahoo (BOW). The 2026-11-16 row (11,003) is the Massive-to-Alpaca universe change, not a loss. Before 11-16 the nightly count of 133 to 282 is the Massive archive's own churn and is not comparable. Only 10 nights of Alpaca-era data exist, so a 30-night rate is not yet available.

## Scope

1. Decide how the audit treats a session the vendor served nothing for. Lead ruling 2026-12-01: (a). The options weighed: (a) accepted: write an answered-empty 1d record when the vendor answers a complete request for the name and date with no bars and a second witness shows volume 0 (the `ohlcv_empty_history` model, raw-capture law 528: the vendor's answer is stored, last-wins); (b) rejected: keep per-name holds in APR (today's path, does not scale and each needs a migration); (c) rejected: let `session_coverage` ignore a trailing unanswered session for a name whose previous session traded (ledger 2026-11-25e chose delivered-session scoping, and a silent ignore is a hidden bias).
2. Distinguish a no-trade session from a listing end: a name absent for N consecutive sessions is `listing_end` (project memory: listing end and the coverage cliff), not an empty session.
3. Measure the rate once 30 Alpaca nights exist (about 2026-12-30): names lost per night and how many returned, by the query above.

## Done when

- The 643 entries for BOW are removed because the audit answers the session, not because the bar aged out.
- The rule (scope 1) is written in the data-quality doc with the nightly rate.

## Boundaries

No write to market_data_ohlcv or ohlcv_raw by this todo's investigation. The record itself is a raw-capture write and goes through the load engine, not a hand insert.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-12-01, P3, not claimable (lead indicagent-7c, from the BOW hold of migration 643): a session the vendor served nothing for, where Yahoo shows volume 0, has no answered-empty 1d record, so BOW's two held entries cannot lapse by aging. Scope (a): store an answered-empty record through the load engine and treat consecutive absent sessions as a listing end; measure the nightly rate once 30 Alpaca nights exist (about 2026-12-30).

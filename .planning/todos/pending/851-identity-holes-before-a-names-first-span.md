---
objective: O2
status: pending
priority: P2
filed: 2026-12-25
source: read-only count of 2026-12-25; lead ruled the same day to disclose before the 442 read and fix after it
owner: lead
claimable: false
---

# Sessions traded before a name's first identity span have no canonical 1d bar

## What

Canonical 1d is loaded by identity span (`ticker_event`). Where a name's first live span starts after its ticker began
trading, the earlier sessions are absent. HPQ's span starts 2015-10-19; the Massive day files hold HPQ from 2003-09-10.

## Count (2026-12-25)

"Missing" is sessions the ticker traded before the span start, less canonical 1d bars of any vendor in that stretch.
Members missing 63 or more sessions:

| mechanism | members | ever tier_5m | name-years missing |
|---|---|---|---|
| Name is on the map's `before_first_event` gap list (the HPQ type) | 39 (35 stock, 4 ETF) | 33 | 238 |
| Other span starts, mostly month-end; cause not diagnosed | 270 (187 ETF, 70 stock, 13 ADR) | 103 | 502 |

- All 39 miss a year or more. 32 are confirmed by identifier: the point-in-time map run saw the same FIGI under the same
  ticker before the span start and dropped the run as `already_live` (`span_accounting.csv`, map of 2026-11-21).
- Of the 270, 122 miss a year or more; 3 have identifier evidence.
- Largest of the HPQ type: FCEL, GE, HON, ITT, OCN (3,100 sessions each), HPQ (3,048), NOV (2,721). AIG's bars start
  2009-07-02, so 2008 is absent.
- Renames are mostly split across two instruments (TAP and RKY, TRV and STA, M and FD, ELS and MHC), not missing. They
  still shorten every long lookback and membership; the fix differs.

Not measured: gaps between a name's later spans. Membership was built on the truncated bars, so member counts undercount.
The script and per-name rows are `logs/lead/identity-hole-1225.{py,csv,md}` on ubuntu1.

## Owner 2026-12-25 09:00 EST, relayed by the chief

Exact: "we shpuld be filling these data gaps". The gaps get filled. 848 (13 spanless names) goes in the same batch.

Ruling 09:43 EST, relayed by the chief, exact: "1 yes", answering "Fill the price history gaps after the first book's
result (442), rather than before?" (told: no delay, done in the rebuild already planned after the result, code
prepared now, 442 runs without this history). The code is prepared before the read; the load and rebuild follow it.

## Month-end class (ruling 2026-12-25, lead)

Cause (read only, 2026-12-25): the pit map starts a span at the first month-end the snapshot could key the ticker.
Before that, 166 names (159 name-years, mostly ETFs) were not in the active list at all and 100 (328 name-years) were
listed with no composite FIGI and no CIK. The lead ruled: extend runs back over the unkeyed months only; the absent
months stay out until a second witness exists; every name mismatch goes to a reviewed list, never the rule. Dry plan
only: no write or install before the 442 read and a dated preregistration amendment.

Rule and thresholds, fixed before the first plan run
(`src/intelligence/bars/ticker_entity_map_backfill.py`, `scripts/ops/bars/ops_pit_backfill_plan.py`): trading is
unbroken (no absence of `GAP_SESSIONS` = 5 or more sessions and no close-to-close step of `PRICE_JUMP` = 1.5 times,
the identity check's two constants; a split-dated step also stops); no other live span holds the ticker or symbol; the
month's one active record has no identifier, the anchor record's type and an overlapping name.

Tightened after the first run's review (each can only refuse more): a name matches only on words other than
instrument words (ADR, fund, trust, technology and the like); months that match the keyed record before them at least
as well as the anchor go to the reviewed list.

## Do

After the 442 read (it changes the research universe):

1. Map amendment that places the 32 identifier-confirmed names first (`ticker_entity_map_writer`).
2. Load 1d from the Massive day files on disk (no vendor needed after 2027-01-09), with the splits and dividends inside
   the recovered period.
3. Rebuild membership and features for the changed names.
4. Diagnose the month-end class before deciding whether to fix it, and decide on the two-instrument renames.

## Dry plan of the dropped runs (2026-12-25)

`ops_pit_backfill_plan --dropped-runs` on the 11-21 map's accounting, 39 gap-list members and the 13 names of 848:
56 spans for 51 names (`data/pit_backfill_plan/20261225g/` on ubuntu1). CFFN gets nothing (its run
starts after its span). The members the map saw only after their span start add days, not years (ABCB, T, WSBF, IGF,
SCZ, TUR); their history is the month-end class. The when-issued runs ACAw, MSGw, HPQw, FNFw and HLTw are refused (`refused.csv`, reason `when_issued`; lead
ruling 2026-12-25). A review is owed before any apply.
Nothing is written to the database.

## Done when

The standing unloaded-days check of [843](843-whole-market-capture-and-one-freshness-monitor.md) runs and reports these names as filled.
The HPQ-type names hold canonical 1d from their first traded session or carry a written reason, and the month-end and
rename classes have a fix or a recorded decision.

---
objective: O1
status: pending
priority: P2
filed: 2026-12-17
source: todo 770 G3 class breakdown (`logs/lead/770-g3-class-breakdown-1217.md`); lead ruling 2026-12-17
claimable: false
---

# Rename-month holes: trace the predecessor tickers into the 1d identity chain

Not claimable until the counted 1d read and the 442 chain are done; it belongs to the 1d identity chain, not the intraday pin.

About 71 names still fail 5m slot_coverage after the Class A fill, the 678 rows and the 32-name load, and every missing
slot is a whole session with no bar of any kind from any vendor. The blocks of 5 or more sessions are single rename months
(WYND 2018-06, DAY 2024-02, XIFR 2025-02): the sessions sit under a predecessor ticker that is not an instrument we hold,
so the 1d series has the same hole. The 71 hold 21 of 17,420 tier_5m name-years of 2018-2025 (0.12%), so it is disclosed,
not gated (materiality rule).

Done when: for each rename month, the predecessor ticker's bars are identified from the vendor ticker history (Massive
`ticker_event`, day files), loaded under the surviving symbol by the existing instrument-identity path, and the 1d and 5m
verdicts re-measured; or the month is recorded as unrecoverable with the evidence. Estimate 4 to 8 h (not measured).

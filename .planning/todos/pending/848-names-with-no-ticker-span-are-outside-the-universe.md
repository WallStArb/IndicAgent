---
status: pending
priority: P1
objective: O1
filed: 2026-12-24
source: 7ad43e, 650 identity trace; lead asked for the count
owner: lead
---

# Names with no ticker span are outside the universe

## What

The universe build, the 1d corpus and the research panel read only days a live `ticker_event` span places on a
symbol. Instruments with no span are never members, whatever their liquidity.

## Count (2026-12-24, read only)

- 13 equity instruments have no live span, all active: ACA ACVA BZH CCO CRH FTAI KVUE LXP MSGS PSKY QRVO ROKU WBD.
  No inactive equity is in the same state (the other 22 spanless instruments are futures and FX).
- 10 delisted 2026-10-02 to 11-09. PSKY renamed to SKYD on 10-06 (same share-class FIGI). CRH and FTAI trade; Massive
  serves no FIGI for them, only a CIK.
- Cause: the map needed an IBKR ISIN (9 names, IBKR removed) or a FIGI in Massive's answer (CRH, FTAI); PSKY was asked
  on a date it was not listed.
- None has a `universe_membership` row, a 1d `feature_vectors` row or a Massive 1d raw row. So the 1d measurement run
  9e302e3b (universe: every ever-member) and the 442 panel omit them.
- The universe rule applied to their canonical 1d bars, type CS from the Massive listing, would have admitted 1,212
  name-months (723 in the 5m tier):

| year | name-months | 5m tier |
|---|---|---|
| 2016 | 58 | 24 |
| 2017 | 73 | 37 |
| 2018 | 84 | 48 |
| 2019 | 103 | 48 |
| 2020 | 103 | 45 |
| 2021 | 115 | 52 |
| 2022 | 126 | 66 |
| 2023 | 138 | 87 |
| 2024 | 144 | 96 |
| 2025 | 146 | 116 |
| 2026 (to 10-30) | 122 | 104 |

  By median dollar volume of the month: under 5m 118, 5-25m 530, 25-100m 212, 100m-1b 324, 1b and over 28.
- Share of the panel: 146 name-months in 2025 is about 12 names a month against 5,576 members at year-end (0.2
  percent), 0.4 percent of the tier. Latest month (10-30): 5 (CRH FTAI KVUE LXP ROKU).

Not counted: months before 2016 (no canonical bars there; Massive day files start 2003), tickers that never became
instruments, and members whose spans cover only part of their bars.

## Recommendation

Disclose for 442; fix after the read. The omission is about 0.2 percent of the cross-section, and fixing it first costs:
spans for 13 names, 1d features for them (S0 refuses a member without a 1d batch), a rebuild of past membership months
(the writer only appends), and a dated amendment because new spans move the pinned closed-list candidate digest.

## Open

- [x] Lead ruling 2026-12-24: disclose for 442, fix after the read.
- [ ] Spans for CRH (from 2006-03-01, `CRH~1267753` holds the ticker before), FTAI, PSKY and SKYD (650 lane).
- [ ] Spans for the 10 delisted names: find why the point-in-time build skipped them and fix that rule.
- [ ] Membership rebuild with them, with the November and December builds after the read.

## Done when

Every instrument with canonical 1d bars has a span or a recorded reason it cannot, and the universe build says so.

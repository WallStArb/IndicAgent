---
objective: O1
status: deferred
gate: "the next membership rebuild window (todo 770)"
priority: P2
filed: 2026-11-30
source: dropped follow-up of preregistration Amendment 2026-11-21b ("their instruments need identifiers first (a separate small item)", never filed); found by indicagent-21 tracing todo 714 (MSGS); lead indicagent-e6 ruling 2026-11-30
---

# Place the thirteen liquid equities that have no Massive span, and record the MSGS to MSGK rename

## What

Universe candidates are the symbols with a live Massive `ticker_event` (`services/universe_membership_writer.py`, `_PLACED_SYMBOLS_SQL`). Of the 34,100 names with canonical 1d bars, 13 have no live Massive span, so they are never members:

| Name | Median close x volume, $M | Canonical 1d |
|---|---|---|
| ROKU | 502.1 | 2017-09-28 to 2026-11-06 |
| KVUE | 353.0 | 2023-05-04 to 2026-10-30 |
| WBD | 330.6 | 2022-04-11 to 2026-10-05 |
| QRVO | 125.7 | 2016-01-04 to 2026-10-02 |
| PSKY | 102.1 | 2025-08-07 to 2026-10-05 |
| MSGS | 31.6 | 2016-01-04 to 2026-10-26 |
| CRH | 27.2 | 2016-01-04 to 2026-11-27 |
| LXP | 18.4 | 2016-01-04 to 2026-10-30 |
| ACVA | 17.7 | 2021-03-24 to 2026-10-15 |
| ACA | 15.8 | 2018-11-01 to 2026-10-22 |
| FTAI | 9.5 | 2016-01-04 to 2026-11-27 |
| BZH | 7.1 | 2016-01-04 to 2026-10-19 |
| CCO | 2.5 | 2016-01-04 to 2026-10-14 |

Every one is Alpaca only from 2016, has no Massive raw row (the all-ticker load wrote raw only for placed spans) and has no `universe_membership` row. These are the residual of Amendment 2026-11-21b: eleven "spanless equities outside P1" and CRH and FTAI ("identity fails the FIGI condition"). The amendment and todo 609's closure called placing them "a separate small item", which was never filed (the failure shape todo 705 checks).

Size (2026-11-30, the entry rule approximated at each build month-end since 2016: 60-session median close x volume of at least $1M, close of at least 1, at least 60 sessions; hysteresis ignored): 1,213 name-months would enter, against 604,489 member name-months, 0.20 percent; about 10 names per month-end of about 6,000. 566 of those name-months clear the 5m tier floor. Several are 2026 takeover targets or split companies (KVUE, QRVO, WBD and PSKY, CCO, MSGS), so the exclusion drops some takeover-premium returns: directional, but at 0.2 percent of the cross-section it cannot move a per-date IC materially. Lead ruling 2026-11-30: disclose at each freeze as already preregistered; do not hold a pin for it.

## Identifiers are already captured

The 2026-11-26 overview capture (`data/massive/reference/overview/20261126/`, `/v3/reference/tickers/{ticker}`, dated where the name had left the active list) holds each name's identity:

- Composite FIGI and CIK: ROKU BBG001ZZPQJ6, KVUE BBG01GHX8D41, WBD BBG011386VF4, QRVO BBG007TJF1N7, PSKY BBG01VS5NK99, MSGS BBG007FG0C23, LXP BBG000BQ87G8, ACA BBG00MH45044, BZH BBG000C09J59, CCO BBG000SSC5C9.
- CIK only, no composite FIGI: CRH 0000849395, ACVA 0001637873, FTAI 0001590364 (the prereg key falls back to CIK plus share class plus type).
- MSGK (active) carries MSGS's composite FIGI BBG007FG0C23 and CIK 0001636519: MSG Sports was renamed MSG Knickerbockers (MSGK) at the 2026-10-27 regular-way date of the Knicks and Rangers separation, one security. MSGR (BBG024DQ0TL0, CIK 0002132873, listed 2026-10-21) is the spun-off MSG Rangers, already an instrument as `MSGR~24DQ0TL0` with Massive 1d from 2026-10-30.

"No identifiers" in the amendment meant our instruments (IBKR never resolved them, `ibkr_not_found`), not Massive.

## Scope

1. Time-bound, before the Massive plan lapses (about 2026-12-10): confirm the 2026-12-01/02 final pass re-captures the overview and pit lists for these 13 plus MSGK and MSGR (todo 600 item 9 names them). The 2026-11-26 files above already hold every identifier, so a miss there is a gap in the verify, not a permanent hole, but the final pass must not drop them.
2. Placement, later, as a heavy window after the first counted sweep: give each instrument its identifier and place its pit runs as spans (the P1 install path: scratch map, review, rehearsal, install), then the Massive 1d load for the new spans, the canonical rebuild and the membership rebuild (`docs/operations/stage2-membership-rebuild-runbook.md`). The rename MSGS to MSGK becomes a span change under one key, under `docs/foundation/instrument-onboarding-sop.md`; MSGR keeps its own instrument.
3. Record the closed-list effect: these names left the active list before L = 2026-11-09 except CRH and FTAI, so the closed-list candidate hash moves only by the two that are live at L; state the change in the preregistration before any freeze that uses it.

## Done when

- The final pass's verify lists the overview and pit entries of all 13 plus MSGK and MSGR (scope 1, by 2026-12-02).
- After the placement window, all 13 have live Massive spans, and the membership build admits each one on the month-ends where it meets the rule (or a written reason per name it does not).
- MSGS and MSGK read as one security across 2026-10-27, and todo 714's `freshness_1d` and `session_coverage` failures for MSGS clear or are explained by the rename.

## Priority note (moved from PRIORITIES.md, 2026-12-09)

New 2026-11-30, P2 (lead e6; the dropped follow-up of Amendment 2026-11-21b). Thirteen liquid equities with no Massive span (ROKU, KVUE, WBD, QRVO, PSKY, MSGS, CRH, LXP, ACVA, ACA, FTAI, BZH, CCO) are never universe members: 1,213 name-months, 0.20 percent of members since 2016, disclosed, no pin held. Their identifiers are already in the 2026-11-26 overview capture; the final pass (2026-12-01/02) must keep them, and placement is a heavy window after the first counted sweep. Also records MSGS renamed MSGK (2026-10-27).

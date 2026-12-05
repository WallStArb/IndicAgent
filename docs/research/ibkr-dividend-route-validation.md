# IBKR dividend route from D1: validation report (D5, phase 185 plan 21)

Status: ARCHIVE STUB (IBKR removed 2026-11-13, ledger E22)

Date: 2026-10-02. This document validated the IBKR dividend route from D1: the paired
TRADES + ADJUSTED_LAST fetch run `c9b625b5-5fc4-4656-8b49-06fd93062123` (931 names) fed
`dividend_event_writer --sources ibkr`, which derived 45,248 events on 2026-10-02.

Findings worth keeping:

- IBKR rows usable alone for research: no. Low-yield ETFs carry sub-cent ADJUSTED_LAST
  re-basing artifacts indistinguishable from tiny real distributions at cent quoting
  precision (XLU: 20 of 59 events over ten years), and one real quarterly (XLU
  2020-03-23) was missed outright.
- Exact on material single-name dividends (JPM, KO 40/40 against Yahoo ex-dates).
- Disagreements surfaced as `dividend_date_dispute` records rather than merged away;
  dispute-spanning returns are marked unknown, never zero.
- 10 loud per-symbol rollbacks: 8 vanished-ex-date guards (uncorroborated interim rows,
  later deleted as derived data), CBC (negative provider closes), CLBK (no TRADES rows).
- The D1-derived IBKR set served as the independent cross-check beside Yahoo (the
  reference source, todo 428); the reconciled view plus `dividend_event_coverage`
  was the read path.

IBKR was removed entirely on 2026-11-13 (ledger E22); the writer's IBKR source was
retired on 2026-12-05 (todo 504).

Full text as of commit 685c8226a.

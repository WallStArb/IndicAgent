---
objective: O2
status: pending
priority: P2
filed: 2026-12-24
source: independent review of wip/650-audit; counts read only the same evening
owner: lead
claimable: false
---

# An empty-history span that reaches past a name's first stored 1d bar should not answer sessions

## What

`ohlcv_empty_history` says a vendor served nothing for a span. `judge_name_1d`
(`src/intelligence/bars/integrity_checks.py`) and `member_proven_start` (`src/intelligence/bars/member_history.py`)
count every session inside such a span as answered. Both judge from the first stored bar on, where a missing session is
a hole, not history before the listing. So a span that reaches past the first bar hides holes, lifts `session_coverage`
and can date a proven start too early.

## Count (2026-12-24)

- POWI: first 1d bar 2003-09-10, span 2000-01-03 to 2007-08-10. 223 sessions from 2006-08-02 to 2007-08-10 hold no bar
  and count as answered.
- 17 of 218 1d spans reach the first tradeable bar or later, all on names with a `universe_membership` row. In 12 the
  overlap is the first bar's own date or the days just after it, one bar each. The other five overlap years of stored
  bars: MDU, ODFL, OLED, POWI, AZTA. Only POWI's unanswered sessions are counted so far.

## Do

- [x] For the five names, list the sessions a span answers that hold no bar, and the proven start with and without them.
- [ ] One shared rule for both functions: a span answers no session on or after the name's first stored bar. Test first,
      with a POWI-shaped case. Check the 1d coverage in `services/corpus_rerun_data_gate.py`, which reads the same spans.
- [ ] A moved proven start changes which name-years a counted test reads. Land it only while no counted run or
      `ic_measure` run is pinned or resumable (both files are in fingerprinted import closures), and disclose each start
      that moves.

## List (2026-12-27, read only)

Tradeable 1d bars, ibkr spans, `member_proven_start` at 0.999, span ending at the last bar (2026-12-24). All five
names are active and have their first bar on 2003-09-10.

| Name | Span | Answered sessions with no bar | Proven start with | Without |
|------|------|------------------------------|-------------------|---------|
| POWI | 2000-01-03 to 2007-08-10 | 223: 2006-08-02 to 2006-10-27 (62), 2006-12-19 to 2007-08-10 (161) | 2003-09-10 | 2007-08-13 |
| MDU | 1999-12-29 to 2024-11-03 | 0 | 2003-09-10 | 2003-09-10 |
| ODFL | 1999-12-20 to 2024-05-06 | 0 | 2003-09-10 | 2003-09-10 |
| OLED | 2008-01-03 to 2012-05-29 | 0 | 2003-09-10 | 2003-09-10 |
| AZTA | 2000-01-03 to 2006-10-05 | 0 | 2003-09-10 | 2003-09-10 |

Of the five, only POWI's proven start depends on the span.

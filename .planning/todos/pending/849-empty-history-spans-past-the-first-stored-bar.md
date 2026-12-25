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

- [ ] For the five names, list the sessions a span answers that hold no bar, and the proven start with and without them.
- [ ] One shared rule for both functions: a span answers no session on or after the name's first stored bar. Test first,
      with a POWI-shaped case. Check the 1d coverage in `services/corpus_rerun_data_gate.py`, which reads the same spans.
- [ ] A moved proven start changes which name-years a counted test reads. Land it only while no counted run or
      `ic_measure` run is pinned or resumable (both files are in fingerprinted import closures), and disclose each start
      that moves.

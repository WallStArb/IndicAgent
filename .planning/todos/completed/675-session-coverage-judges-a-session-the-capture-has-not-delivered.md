---
status: completed
priority: P2
filed: 2026-11-25
source: indicagent-04, pilot run 0e020c5a refused at the data gate (lead ruling 2026-11-25)
---

# session_coverage is judged against a session the nightly capture has not yet delivered

## What

A 1d verdict judges `session_coverage` against the last completed session, which `threshold.bar_integrity.session_close_settle_s` (1800 s) marks complete 30 minutes after the close. The Alpaca nightly capture arrives at 04:40Z and the derivations at 05:20Z and 05:45Z, so between about 21:30Z and about 05:50Z the last completed session has no canonical bar yet for any name. `threshold.bar_integrity.session_coverage_min_1d` is 0.999, so one missing session fails any name with fewer than 1,000 sessions (CRCL: 0.99731, one of about 372).

## Evidence

The member verdict refresh of 2026-11-25 (finished 23:54Z, after the 21:00Z close and before the 04:40Z capture): 103 names failed `session_coverage`, 91 of them passed in the 10:52Z audit the same day (CRCL 1.0 then). Each of the 103 also failed `proven_start_1d`, the data gate refuses a name with no proven start, and pilot run 0e020c5a stopped there with 92 refused names, no compute started. The next audit after the capture passes them again.

## Proposal

Measure session coverage up to the last session the capture has delivered (the latest canonical 1d session of the universe), not the last completed session. By the materiality rule (owner 2026-11-20) one trailing undelivered session is not a defect that can move a counted test, and `freshness_1d` already reports a name that is behind. A change to a verdict rule needs a methodology-change ledger entry before code, so this todo states the proposal and the evidence only; ruled 2026-11-25 (ledger 2026-11-25e): approved; code lands after the corpus pilot passes its data gate.

Until then the launcher preflight (`verdict_preflight`) counts fresh names whose `proven_start_1d` fails and refuses with "wait for the nightly capture" when the last completed session's bar is missing (landed with the pilot work, lead ruling 2026-11-25).

## Built ahead 2026-12-02 (indicagent-68; landed 2026-12-02)

`judge_name_1d` takes `delivered_session` (None keeps `last_session`); `session_coverage` ends at min(delivered, last completed, listing end), `freshness_1d` is unchanged. The audit's corpus read finds the delivered session once (`_DELIVERED_1D_SESSION_SQL`) and passes it for every name; `ops_member_verdicts_1d` shares the report function. Rebuild key and the three `ic_measure` job keys are identical before and after. Accepted residual (disclosed; materiality rule): a half-delivered session counts as delivered during the 04:40Z to 05:50Z capture (the launchers' 90 percent share guard in `ops_capture_delivered.py` still applies; the audit does not share it).

Correction to ledger 2026-11-25e (measured 2026-12-02, origin/main 6a937894c): the ledger says the verdict modules are in the rebuild closure. They are not. A committed code edit (a new module constant; a comment-only edit moves no key, since the keys hash code, not comments) to `src/intelligence/bars/integrity_checks.py`, `services/bar_reconciliation_audit.py` or `src/intelligence/bars/daily_rule.py` leaves `rebuild_code_key()` (24513ef6740e4efd...) and the `ic_measure` job keys (proposer 8dc8abc682c2639e, regime_volatility 70e97d0dcd1e489b, monitoring 4eae6ae8183c6e9e; 76, 75 and 75 modules) unchanged. The same kind of edit to `services/backfill_feature_factory.py` moves the rebuild key (to 556c79001eec4f1e) and not the job keys; to `services/ic_measure.py` it moves all three job keys (to e2ae4c023f42fa97, 0b9f89d07c80ad24, 1a074a1fdb30a14e) and not the rebuild key. So landing 675 needs no re-pin and no wait on a live run's closure; the ledger's "check the rebuild pin before and after" is satisfied by the identical keys.

## Closed 2026-12-03 (consolidation pass, indicagent-61)

Landed: 645f8cbb8 (`judge_name_1d` takes `delivered_session`; `session_coverage` ends at min(delivered, last completed, listing end); `freshness_1d` unchanged; one delivered-session read per audit run, shared with `ops_member_verdicts_1d`) and 7665b172f (a test that the listing end and the delivered session each bound the coverage), both on origin/main, rule as ruled in ledger 2026-11-25e. Independently reviewed 2026-12-02 (indicagent-61: rebuild key and three `ic_measure` job keys identical before and after, six tests fail when the source is reverted, live SQL returns 2026-12-01 as the delivered session). Nothing remains open.

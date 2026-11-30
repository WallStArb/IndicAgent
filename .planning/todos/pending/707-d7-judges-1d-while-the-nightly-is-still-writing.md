---
status: pending
objective: O3
priority: P2
filed: 2026-11-30
source: indicagent-de, todo 702 replay (stored comparison of run 2026-11-27); lead indicagent-ea ruling 2026-11-30
claimable: true
claimed_by: indicagent-de
claimed_at: 2026-11-30T00:39:27+00:00
---

# D7 judges 1d names while the Alpaca nightly is still writing

## What

The D7 audit (`indicagent-bar-reconciliation-audit`, `services/bar_reconciliation_audit.py`) can judge 1d names while the Alpaca nightly is still deriving bars and writing digests. Its first verdict rows then carry transient `digest_fresh` failures. The timers order the two by clock time only (nightly 04:40Z with up to 300 s random delay, D7 06:00Z), with no unit dependency between them. Both timers have `Persistent=true`, so when held timers are re-enabled after a missed elapse, both units start together.

Evidence, run of training_window_end 2026-11-27 (journal and `logs/bar_reconciliation_audit.log`):

- 2026-11-28 04:20:17Z the Alpaca nightly started, and 04:20:18Z D7 started (same second, consistent with a `Persistent=true` catch-up). The nightly finished 04:36:42Z and ran again 04:44:12Z to 05:00:27Z.
- `bar_content_digest` received the 1d digests of 1,513 names between 04:53:11Z and 04:54:23Z, while D7 was judging.
- D7 wrote its first 1d verdict rows at 04:58:08Z. 1,171 names failed `digest_fresh`; 1,170 of them are in the 04:53 digest batch.
- Later rows for the same window pass: `A|1d` digest_fresh failed (1) at 04:58:08Z and passed (0) at 06:58:35Z and 07:36:06Z.
- Todo 702's equivalence replay against the current inputs passes those 1,170 names under both the old and the new code, so the failures were the race, not the check.

A consumer that reads the first rows of a run (the 702 replay did; any gate reading the earliest verdict per window would) sees about 1,170 false failures.

## Scope

Pick one, by the evidence:

1. Ordering: D7's service gains `After=` the nightly's service (and a refusal or wait while the nightly unit is active), so a catch-up start runs them in sequence.
2. A completion check: D7 reads the nightly's newest completed run (or the digest stage's completion) for the session it judges and waits or exits with a logged skip if that has not landed.
3. A settle gate: D7 refuses to judge a name whose newest digest or canonical write is younger than an APR settle age.

No timer or unit edit while the timers are held for the IC measure (lead ruling 2026-11-30).

## Done when

- A test (unit or a systemd-analyze check) shows D7 cannot start its 1d judging while the nightly is active or before its writes for the judged session have landed.
- One measured night with both timers enabled shows no `digest_fresh` failure that passes on the next judge of the same window without an input change.

## Prediction (checked at the 2026-12-27 retro)

The share of `digest_fresh` failures that flip to pass within the same training_window_end falls to zero.

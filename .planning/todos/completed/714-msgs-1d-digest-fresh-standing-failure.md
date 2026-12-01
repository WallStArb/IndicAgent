---
objective: O1
status: completed
priority: P2
filed: 2026-11-30
source: indicagent-21 at the 707 closure (99db20de9); filed by lead indicagent-e6
claimable: false
---

# MSGS|1d fails digest_fresh on every audit

## What

The 1d `digest_fresh` check (`src/intelligence/bars/integrity_checks.py`, run by `services/bar_reconciliation_audit.py`) fails for MSGS|1d on every audit seen: 2026-11-28 04:58Z and 07:36Z, and the 2026-11-30 timer-release catch-up after IC measure 903dd334 (1 failure in 1,529). Because it fails every time, the cause is not the derivation and D7 race that 707 fixed. It is either a stale or unreproducible digest for this name, or a check defect.

## Scope

1. Find the cause from the check's inputs for MSGS|1d (stored digest versus recomputed, the bars it hashes, and any revision or listing-end edge).
2. Fix the cause (data, digest refresh or check), not the symptom. Do not add an allow-list entry for the name.
3. Say whether a failing `digest_fresh` member can reach a corpus run's pin gate or `verdict_preflight`, and whether MSGS is in the 1d universe the next run pins.

## Done when

- The next audit has 0 `digest_fresh` failures on 1d, or the remaining failure is ruled a disclosed non-material case under the materiality rule, with the numbers.
- The cause is written here, with the fix commit.

## Cause (indicagent-21, 2026-11-30)

Two causes; only the first is this todo's.

1. `digest_fresh`: a missed relabel at the d2-v6 bump. Twenty MSGS months (2023-08 to 2025-10, not contiguous) had their newest `bar_content_digest` row at `d2-v3` (written 2026-10-09). `stale_digest_months` requires `daily_rule.RULE_VERSION` (d2-v6). `write_1d_digests` wrote a month only when its content digest changed, and relabelled an unchanged month only under `force_rule_version`, which only `--rewrite-digests` set. MSGS has no Massive history (canonical is Alpaca only, policy f462edd7), so under d2-v6 those 20 months came out byte-identical and kept the old label. Every other name's content changed in the Massive reselection, which hid the missing relabel. Fleet-wide (current month digest inside the name's canonical span on a label other than d2-v6): MSGS was the only name, 20 months.
2. `freshness_1d` (23), `session_coverage` (0.9916) and `proven_start_1d`: real, not a check defect. MSG Sports was renamed MSG Knickerbockers (MSGK) at the 2026-10-27 regular-way date of the Knicks and Rangers separation (same composite FIGI BBG007FG0C23, CIK 0001636519); Alpaca has answered `no_data` for MSGS every night since. That is onboarding work, moved to todo 716.

Materiality (scope 3): MSGS has never been in `universe_membership`; `verdict_preflight` (`scripts/ops/guarded_run_common.sh`) and the pin gates read members only, so no MSGS verdict reaches a counted run. Not in the next run's universe.

## Fix

- Data: `python -m services.bar_derivation --stage daily --rewrite-digests --symbols MSGS --apply`, 2026-11-30 22:03:42Z, batch `be2600d4-e188-4592-9859-c66fc17509c4`, 20 rows; read back, all 130 MSGS months in span are d2-v6.
- Code (lead e6 ruling: mechanize, not prose): `write_1d_digests` writes every month whose current (digest, rule version) differs from the recompute, so a rule bump relabels unchanged months whoever runs it; `force_rule_version` and the `rule_version` parameter are deleted (every row carries `RULE_VERSION`, the label the audit requires), and the month loop reuses `_month_digest_rows`. Test: `test_write_1d_digests_relabels_an_unchanged_month_on_another_rule_version` (mutation-checked: under the old content-only comparison it and both `--rewrite-digests` tests fail). `rebuild_code_key` unchanged (487f4ab434df).

Left for the done-when: the next D7 audit shows 0 1d `digest_fresh` failures.

## Closed (2026-12-01)

The 2026-12-01T08:10Z 1d audit (`bar_integrity.report_1d`) shows `digest_fresh` passing for all 1,529 names, no failure. The fix is `fbda2182d` plus the data batch `be2600d4`. MSGS's newest digest row is d2-v6 on all 130 months in its canonical span (from 2016-01-04); the 56 d2-v3 months (2011-05 to 2015-12) lie before the span and the check does not read them. MSGS is not in `universe_membership`, so no verdict of it reaches a pin gate. Open follow-up: todo 716 (MSGK rename; the MSGS `freshness_1d` and `session_coverage` failures).

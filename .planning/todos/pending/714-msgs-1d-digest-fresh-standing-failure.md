---
objective: O1
status: pending
priority: P2
filed: 2026-11-30
source: indicagent-21 at the 707 closure (99db20de9); filed by lead indicagent-e6
claimable: true
claimed_by: indicagent-21
claimed_at: 2026-11-30T22:03:36+00:00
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

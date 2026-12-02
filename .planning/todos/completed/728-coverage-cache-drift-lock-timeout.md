---
objective: O3
status: completed
priority: P2
filed: 2026-12-02
source: independent review of todo 642 (indicagent-61), lead e2 ruling 2026-12-02
---

# Bound the audit's wait for the exclusive ledger lock

## What

Todo 642 deleted the fetcher-lock poll, so `coverage_cache_drift` (`services/bar_reconciliation_audit.py`) now blocks without a limit on `take_ledger_lock(cur, exclusive=True)`: it waits for every in-flight delta transaction, and Postgres queues every new delta writer (nightly, derivations, loads) behind the waiting exclusive request. The old path gave up after 21,600 s. The exclusive hold during the rebuild itself is unmeasured.

## Scope

- `SET LOCAL lock_timeout` on the check's connection, before the lock, read from a new APR key `infra.bar_integrity.coverage_cache_lock_timeout_s` (migration seeds `config_schema`, `config_state` and `config_history` together; read through the audit's `_cfg`). On the timeout the check fails loudly after the verdicts are already written (the check is the last step); it never runs unlocked.
- Measure the exclusive hold of one rebuild (active names, 4 providers) and record it in the migration comment as the basis for the default.
- Same bound for `scripts/ops/bars/ops_coverage_rebuild.py` (`--apply` path), through the same key or its own.

## Done when

A held lock fails the check inside the bound with a named reason, a test pins `lock_timeout` is set before the lock statement, the equivalence note records that a run that gets the lock writes the same rows as before, and the audit edit lands while its timer is quiet (D7 is skipped 2026-12-03).

## Landed 2026-12-02

`take_ledger_lock(cur, *, exclusive, timeout_s=None)` sets `lock_timeout` (set_config, transaction-local) before the lock statement, clears it once the lock is held, and raises `LedgerLockTimeout` on a refusal; the delta writers keep the unbounded wait. The audit's `coverage_cache_drift` and `ops_coverage_rebuild.py` pass the bound from APR key `infra.bar_integrity.coverage_cache_lock_timeout_s` (migration 646, applied live, default 900 s). Measured exclusive hold of the full dry-run rebuild (active ledger, 8,097 rows): 312 s and 524 s on 2026-12-02; the default is 1.7 times the slower. Checked live: a second session asking for a held lock with a 2 s bound raised after 2.0 s and `lock_timeout` read 0 after a granted lock.

Equivalence: a run that gets the lock executes the same statements in the same order after the lock as before (two `set_config` calls around the lock only); the facts written are unchanged. D7 is skipped 2026-12-03, so the audit edit lands while its timer is quiet.

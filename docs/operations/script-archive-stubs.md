# Script archive stubs (cleanup of 2026-12-16, todo 601)

Each script below was deleted on 2026-12-16 after a check for an importer, a test, a unit, a timer and a runbook reference (none; a historical plan or phase summary is not a reference). The idea worth keeping is one line; the code is in git history before the deleting commit.

- `e17_persistence_probe` (todo 586): paired comparison of candidate E17 statistics on the persistent battery's own H0 panels; the result and design are `docs/plans/2026-11-13-e17-persistence-robust-statistic.md`, and the chosen statistic is on main.
- `e17_size_diagnostic` (todo 549): H0 size of the E17 HAC t by Newey-West lag multiple and Kiefer-Vogelsang fixed-b value, plus the design effect of pooling arms that share one panel (pooled Clopper-Pearson ignores it).
- `e17_lag_scan` (todo 547): size of E17's HAC t under extra Bartlett lags on one set of daily-battery simulations.
- `ops_audit_parallel_equivalence`: old-versus-new proof that the parallel intraday verdict loop equals the serial loop on a stratified name sample; rebuild it from the audit module's dry-run mode if the loop changes again.
- `family1_event_study_5m` and `family1_monthly_returns`: Family 1 opening and closing slot book on 5m price paths (where inside the slot P&L accrues) and gross and net P&L by month; both used the runner's 15m weights. Todo 457 keeps the slot-subset idea through the runner.
- `ops_validate_roll_detection`: calendar plus z-score roll detection accuracy gate (90% detection, under 10% false positives); the futures roll path it checked is retired.
- `features_capture_kernel_parity_golden`: regenerated `tests/fixtures/kernel_parity/production_golden.json` in a commit of its own; if the golden must change, rewrite the capture from `_series_kernel_inputs` and `_compute_series_columns`.
- `cost_hurdle` with its test (plan 186-04): the personal-scale minimum-viable-IC hurdle math; costs never enter a test statistic and promotion reads net expectation elsewhere.
- the ConfigService HTTP daemon, `config_service` under services (phase 109, removed 2026-12-16 with its unit and manifest entry): the standalone HTTP API on port 9001 over `config_state` with bearer-token auth and a version-conflict check on writes. Disabled since 2026-12-12 with no caller; every service embeds the in-process `src/config/config_service.py`. If a remote config write path is ever wanted, build it on that class, not as a second store.
- the futures roll module `contracts` under src/config and its test `test_roll_chain_derivation`: the futures roll chain (month-code cycles per symbol, a three-contract chain, approximate expiry dates and a roll window from expiry minus 14 days to minus 3). The futures roll path is retired; the idea worth keeping is the calendar rule (roll window starts about 14 days before expiry and ends the Friday of the week before expiry week), recoverable from git history before commit 946f6122f.

## Cleanup of 2026-12-23 (todo 827)

Same check as above; the code is in git history before the deleting commit.

- `ops_identity_witness`: tests whether a reused ticker is the same tape across two vendors, by session-to-session return agreement within a price-increment tolerance plus a tight, near-zero log level ratio; agreement proves the tape, not the security, so identity (CIK, share-class FIGI, tenure) decides.
- `date_panel`: within-symbol IC test with a synchronous date-block bootstrap and a panel-synchronous whole-date circular-shift null whose p-value counts only realized replicates.
- `resource_lease`: two-tier (bulk, priority) lease on a PostgreSQL session advisory lock; a crashed holder never blocks, and bulk yields to any waiter at a unit boundary.

## Cleanup of 2026-12-24 (todo 827)

Same check as above; the code is in git history before the deleting commit.

- `ops_capture_completeness` (todo 528 rule R6): read-only repeatable-read count balance, per (source, timeframe), of the `ohlcv_load` raw ledger against `ohlcv_raw` and `ohlcv_revision` (every served bar is new, changed, unchanged, removed, superseded or archived; every change has a revision row). No live check repeats it; canonical against raw is `ops_selection_gate --compare`.

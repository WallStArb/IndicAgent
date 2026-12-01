---
objective: O1
status: pending
priority: P1
filed: 2026-11-28
source: lead ruling (indicagent-9b), from indicagent-03's prep for the StepM block mean 126 battery
---

# A guarded launch for the StepM null battery

## What

The owner ruled the StepM block mean 126 sessions (2026-11-28), so the battery that `select_books.battery_refusals` requires must rerun at 126 before any selection (draft `docs/research/draft-ledger-2026-11-28-stepm-block-mean-126.md`). It had no guarded path: `scripts/research/stepm_null_battery.py` was missing from `HEAVY_JOB_RE`, so the host gate would let a second heavy job start beside it; no launcher wrapped it in the host gate, DIMM watchdog and run_resource scope; and `--block-mean` defaulted to the literal 20, which invites an attestation at a stale block (select_books refuses it, but only after a 32-hour run).

## Done when

1. [x] `scripts/ops/ic_sweep_launch.sh battery <worktree> - <out.json> [args]` runs the battery under the same guards as the other modes (host gate, APR memory floor `infra.run_guarded.mem_floor_gib.ic_sweep`, DIMM watchdog, run_resource scope, the launch window, a clean published worktree), holds and releases no timers, and appends `--workers` from APR `infra.stepm_battery.workers` (migration 630, seeded 4, bounds 1 to 24) last, so the caller cannot raise it.
2. [x] `stepm_null_battery` is in `HEAVY_JOB_RE` (`guarded_run_common.sh`), with the pattern test.
3. [x] `--block-mean` defaults to the live APR `alpha.selection.stepm.block_mean_sessions`; an explicit flag overrides it; the record carries `block_mean` and `block_mean_source`.
Items 1 to 3 landed 2026-11-28 (this commit; migration 630 applied live). Open:

4. [ ] The battery runs at 126 through this launcher, after the IC measure (block mean 126 ruled by the lead under the owner's delegation, 2026-11-28) (cost about 65 core-hours, 16 to 20 h at 4 workers, cap 40 h, per ledger 2026-11-28c item 7, which supersedes the plain attestation's 130 core-hours and 32 h; memory under 3 GB, estimated).

---
objective: O1
status: pending
priority: P2
filed: 2026-12-22
source: senior dev 7fbee6, review nit C of the auction-hold scan; lead 29586f lane 2026-12-22
claimable: true
claimed_by: indicagent-7fbee6
claimed_at: 2026-12-22T02:56:56+00:00
---

# Per-session deadline in the auction-hold scan runner

End state: a scan child that makes no progress is killed by the runner after a bounded time and reported as a failed session, so a wedge costs minutes, not the four hours the first full scan 2026-12-21 lost.

Why: `_run_children` in `scripts/research/scan_auction_gaps.py` polls children with `Popen.poll()` and has no per-session time limit. The first full scan wedged on a full pipe (fixed in e3ea4922b) and ran to about 16:30Z with no rows; only an external observer script noticed. Measured session cost is about 26 min serial, so a limit needs an APR key, not a constant.

Scope, checkable:

- [ ] An APR key for the per-session limit (no hard-coded threshold in `src/` or `scripts/` per `.claude/rules/apr.md`), well above the measured session time.
- [ ] `_run_children` records each child's start and terminates a child past the limit; it counts as the first failed session, with the same terminate-the-rest path as a nonzero exit.
- [ ] A test with a child that sleeps past a small limit: the runner returns that session and exit code, and no child survives.

Gates: lands only while no scan is live or resumable (the script is a fingerprinted run input); independent review (run start); `tools/lint_env_check.sh`; targeted tests.

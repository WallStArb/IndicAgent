---
objective: O1
status: pending
priority: P3
filed: 2026-12-22
source: senior dev 7fbee6, review of todo 819 (bc5856824); lead 29586f lane 2026-12-22
claimable: true
claimed_by: indicagent-7fbee6
claimed_at: 2026-12-22T02:56:56+00:00
---

# tools/proc.py: skip a launcher's argv only for the probe and the guard

End state: `tools/proc.py find` and `kill` run by hand still see a waiting gated launcher, while the standby probe and the launcher's own guard skip it.

Why: todo 819 made `_is_probe` in `tools/proc.py` skip any process whose first words name `gated_launch*.sh`, for every caller. A person running `proc.py find` or `proc.py kill` to stop a waiting launcher now gets no match, so a stuck launcher cannot be found or killed by pattern.

Scope, checkable:

- [ ] The launcher skip is an explicit option (for example `--skip-launchers`) that the standby probe and the guard in `scripts/ops/gated_launch.sh` pass; the default `find` and `kill` keep matching launchers.
- [ ] Tests: default `find` returns a launcher whose argv holds the pattern; with the option it does not; the job under the launcher's runner is returned either way.
- [ ] `tests/unit/test_gated_launch.py` still passes unchanged in meaning.

Gates: `tools/proc.py` is used by the launchers and guards, so one independent review round; `tools/lint_env_check.sh`; the proc and gated-launch tests.

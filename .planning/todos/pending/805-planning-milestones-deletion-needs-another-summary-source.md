---
objective: O1
status: pending
priority: P3
filed: 2026-12-19
source: sprawl nominations 2026-12-19 (4b7f1e); the opus check found `tests/unit/test_temporary_allow_list_expiry.py` reads archived milestones; lead ruling 2026-12-19
claimable: false
---

# .planning/milestones can be stubbed and deleted once the allow-list expiry test has another source for plan SUMMARY existence

Not claimable: held until the allow-list expiry test is changed. `.planning/milestones` (115 files, 2.4 MB) is read by `scripts/ops/ops_complexity_census.py` (line 261) and cited by `src/config/classification_seed_data.py` (line 10); `plan_summary_exists` (defined in `ops_complexity_census.py:264`, imported by `tests/unit/test_temporary_allow_list_expiry.py`) accepts "a SUMMARY under .planning/phases or an archived milestone" as proof that a plan finished, so deleting the milestones can make an expired allow-list entry look live.

Change: give `plan_summary_exists` another durable source (in `ops_complexity_census.plan_summary_exists`; for example a one-line `.planning/MILESTONES.md` record per finished plan, or the allow-list entry carrying its closing commit), then stub the older milestones into `MILESTONES.md` (one line per milestone) and delete them in one commit; the glossary check already excludes the path. Done when the test passes without the milestones directory, MILESTONES.md carries one line per milestone, and `lint_env_check.sh` and the unit suite are green. Estimate 1 h (not measured).

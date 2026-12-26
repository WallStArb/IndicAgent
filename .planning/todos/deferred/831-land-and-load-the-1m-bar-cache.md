---
objective: O2
gate: "todo 832 needs the 1m bars"
priority: P2
filed: 2026-12-23
source: lead pages logs/lead/1m-loader-plan-1222.md and 1m-load-readiness-1222.md
claimable: false
---

# Land the 1m bar cache loader and load the 233 names

The loader and migration 694 are on main (fc56d2a77 to 622903298; bars run 04:00 to 20:00 New York). Not applied, not
run.

- [x] Rebase, settle the migration number, land.
- [ ] Confirm an independent review of the landed loader's last fixes (none is recorded), or run one, before the apply.
- [ ] Apply migration 694 and load in a quiet window (not beside a heavy job).
- [ ] Verify the loaded rows against the archive files; splits recorded after the load rebuild the affected names.
- [ ] Lead ruling on HON before the check passes. Its split check will fail on HON across 2026-06-26 to 06-29: the 1:2 reverse split row is correct and stays, and the HONA spin-off distribution of the same date is missing (todo 516). The choice is a bar hold or an exclusion until it is added.
- [x] Independent review of the loader's last fixes (744284, 2026-12-23, `logs/lead/831-loader-review-1223.md`): migration 694 is safe to apply.
- [ ] Lead ruling 2026-12-23: the first load leaves HON and CTVA out (`--symbols` lists the other names) until their spin-offs are adjusted (todo 516); run with `--apply --rebuild` and read the printed lists, not only the exit code.
- [ ] Before any append, nightly run or reader: `--start` append after a new split must rebuild the name instead of splicing bases, and a pre-market-only or cut file must refuse.

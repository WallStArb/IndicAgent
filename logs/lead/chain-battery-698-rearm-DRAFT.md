# Re-arm text for chain-battery-698 on the final pin keys (DRAFT, indicagent-ef, 2026-12-09; nothing armed)

State read 2026-12-09: logs/lead/chain-battery-698.out ends `2026-12-07T06:24:13Z STOP: chain-post-ic stopped ...` after its last "armed:" line, so chain-scope-all step 3b would read it as "the 698 battery chain stopped" and stop. The frozen scripts predate the window.

Before arming (all must hold):
1. The window is landed and pinned; the final pin keys are known (step 12: 13a8247b 3a372057 74bba613 f31a8a2e unless T9b landed). The battery's worktree `/home/bg/dev/indicagent-wt-battery126` is detached at the pin commit, clean, and its rebuild key equals the run's `corpus_run.code_key`.
2. 661 is live (`infra.e17_battery.workers`, `infra.run_guarded.mem_floor_gib.e17_battery`) if the e17 battery mode is the one run; the stepm battery reads `infra.stepm_battery.workers` (4 live) and the ic_sweep floor (24 GiB).
3. Use `chain-battery-698.r2.sh` (this branch): it matches the real post-ic line `DONE (recheck only; ...): recheck equal.` with `DONE[^:]*:.*recheck equal`; the original `DONE:.*recheck equal` never matches it (lines 40 and 54), so the chain would wait the full WAIT_H and stop.
4. Arm it before the scope-all run's ic_measure completes: copy the r2 file over logs/lead/chain-battery-698.sh, then `setsid -f bash /home/bg/dev/indicagent/logs/lead/chain-battery-698.sh` (it freezes itself). POST_IC_CUTOFF stays in the past (default 2026-12-06T08:00Z), so the log reads `slot deferred: scope-all` by design and it waits for the scope-all run's ic_measure completed (`logs/lead/scope_all/run_id.txt`).
5. After the new `armed:` line, 3b's `bat_now` ignores the old STOP. Check `tail -3 logs/lead/chain-battery-698.out` shows armed and "slot deferred: scope-all".
Stop if: any pin key differs from the list above; the worktree is not at LANDED; 661 is required and absent.

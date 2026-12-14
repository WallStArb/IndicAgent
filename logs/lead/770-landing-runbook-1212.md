# 770 landing runbook (2026-12-12): the 5m pin gate, build-ahead, nothing applied

Code head: origin/wip/770-lane2-amend (merge-base is origin/main 5c4371966, so no rebase was needed on 2026-12-12; re-check with `git merge-base --is-ancestor origin/main origin/wip/770-lane2-amend` before landing). Ruling: logs/lead/ruling-770-1212.md. Presence check: logs/lead/770-32-names-presence-1212.md.
Nothing here runs before the counted 1d run has launched its heavy work. One heavy slot: check `cat logs/heavy_slot.state` (`busy=0`) before each step 2 and 3 command, and hold the slot by the repo's usual launcher convention (setsid, one job).

## Pre-landing checks (done 2026-12-12 on the wip head cd4547bfc)

- Migration number is 677 (renumbered from 673, lead ruling 2026-12-13; 676 is held by origin/wip/780-unread-apr-keys). Re-run `git ls-tree -r --name-only origin/main | grep -E '/67[7-9]_'` at landing.
- Targeted tests exit 0: tests/unit/services/test_bar_reconciliation_audit.py and tests/unit/test_bar_integrity_slot_coverage_apr_migration_contract.py (162 passed on 2026-12-12). ruff, black --check, tools/check_glossary.py all exit 0.
- Still owed at landing (ruling 2): opus review, full suite (`.venv/bin/pytest tests/unit/ -n auto`, `-n 4` under a heavy job), `tools/lint_env_check.sh` on the final head, methodology-ledger line (slot_coverage semantics change: Class B end from the last 1d bar plus APR grace, session floor, partial-session tail disclosure).

## Update 2026-12-13 (4b7f1e), supersedes the matching lines below

- The session floor is replaced by the data gate's day-file answer; `bar_integrity_intraday` now imports
  `corpus_rerun_data_gate` (read only, the gate file is unchanged).
- The migration is renumbered 673 to 677 (origin/main holds 674 and 675, todo 780 holds 676).
- The end grace applies only to an end taken from the last 1d bar; a recorded listing_end gets none.
- Ledger line also says: pre-2016 day-file answers are assumed, not measured (ledger 2026-12-03d), and the
  audit does not count that share apart.
- Not measured: the added per-name 5m scan (`_TRADED_DAYS_SQL`); time it in the Step 4 refresh.

## Step 0: what the landing touches that a timer or unit imports

| Changed file | Imported by | Timer or unit |
|---|---|---|
| services/bar_reconciliation_audit.py | itself the entry point | indicagent-bar-reconciliation-audit.service (ExecStart), timer at 06:00 and 10,14,18,22 UTC; ExecCondition timer_defer_if_heavy.sh defers while the heavy slot is busy |
| services/bar_integrity_intraday.py | services/bar_reconciliation_audit.py | same unit |
| production/migrations/677_bar_integrity_slot_coverage_end_and_tail_apr.sql | psql | adds APR keys threshold.bar_integrity.intraday_end_grace_sessions (5), threshold.bar_integrity.partial_session_share (0.25) and threshold.bar_integrity.intraday_end_evidence_before (2026-11-13) |

Also imported (read, not changed): services/bar_reconciliation_checks.py. The pin gate (run 95952bd9 pin_gate) and ic or corpus code do not import the changed files; verify with `grep -rn "bar_integrity_intraday\|bar_reconciliation_audit" services src scripts --include=*.py`. `slot_coverage_verdict` is renamed `slot_coverage_verdicts`; a grep of src, services and scripts finds no other caller of the old name. Other files only mention the module names in comments.

Land between timer runs: pick a gap with `systemctl list-timers indicagent-bar-reconciliation-audit.timer` (next fire) and `systemctl is-active indicagent-bar-reconciliation-audit.service` = inactive; the audit's own stamp is logs/lead/audit_stamp.{started,ok,failed}. The 06:00 run and the 4-hourly runs are about 2 hours apart at least; an audit run holds the module imported for its whole run, so land only when the unit is inactive and the next fire is not within the landing minutes. The code and migration are safe in either order because the APR reads carry defaults (`_cfg(apr, key, default)`), but apply the migration first so the keys and history rows exist.

## Step 1: land code and migration

```
cd /home/bg/dev/indicagent && git fetch && git status -sb
git merge-base --is-ancestor origin/main origin/wip/770-lane2-amend || echo REBASE FIRST
```
Land through a detached scratch worktree, then push:
```
git worktree add --detach /home/bg/dev/indicagent-wt-770land origin/main
cd /home/bg/dev/indicagent-wt-770land
git merge --ff-only origin/wip/770-lane2-amend   # land the branch head (it carries a main merge); rebase the branch first if this refuses
tools/lint_env_check.sh; echo lint=$?
/home/bg/dev/indicagent/.venv/bin/pytest -n 4 -p no:cacheprovider tests/unit/ ; echo suite=$?   # full suite at -n 4 if a heavy job runs
git push origin HEAD:main              # its own step, after git fetch and rebase
cd /home/bg/dev/indicagent && git pull --ff-only
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 -f production/migrations/677_bar_integrity_slot_coverage_end_and_tail_apr.sql
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -Atc "select config_key, config_value from config_state where config_key in ('threshold.bar_integrity.intraday_end_grace_sessions','threshold.bar_integrity.partial_session_share','threshold.bar_integrity.intraday_end_evidence_before')"
```
(Commit the migration in the same breath as the apply, per CLAUDE.md: it is already in the cherry-picked commits.) Read `tools/ci_status.py --wait`.

## Step 2: Class A Alpaca fill, 5m only (1,468 inactive tier names, 2026-11-16 to 11-30)

Ruled 2026-12-13: data fixes write 5m only. These names also end their 1d series on 2026-11-13; that hole is todo 785, after stage_1d. A 1d series ending there is not end evidence, so until the 5m fill slot_coverage judges them to the audit end and they fail.

Build the name list (read-only; the filter is inactive tier names with no canonical 5m bar in 2026-11-17..11-30, expected 1,468 per logs/lead/5m-holes-analysis-1211.md):
```
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -Atc "
select distinct m.symbol from universe_membership m join instruments i using (symbol)
where m.tier_5m and m.as_of >= date '2026-10-01' and not i.is_active
  and not exists (select 1 from market_data_ohlcv_tradeable t where t.symbol = m.symbol
                  and t.timeframe = '5m' and t.timestamp >= '2026-11-17' and t.timestamp < '2026-12-01')
order by 1" > logs/lead/770-classA-names.txt
wc -l logs/lead/770-classA-names.txt     # expect about 1,468 (1,471 inactive tier names, 3 not in the set)
```
Smoke 10 names, plan first, then apply:
```
cd /home/bg/dev/indicagent
N10=$(head -10 logs/lead/770-classA-names.txt | tr '\n' ' ')
PYTHONPATH=. .venv/bin/python scripts/ops/bars/ops_bar_nightly.py --timeframes 5m --start 2026-11-16 --end 2026-12-01 --skip-complete --symbols $N10            # plan only
PYTHONPATH=. .venv/bin/python scripts/ops/bars/ops_bar_nightly.py --apply --timeframes 5m --start 2026-11-16 --end 2026-12-01 --skip-complete --symbols $N10
```
Check the smoke: raw rows for the 10 names, vendor alpaca, kind sip, 11-17..11-30, and canonical bars selected (after the nightly-leaf selection) with `ops_selection_gate --compare --timeframes 5m --symbols $N10 --start 2026-11-16 --end 2026-12-01` showing no unselected slots. Then the full fill (setsid, one heavy slot, about 8 to 16 min, deadline APR 60 min; ops_bar_nightly is in heavy_jobs.txt so guarded launchers see it):
```
setsid -f bash -c 'PYTHONPATH=. .venv/bin/python scripts/ops/bars/ops_bar_nightly.py --apply --timeframes 5m --start 2026-11-16 --end 2026-12-01 --skip-complete --symbols $(tr "\n" " " < logs/lead/770-classA-names.txt) > logs/lead/770-classA-fill.log 2>&1; echo exit=$? >> logs/lead/770-classA-fill.log'
```
Arm a `run_in_background` waiter on the `exit=` line. The command is resumable: rerun the same line (`--skip-complete`). If `--end` 2026-12-01 reaches past the ask horizon the tool exits with a message; it does not on 2026-12-12.

## Step 3: the 32-name Massive 5m load (pre-2016)

Symbols (all hold tier_5m rows, which the loader requires): A ACN ALKS ALLE AON ASML AXTA BF.B BRK.B CASY CCL CMPR CSTM ETN FISV FLEX G GLNG GPRE GRMN IVZ JAZZ LYB MDT NAT NCLH NWSA NXPI PNR RIG STX TEL.
```
printf '%s\n' A ACN ALKS ALLE AON ASML AXTA BF.B BRK.B CASY CCL CMPR CSTM ETN FISV FLEX G GLNG GPRE GRMN IVZ JAZZ LYB MDT NAT NCLH NWSA NXPI PNR RIG STX TEL > logs/lead/770-32-names.txt
# DRY RUN (default mode; reads the day files, maps tickers, prints the gate counts; writes nothing). Years newest first:
PYTHONPATH=. .venv/bin/python -m scripts.ops.bars.ops_massive_load --timeframe 5m --years 2015 2014 2013 2012 2011 2010 2009 2008 2007 2006 2005 2004 2003 --symbols-file logs/lead/770-32-names.txt --out logs/lead/770-32-load-plan
```
Read the plan: spans loaded vs edge-failed, row balance, expected unselected slots (none expected: these names have no pre-2016 incumbent vendor; Alpaca starts 2016-01-04). The dry run still walks 13 years of minute files, so run it in the heavy slot. If the full range is too slow, add `--month N` per call for a smoke (one year, one month, for example `--years 2015 --month 12`).
APPLY, only after the plan reads clean, same command plus `--apply`, detached:
```
setsid -f bash -c 'PYTHONPATH=. .venv/bin/python -m scripts.ops.bars.ops_massive_load --timeframe 5m --years 2015 2014 2013 2012 2011 2010 2009 2008 2007 2006 2005 2004 2003 --symbols-file logs/lead/770-32-names.txt --apply --out logs/lead/770-32-load-apply > logs/lead/770-32-load-apply.log 2>&1; echo exit=$? >> logs/lead/770-32-load-apply.log'
```
It writes one calendar month at a time, resumes by rerunning the same command, and exits 3 (no later year started) on unselected slots or basis flags in a year, exit 4 on a throughput-floor failure. The load selects canonical in-line (load_batch); no separate canonical rebuild is needed for the 32. Proof after: `ops_selection_gate --compare --timeframes 5m --symbols <32> --start 2003-09-10 --end 2016-01-01` reports no difference (canonical is a pure function of raw). Note the loader's raw gate: 5m `--apply` without `--symbols-file` is refused.

## Step 4: refresh the slot_coverage verdicts

```
setsid -f bash -c 'PYTHONPATH=/home/bg/dev/indicagent .venv/bin/python services/bar_reconciliation_audit.py --slot-coverage-only > logs/lead/770-slotcov-refresh.log 2>&1; echo exit=$? >> logs/lead/770-slotcov-refresh.log'
```
About 19 min at 4 workers (infra.bar_integrity.intraday_workers, migration 671), 51 min serial. It writes only the intraday slot_coverage verdicts. Read the result by class: remaining fails should be the real span holes (a 5m series that stops earlier than the 1d last bar by more than the grace); the partial-session tail count is disclosed, not gated. Then the pin gate reads the verdicts.

## Order relative to timers

1. Pilot and counted 1d run launch their heavy work first; nothing below before that.
2. Land code plus migration (step 1) between audit timer fires, with the audit unit inactive.
3. Class A fill (step 2) and the 32-name load (step 3) are sequential heavy slots; the nightly leaves (indicagent-alpaca-nightly 04:40Z, massive-nightly) write 5m raw, so start neither inside the nightly window and let timer_defer_if_heavy.sh defer the audit while they run.
4. `--slot-coverage-only` (step 4) last, after steps 2 and 3 finish, since the fills change the verdict inputs; the audit timer's own full run also writes these verdicts.
5. Record: ledger line, close the todo's open steps, STATE.md.

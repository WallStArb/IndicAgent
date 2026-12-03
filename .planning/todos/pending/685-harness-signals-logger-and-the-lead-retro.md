---
status: pending
priority: P2
filed: 2026-11-27
source: owner ruling 2026-11-27 (harness improvement SOP is a core SOP), docs/foundation/harness-improvement-sop.md
---

# Harness signals logger and the first lead retro

## What

Step 1 of `docs/foundation/harness-improvement-sop.md`: the harness records its own signals so harness changes are judged on evidence. Today none of them is recorded; the 2026-11-27 idle sessions were seen only because the owner looked.

## Scope

1. A read-only logger (`tools/harness_signals.py`, run by a user timer every 10 minutes) appends one JSONL line per run to `logs/harness/signals.jsonl`: UTC time, each session from `ListAgents`-equivalent state (name, busy, idle at a shell, gone), open claims and stale claims from `tools/todo_claims.py`, the CI status of `origin/main` from `tools/ci_status.py`. Never writes the database, never touches a run.
2. A `--summary <days>` mode: idle-session minutes, landings on `origin/main` (commits per day) and todos closed, CI reds. Owner interventions and review findings are logged by the lead with `--note <class> <text>`, since no tool can see them.
3. The lead loop runs the summary in its orient step and holds the first retro after seven days of data.
4. First prediction to judge: pull-based claiming (`1850fb596`) lowers idle-session minutes and owner interventions over the next 14 days against the 2026-11-27 baseline (two pokes, two of four sessions idle).

## Gates

/simplify and /review; unit tests for the summary on planted JSONL; the logger is read-only (a test asserts no DB connection). Timer unit reviewed before install.

## Not blocking

Nothing on the counted-test path waits on this.

## Build status 2026-11-28 (indicagent-b9)

Scope items 1 and 2 are built: `tools/harness_signals.py` with its user timer in `tools/systemd-user/` (not installed), tests in `tests/unit/test_harness_signals.py`, glossary entry `harness signal`.

- Sessions come from the records Claude Code keeps in `~/.claude/sessions/<pid>.json`, for every session whose cwd is one of the repo's git worktrees: name, status (`busy` working, `idle` waiting for input, `shell` running a shell command; only `idle` counts as idle) and since when. A session is gone when its pid no longer runs the recorded process (`procStart` against `/proc/<pid>/stat`). A malformed record is counted (`sessions_unreadable`), never fatal. Only names, statuses, counts and times are stored, never transcript content.
- Claims: open and stale counts from `tools/todo_claims.py`. CI: origin/main's sha after a fetch (`fetch_ok` recorded), its verdict, and the finished checks whose conclusion is not success, cancelled (a superseded push), skipped or neutral; a final verdict already logged for the same sha is reused, which saves the shared 60-an-hour GitHub quota. A red commit superseded within ten minutes is not seen (sampling).
- `--note <class> <text>` records an owner intervention or a review finding by class (`NOTE_CLASSES`: `owner_intervention`, `review_correctness`, `review_rule_breach`, `review_stale_doc`, `review_test_gap`).
- `--summary <days>` pairs activity (minutes per status, idle minutes per session and per covered hour) with outcome (landings and landings per day on origin/main, todos closed, P0 and P1 closed, median filed-to-closed days, each closed todo read as its closing commit wrote it), CI red commits and notes by class, and states its coverage: the share of the window the snapshots cover (a snapshot's state holds until the next or for two cadences, `CADENCE` bound to the timer unit by a test), the last snapshot's age, unreadable records and torn log lines. A dead or never-started timer reads as low coverage, never as zero idle time; judge idle per covered hour.
- Not a pipeline service: a user unit that reads files and git, never the database (a test runs the timer's entry point in a fresh process whose driver connect calls and Postgres sockets refuse), so no `_DAG_ORDER`, `_AGENT_ID_TO_UNIT` or `alert.lag.*` entry, like the sweep recorder. It emits `job_completed_total{job="harness-signals"}` and logs to `logs/harness_signals.log`.

Left:
1. [ ] Install the timer, on the lead's word (one heavy-job slot is unaffected: it is a few seconds of git and file reads every 10 minutes, one unauthenticated GitHub read each, 6 of the 60 an hour allowed):
   `mkdir -p ~/.config/systemd/user && ln -sf /home/bg/dev/indicagent/tools/systemd-user/indicagent-harness-signals.{service,timer} ~/.config/systemd/user/ && systemctl --user daemon-reload && systemctl --user enable --now indicagent-harness-signals.timer`
2. [ ] Scope 3: the lead loop's orient step runs `tools/harness_signals.py --summary 1` (a CLAUDE.md line: owner veto); the lead notes owner interventions and review findings with `--note`.
3. [ ] First retro after seven days of data (about 2026-12-05 if installed on 2026-11-28).
4. [ ] Judge the 1850fb596 prediction on 2026-12-11 (14 days) against the 2026-11-27 baseline recorded above (two owner pokes, two of four sessions idle): `--summary 14`, idle minutes and `owner_intervention` notes, read with landings and P0 and P1 closed. The baseline itself was not logged, so it stays the counted figure written here.

## Retro 2026-11-29 (lead 3d; drafted by indicagent-e7)

Daily retro under `docs/foundation/harness-improvement-sop.md`. A shape seen twice is a candidate; once is noted only. The signals logger is not installed yet (item 1 above), so the evidence is the day's session record, STATE.md and git.

| # | Signal and evidence | Mechanism (landed or proposed) | Metric it should move | Check date |
|---|---|---|---|---|
| 1 | Five sessions died mid-lane (indicagent-61, b9, 03, 9b, 91): direct LAN SSH over wifi drops the connection and the session with it (memory `user_no_tmux_ssh_sessions`). Seen five times. | Landed: worker lanes run in their own worktrees and push a wip branch as they go, so a dead session loses minutes, not a lane (memory `feedback_worker_lanes_in_worktrees_push_wip`). | Work lost per dead session (unpushed commits and uncommitted files found at handover); lanes reassigned with nothing to rebuild. | 2026-12-06 |
| 2 | The heavy slot sat idle twice: overnight (2026-11-29 04:00 to 08:40Z, usage-cap window) and 09:45 to 14:40Z after dry run A failed on IdleSessionTimeout while every session was at its usage cap. Seen twice. | Landed or in flight: the run-exit watcher (todo 704 scope 3), which logs every guarded job's exit and fails loudly on a missing report. Proposed: before a known usage-cap window, the lead launches the longest heavy job in the queue so the slot works through the cap. | Idle heavy-slot minutes per day (`harness_signals --summary`), and minutes from a job's exit to the next launch. | 2026-12-06 |
| 3 | Stale todo state, seen twice: todo 614 rows 9 and 11 said READY after landing (7bb84a7ba, c4504e30b), and todo 603 steps 1 and 5 were open after landing (da2f91042). | Handled once by the truth pass (a8b337791, 2026-11-29). Proposed: a check in the todo integrity test, or a `todo_claims.py` mode, that flags a pending todo or PRIORITIES row citing a sha that is already an ancestor of origin/main beside a word like READY, pending or open, for the lead to close or restate. | Stale rows found by the next manual truth pass (target 0), and the check's hits versus its false alarms. | 2026-12-13 |
| 4 | A rebase onto a moved main pushed without rerunning the full suite (111ddf7df). Seen once. | Noted only; memory `feedback_full_suite_after_rebase_before_push` records the habit. Mechanize only on a second occurrence. | Occurrences (target 0). | at the next retro |
| 5 | An over-specified requirement cost a review round: todo 536's first brief asked for fail closed against deliberate evasion, which a hook on a superuser path cannot deliver; the measured threat was careless reads. Seen once. | Lead-side lesson, noted only: run Musk step 1 on a guard's threat model (measured threat path, who holds the keys) before setting its conditions (memory `feedback_tool_guards_tripwire_not_boundary`). | Review rounds spent on requirement changes per lane. | at the next retro |

Candidates for mechanizing now: 1 (landed) and 2 (the watcher, in flight). Item 3 is a candidate (seen twice) whose check is proposed, not built; the lead decides whether to file it as a todo.

## Retro 2026-12-02 (indicagent-68, asked by lead indicagent-e2)

Evidence: `tools/harness_signals.py --summary 4` (2026-11-28T11:16Z to 12-02T11:16Z, 577 snapshots, coverage 1.0), `tools/code_health.py` at 4a48045c8, the three owner-intervention notes in `logs/harness/signals.jsonl`, `git log`, the report-only retro of 2026-12-01 (indicagent-cb, `logs/lead/retro-2026-12-01.md`) and this session's own record. Last retro: 2026-11-29 (above), 2026-12-01 (cb, report only). Next due 2026-12-05.

Signals, each read with its outcome:

| Signal | Reading | Outcome read with it |
|---|---|---|
| Idle time | 108.7 idle min per covered hour over about 40 sessions; `lead_idle` fired in 93 of 577 snapshots (16%). Today four sessions sat idle with no claimable todo: the queue was empty, so `lead_idle` (needs a claimable todo) could not fire. | 270 landings (67.5 a day), 16 todos closed, 3 P0 or P1 closed, median filed-to-closed 1.0 day. Idle was long-lived sessions waiting, not a stalled path; the path itself is gated on run 3b16402a. |
| Owner interventions, last 7 days | 3 logged (12-01): materiality loosening of the Done-Coding SOP, the lead idle with 3 sessions idle, the lead waiting on a peer with no watcher. None since. | The two lead-stall ones have not recurred since `lead_idle` landed (facd6fd30); too early to credit it. |
| Review findings by class | `code_health`: 26 escaped defects (`fixes <sha>`), 22 in the window (0.081 per commit). Churn-times-escape hotspot: `scripts/ops/guarded_run_common.sh` (43 commits, 7 escaped), then `corpus_pilot.sh` (3 escaped), `ic_measure.py`, `bar_derivation.py`. Review classes are still not logged by hand (0 review notes). | Launcher shell is where defects escape; it has no unit test of its own. |
| CI reds | 1 commit (d8cc092cf, vulture); gate now runs `lint_env_check` for any .py diff (a78f5c74e). | Zero lint reds since. |
| Critical-path landings | 701, 704, 709, 713, 719, 720, 721, 702 and the re-pin batch landed. Run 3b16402a then failed its pilot at the column screen (dividend_yield guard, fixed in 2d30e83ca) and is stalled. | The path is blocked by a live-only defect, not by idle workers. |

Changes judged (not due yet): A (`--built`, a78f5c74e, check 2026-12-27), B (gate runs `lint_env_check`, check 2026-12-15), C and D (`lead_idle`, `fixes <sha>` count, facd6fd30; D is already reading: 22 in the window). No change is reverted: every check date is in the future.

New findings:

1. Orphaned claim. 7a's claim on 702 sat 37 h after 7a was gone and blocked an idle worker from taking the todo. It was inside the 72 h stale window, so `tools/todo_claims.py` reported nothing. Seen once as a claim (702); the earlier relatives (720, 721 left standing after landing) are the same shape, so it counts as twice. Fix, mechanized: `todo_claims.py` now reports `orphaned` at once when the holder is not a live session (this commit, with its test and the glossary and PLANNING-SYSTEM lines). The stale window stays as the backstop for a live holder that stopped working.
2. Pilot and dry-run defects that only a live run exposes. Dry run A (2026-11-29, IdleSessionTimeout after a 9.5 h panel build) and the pilot of run 3b16402a (2026-12-01, the dividend_yield guard compared stored rows with bars) each cost hours of heavy slot on a guard that passed its unit tests with hand-fed values. Seen twice. Candidate: run the pilot's column screen and the open_tf first-chunk path on a 25-name real panel in the gate when the diff touches `corpus_pilot.sh`, `guarded_run_common.sh`, the column screen or `open_tf` (a tool default, no new rule). Not built here: it needs a database and a name set, and the lead rules the cost.
3. Empty queue with idle sessions. The four idle sessions had no work to claim. `lead_idle` needs a claimable todo, so a starved queue is invisible to it. Candidate: the snapshot also records `starved` (at least 2 sessions idle over 20 min and 0 claimable todos), and the orient step prints it, so the lead files claimable work or lets the sessions end. Small change in `tools/harness_signals.py`; not built here.

Proposed changes, ranked:

| Rank | Change | Signal it should move | Check date |
|---|---|---|---|
| 1 | Orphan check in `tools/todo_claims.py` (landed with this retro) | Hours a claim blocks a todo after its holder is gone (7a: 37 h; target under one lead-loop cycle); `claims.stale` in snapshots | 2026-12-27 |
| 2 | `starved` in `harness_signals.snapshot` and the orient step | Idle minutes with zero claimable todos (today 4 sessions); read with landings per day so it never drives busywork | 2026-12-27 |
| 3 | Gate runs the pilot column screen and the open_tf first-chunk path on a real 25-name panel for launcher, column-screen and `open_tf` diffs | Live-only failures of a pilot or dry run per re-pin (two in 5 days; target 0); `fixes <sha>` count on `scripts/ops/` files | 2026-12-27 |
| 4 | Prune candidates from the 2026-12-01 retro (parallel dicts, gradient naming duplicate, DAG invariant 7, registry reads) | CLAUDE.md size; owner veto applies | next retro |

No CLAUDE.md text change is proposed. The size budget is not pressed by anything above.

Gates for this retro's own landing: ruff, black, glossary check, `tests/unit/tools/test_todo_claims.py`, `test_todo_priorities_link_integrity.py` and `test_harness_signals.py` pass; independent review by another session before the push.


## Incident 2026-12-02: self-matching pgrep (indicagent-61, asked by lead indicagent-e2)

A watcher that matched `pgrep -f` against a pattern also present in its own command line found itself and never saw the job end; the wait missed the 20:06Z verdict deadline of run 3796f2ab (todo 722). The shape is old (gotchas.md named it for `pgrep -f`/`pkill -f` three times) and recurred as a live failure, so it is mechanized: `tests/unit/test_no_self_matching_pgrep.py` scans `scripts/`, `tools/` and `logs/lead/` for `pgrep`/`pkill` with `-f` and fails with file:line unless the pattern is bracketed (`[o]ps_x`), the match is exact (`-x`), or a reviewed line carries `pgrep-ok: <reason>` (a caller that filters the matches itself). Existing hits: `ops_canonical_rebuild.py:_running` (annotated) and `guarded_run_common.sh:heavy_job_live` (allowlisted in the test, since the chain sources that file; both filter the listed command lines to python interpreters).

Signal it should move: self-matching `pgrep -f`/`pkill -f` calls in the repo (target 0; the test is the count) and launcher or watcher waits that outlive their job. Check date 2026-12-16. Limits: the scan reads source text, so a pattern built in a variable needs the opt-out comment and a reviewer's look; an ad hoc shell one-liner outside the repo is not covered.

## Signal added 2026-12-03: todo churn (lead e2, indicagent-61)

`tools/todo_churn.py` (filing rule 6c18037d2) prints, per month, the todos closed and the share closed on the day they were filed. Reading 2026-12-03: November 79 closed, 39% the same day, 57% within a day, median 1 day (all months: 23% same day, median 7 days). Failure it targets: todos filed for one-commit work, which cost a filing, a PRIORITIES row and a closure for no planning value.

Expected direction: the same-day share falls. Target: below 15% for filings made in December, read on 2026-12-31 (check date). Read it with landings per day, so a lower share is not bought by fewer small fixes landing; if it has not moved by the check date, replace the filing rule with a loud check (a todo file whose first commit is also its closing commit).

## Incident 2026-12-03: an armed script edited in place (lead e2, indicagent-61)

`logs/lead/chain-after-stage.sh` was rewritten while a chain armed from it (pid 1448634, armed 09:06Z) was in its wait loop. Bash reads a script as it executes, so the live process could have run a mix of old and new lines; the lead killed it before it left the loop (its log was clean). The writer did not know it was armed: the file said "NOT ARMED" and nothing outside the process said otherwise.

Rule: an armed script is never edited in place. Mechanized for this chain: it copies itself to `logs/lead/chain-after-stage.armed.<UTC stamp>.sh` and re-executes the copy (`CHAIN_FROZEN`), so a later edit to the source cannot reach the running process; the lead also arms from a frozen copy. Next step if the shape recurs with another launcher: the same self-freeze in `scripts/ops/guarded_run_common.sh`, which every guarded launcher sources. Signal: edits to a script with a live process reading it (target 0; read from the chain logs and the lead's kills). Check date 2026-12-31.

## Lesson 2026-12-02: a migration with its own BEGIN and COMMIT cannot be dry-run by wrapping it (indicagent-61)

Wrapping such a file in an outer `BEGIN; ... ROLLBACK;` does not roll it back: its own COMMIT ends the outer transaction and the rest runs in autocommit. A dry run of a migration is a scratch database or a copy of the file with its COMMIT replaced by ROLLBACK, never a wrapper. Not mechanized yet (seen once); a second occurrence makes it a check in the migration tests.

## Retro 2026-12-03 (indicagent-61, asked by lead indicagent-e2; proposals only, nothing built)

Input: today's incidents as the lead listed them, the chain logs (`logs/lead/chain-after-stage.out`, two STOP lines at 16:34Z and 17:18Z), `corpus_run_step` for dd6898ae and the earlier sections of this todo. Each shape gets the smallest mechanism, where it lives, the signal it should move and a check date, or "no action" with the reason. Nothing here edits a file a live chain sources (`guarded_run_common.sh` and the launchers stay untouched while chains are armed).

| Shape | Seen | Proposal (mechanism, where) | Signal it should move | Check |
|---|---|---|---|---|
| (a) A gate ruling on main never reaches a run pinned before it | dd6898ae, 2026-12-03 (screen reran at pin c8eb91dc5 without e97cccc1e's rulings, 2 to 3 h lost); the same shape as the 2026-12-02 retro's "live-only defects" | A loud check, as a new tool: `tools/pin_drift.py <run_id>` lists the files that changed between the run's pinned commit and origin/main among the screen, verdict and judge modules (`scripts/ops/ops_feature_column_screen.py` with `RULED_DISCLOSED`, the verdict-hold lists, the data gate). It exits 1 when any changed, naming each. Two callers. The lead's orient step runs it for every run in flight. A chain's re-arm or a step retry calls it before rerunning a step, and stops with "re-pin first" when a judge file moved. It is a new file, so no armed script changes; the chains adopt it at their next re-arm. Not taken: screening the full 1d G3 cells in the pilot. G3 measured-zero cells need the full name-span data, which only the stage writes, so a pilot cannot see them. Not taken: reading rulings from main at screen time. A run's verdict would then depend on mutable state outside its pin (invariant `determinism`). | Heavy-slot hours lost to a rerun at a pin whose judge files are stale (today about 2.5 h; target 0) | 2026-12-31 |
| (b) An ad hoc `pgrep -f` or `pkill -f` matches its own shell | 2026-12-02 (watcher, todo 722) and 2026-12-03 17:31Z (the lead's kill loop); twice | Two mechanisms. A tool default: `tools/proc.py find/kill <regex>` excludes its own process tree (its pid, ancestors and descendants), never returns or signals its caller, and the runbooks and lead prompts use it instead of raw `pgrep -f`. A loud check for the ad hoc case: a Claude Code PreToolUse hook that refuses a Bash command whose `pgrep -f` or `pkill -f` pattern is neither bracketed nor `-x`, with the same matcher as `test_no_self_matching_pgrep.py`. The hook changes the harness's own settings, so per the SOP's guards no session adds it; the owner decides. The test keeps covering committed files. | Self-matches in ad hoc commands (2 in 2 days; target 0), read from the lead's notes and this todo's incidents | 2026-12-31 |
| (c) A migration with its own BEGIN and COMMIT, dry-run inside a rollback wrapper, commits | 2026-12-02 (lesson above) and 647 (2026-12-03); twice, so it becomes a check | A tool default: `tools/migration_dry_run.py <file>` copies the migration, rewrites its final COMMIT to ROLLBACK (it refuses a file with more than one COMMIT, a `VACUUM` or a `CREATE INDEX CONCURRENTLY`, which cannot roll back), runs it with `ON_ERROR_STOP` and prints the read-backs. Plus a loud check in the migration tests: any doc, runbook or `logs/lead` script that wraps `psql -f production/migrations/...` between `BEGIN` and `ROLLBACK` fails with the file and line. | Migrations committed by a dry run (2; target 0) | 2026-12-31 |
| (d) An abandoned `corpus_run` needs a hand `UPDATE ... status = 'failed'` | be3a2921, dcb7caa4 and b226f775 (superseded) and dd6898ae (2026-12-03); recurring | Delete the hand step: the runner's own CLI gains `--abandon <run_id> --reason <text>`. The runner is the table's single writer, so it writes the status, the time and the reason, refuses a run with a live step process, and logs it. Built only when no run imports the runner (it is live now), so it rides the next quiet window or re-pin batch. Until then the hand UPDATE is recorded in STATE with its reason. | Hand writes to `corpus_run` and `corpus_run_step` (each one today; target 0), read from the database log and STATE | first quiet window, then 2026-12-31 |
| (e) A chain hardcodes its run id and must be edited to re-arm | dd6898ae to 0380ad27 (2026-12-03); once in this form | No further action. Fixed today by a tool default: every chain source takes `RUN=${RUN:-...}` from the environment, so a re-arm passes the id and edits nothing. Seen once. If a chain without it appears, a test over `logs/lead/chain-*.sh` that refuses a literal run UUID outside a `${RUN:-...}` default is the next step. | Edits to chain sources at re-arm (target 0) | 2026-12-31 |

Ranking by heavy-slot hours saved per hour of build: (a) first (a read-only tool, about an hour, and it would have caught the 17:18Z rerun); (c) second (two occurrences, a small tool and a test); (b) third (the tool now, the hook on the owner's word); (d) when the runner is quiet; (e) none. No CLAUDE.md text is proposed. Every mechanism is a tool or a test, so the size budget is untouched.

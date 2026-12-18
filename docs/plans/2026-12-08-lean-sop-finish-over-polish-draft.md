# Lean SOP draft: finish over polish (owner 2026-12-08)

Status: draft, not adopted. Kept as a doc on main on purpose (owner, relayed 2026-12-17: "do 1 and 2"); the branch `wip/sop-lean` (commit c7ce8b0ca, "CLAUDE.md 5.65.0 draft: leaner SOP, same guards (owner review before landing)") is deleted once this file is on main. CLAUDE.md is not changed by it; the owner reviews any change to it.

What the draft changed (from its commit message): a finish-over-polish block (named blocker for any new pilot, gate, tool, watcher or stacked review; the ship rule; one watcher per run; a one-message handoff); Done-Coding with one independent review and a re-review only when the fix touches a counted result, a gate or a write; the determinism-proof pointer corrected to Research Invariants; 4,633 words down to 3,931.

## Finish over polish, as drafted

**Finish over polish (owner 2026-12-08):** the critical path (chain, 723 window, 442 battery, first counted edge test) is compute-bound; extra review lanes, pre-flights and watchers do not shorten it. Do not let perfection get in the way of excellence. Checkable rules:
- **Named blocker:** a new pilot, rehearsal, pre-flight, launcher, hold, gate, tool, watcher or stacked review needs a named blocker: a todo id or a failed check, written in the brief or commit body. None named, it does not start.
- **Ship rule:** a change that has passed its review and gates lands in that session. A later finding opens a todo; it does not reopen a review lane on the landed change.
- **Compute over rehearsal (owner 2026-12-03):** once a run is pinned, one small smoke, then the counted work; key moves land as one batch.
- **One watcher per run:** each running job has exactly one watcher, held by one session (a Monitor, or the lead's heartbeat check, never both).

## Handoff, as drafted

**Handoff:** a lead or worker hands off in one message: branch tips (name and sha), detached jobs (pid, log path, result line), held claims and the next item.

## Done-Coding, as drafted

The push is the only publishing boundary. Never switch branches in the shared checkout (it moves HEAD for every session): work in a detached scratch worktree off `origin/main` (`docs/reference/gotchas.md`), which has no `.venv`, so run `/home/bg/dev/indicagent/.venv/bin/pytest -n 0 -p no:cacheprovider <test>`. Always `git commit -m "..." -- <paths>`; never chain `git push` with a first-time commit. Before pushing, `git fetch`, rebase, read `git status -sb` (`git cherry -v origin/main HEAD` marks commits already upstream with `-`), then `git push origin HEAD:main` as a separate step.

```
1. Depth follows blast radius (owner 2026-12-01): what could a defect move (a counted result,
   a gate or run start, a shared write, a live service)? A check that cannot change the
   decision to commit is not run.
   - Always: /simplify, ruff, black, tools/check_glossary.py, and the tests that exercise the
     touched code (docs and planning: the test that consumes the files).
   - One independent /review when a defect could move a result, a gate or run start, a shared
     write or a live service (research and statistics code, launchers and guards, writers,
     migrations, anything a timer or unit runs). Skipped for offline tools and tests nothing
     live imports, runs or sources and that write nothing a gate or counted test reads. A tool
     used as proof (a verdict producer, a replay) is not offline.
   - Fix material findings. Re-review only when the fix itself touches a counted result, a
     gate or a write; otherwise the fix lands on the first review. A finding that cannot change
     a result, a gate or a write is a nit: record it in the commit body, do not loop.
   - Full suite (pytest tests/unit/ -n auto): when the change touches a module several areas
     import, a schema, a launcher or a pinned closure, and on the final head of a landing that
     rebases or stacks commits; otherwise the targeted tests.
   - Edits under src/intelligence/research/ or src/intelligence/statistics/ carry a
     determinism proof (Research Invariants); tools/gate.py runs it.
   - Before a commit leaves the session, whoever pushes it runs tools/lint_env_check.sh on
     that head (CI's mypy runs in a lint-only Python 3.13 env; the suite, ruff and black do not
     catch it). A new raise before a later use of an Optional field (ctx.ledger,
     ctx.contribution) moves the narrowing mypy expects.
2. Commit (the local hook tools/pre-commit.hook is NOT installed; CI mirrors its 9 checks).
3. Push; CI is the backstop: tools/ci_status.py --wait (no gh on this host). Then the ship
   rule applies: landed means done.
```

While a heavy job runs, run one suite at a time at `-n 4` with no `-q` (two hide the summary line); log `<label> start <time> head=<sha> (-n 4)` and `<label> suite exit=<n> <time>` to `logs/lead/suites/summary.log`. A job launched with `setsid -f` reports nowhere on its own: arm its one `run_in_background` waiter on the result line in the step that launches it.


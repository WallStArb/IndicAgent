---
status: pending
priority: P2
filed: 2026-10-14
source: evidence framework section 7 amendment (forward span reads)
owner: research
---

# Mechanical guard on ad hoc reads of the forward span

The snapshot builder, target kernel and `ic_measure` refuse any `end_exclusive` past
`alpha.validation.oos_start` before fetching. A direct SQL read of `market_data_ohlcv_tradeable`
by date is not restricted, and `tests/unit/test_market_data_ohlcv_boundary.py` only covers the raw
table. An ad hoc look at the forward span is therefore unlogged and can void the one-spend claim
without anyone knowing.

## Open

1. Decide the mechanism: a read-only DB role or view that caps `timestamp` at `oos_start` for
   research sessions, versus a logged-access approach (pg audit of reads past the cutoff).
2. Decide the sink for recorded looks. S6 is the sole writer of `research_run`, so non-run looks
   probably need their own table or log; do not widen `research_run`.
3. The role or view must move with the vintage roll (`oos_start` is write-once, so the roll path
   needs a defined update).
4. Allow-list the forward runner and the confirmation test explicitly.

## Done when

An ad hoc query past the cutoff from a research session either fails or leaves a record, and a
test proves both the refusal and the allow-listed paths.

## Status 2026-11-24 (todo consolidation pass)

No guard exists: no research role in `pg_roles`, no commit after 958e97a29.

## Design, phase 1 (2026-11-29, indicagent-e7 for lead 3d; lead rules before any code)

### Requirement, questioned (Musk step 1)

"No read of the forward span" is the wrong requirement. `alpha.validation.oos_start` is 2025-12-24T05:15:00Z (live APR), so the forward span is the last eleven months of every table, and the nightly, the audits, the verdicts, the stage and the agents' data-integrity work read it all day. A capped role or view on bars would break the data layer, and a filtering view returns fewer rows without error, which is a silent wrong answer. A read voids the one-spend claim only when it is a look: a signal-side value (a feature, regime, IC score or book series) set against forward-span outcomes. The kernel paths that build outcomes (snapshot, `panel.forward_returns`, `ic_measure`, the sweep recorder) already refuse `end_exclusive` past `oos_start`. What is left is an ad hoc query that reads a signal-side table over the forward span. Requirement: such a read is refused, or it runs with a declared reason and leaves a record. Bar-only reads stay free.

### Measured read paths (read-only, 2026-11-29)

- Every connection is the `postgres` superuser (`pg_stat_statements` since its reset on 2026-11-24: one role, 1,974 statements and 71,940 calls on bar and feature tables). `application_name` is blank on 20 of 26 sessions, so the database cannot tell a service from an agent today. `pgaudit` is not installed (preload holds only `timescaledb` and `pg_stat_statements`), and `log_statement` is `none`.
- Code readers of `market_data_ohlcv_tradeable`: 36 modules (services, ops scripts, kernels). The research entry points that build outcomes refuse past `oos_start`. No forward runner exists yet (no `BookTracker` or `BookPositionWriter` class), so its allow-list entry is prospective.
- Ad hoc readers, from 155 Claude Code transcripts in this project: 2,850 `psql` calls. 914 touch bar or feature tables, and 245 of those carry a forward-span date or `now()`. 9 of the 245 compute returns or ratios, and all 9 are split or scale checks on bars, not looks. Only 3 calls read a signal-side table (`feature_vectors`, `feature_ic_scores`, `market_regimes`, `research_run_series`) with a forward-span literal; one joined bars, and it was a coverage count. Observed looks: 0. Notebooks: none in the repo. The real threat path is a careless agent `psql` or inline Python in a Bash call, not a determined actor.

### Options

| | Mechanism | Silent failure | Careless read | Determined read |
|---|---|---|---|---|
| (a) | Non-superuser `research` role as the default for agent `psql` and scripts, with signal-side tables capped at `oos_start` by RLS or views | RLS and views drop rows without error (silent short answer); a role nobody connects as guards nothing, and CLAUDE.md and 2,850 recorded calls use `-U postgres` | caught only if every documented command changes; the superuser password stays known | slips through (`-U postgres`) |
| (b) | `pgaudit` object audit (an audit role granted SELECT on the signal-side tables logs every statement touching them, superuser included), parsed daily into a sink | none on the record itself; it cannot refuse, and service and agent statements are indistinguishable until connections set `application_name`; needs preload and a restart (owner, planned window) | recorded, after the fact | recorded |
| (c) | Tool-boundary guard: a Claude Code PreToolUse hook on Bash that refuses a `psql` or inline-Python SQL command reading a signal-side table unless it bounds time below `oos_start` or carries `-- forward_look: <reason>`, and records each allowed look | misses SQL inside a script file on disk and any session without the hook; parsing is conservative (no visible bound means refused), so it fails loud, not silent | refused at the moment of the read, which is the measured path | slips through (a script file or a hand typed in a terminal) |

### Recommendation

(c) now, with (b) as the backstop at the database image move (todo 654; check that the `timescaledb-ha` image ships `pgaudit`). (c) is the only option that refuses at the moment of the read on the one path the measurement shows, keys on the live APR value, breaks no timer or service (hooks see only Claude Bash calls) and needs no restart. (a) is rejected: under a known superuser password it is a silent non-guard, and row capping is a silent wrong answer. (b) alone cannot refuse and cannot tell services from agents today.

Residual risk, disclosed: a deliberate read from a script file or a human terminal is not refused until (b) lands, and after (b) it is recorded but not refused. The one-spend rule stays procedural for a determined actor, and the ledger discloses that.

Allow-list: the guard acts only on Claude Code Bash calls, so services, timers, the nightly, the stage, `ic_measure`, the sweep recorder, the forward runner and the confirmation test are never in its path. An agent that runs the confirmation test or the forward runner through their own entry points (not ad hoc SQL) is not matched. An ad hoc look the lead approves runs with `-- forward_look: <ledger id>`.

Vintage roll: the guard reads `oos_start` from `config_state` on every call (a few ms; the value is write-once), never from the clock. A roll is the ledgered write-once update path (migration 506's guard), and the guard follows it with no edit.

Sink: one append-only table `forward_span_look` (ts, session, cwd, statement, reason, oos_start), written by a single writer, `tools/forward_span_guard.py`. It is never `research_run` (S6 stays sole writer). At (b), the audit parser writes the same table with `source = 'pgaudit'`.

### Phase 2 build plan (after the lead rules)

1. Migration (next free number): `forward_span_look` plus an append-only trigger (no UPDATE or DELETE), with a CI-DB test.
2. `tools/forward_span_guard.py`: reads the hook JSON on stdin, extracts SQL from `psql -c`, heredocs and `python -c`, matches the signal-side table list (APR `alpha.validation.forward_span_guard.tables`, json, seeded with the four tables above), and decides allow (bounded below `oos_start`), record (a `forward_look:` reason), or refuse (exit 2 with the reason). Database down: refuse loudly.
3. `tests/unit/tools/test_forward_span_guard.py`: refusal of an unbounded and of a forward-dated signal-table read; allow of a bar-only read and of a read bounded below `oos_start`; record with a reason (fake sink); the bound follows a changed APR value; heredoc and `python -c` extraction; a database error refuses.
4. Owner step (sessions never edit their own hooks): add the PreToolUse Bash hook entry to the project `.claude/settings.json`, pointing at the tool; the exact JSON goes in the owner action sheet.
5. Ledger line declaring the guard, its residual risk and the table list; then (b) as an item of todo 654.

## Phase 2 status (2026-11-29, indicagent-e7)

Built under the lead's rulings ((c) now, (b) at 654; condition 1 redefined 2026-11-29 to a tripwire against careless reads, deliberate evasion out of scope): `tools/forward_span_guard.py`, migration 635 (`forward_span_look` append-only, APR `alpha.validation.forward_span_guard.tables`; `research_run` and its series left out, measured), tests `tests/unit/tools/test_forward_span_guard.py` and the live-DB `tests/unit/test_forward_span_guard_live.py` (CI DB job), `pglast` in `requirements.txt`, `tools/` in the census reader corpus, ledger 2026-11-29a, owner action sheet section 10 (the hook entry), todo 654 item 6 (pgaudit). Hook facts verified: PreToolUse hooks fire and exit 2 blocks in `bypassPermissions` mode (headless session with a scratch settings file); a command that cannot reach the database never opens it or waits on it (about 50 ms), so an outage never blocks Bash; with the database down the last cached list judges. Final independent review (careless-read scope): no careless read gets through in about 90 shapes; its ten findings are fixed (outage behaviour, timeouts, the exclusive-end bound, catalog lookups by name, the tracked settings file, the live test skipping until 635 is applied, the marker form, cache clock skew). `rebuild_code_key` unchanged (487f4ab434df). Replay: 1.31 percent of 15,463 recorded commands refused. Closes when the owner installs the hook and the verify step in the action sheet passes.

## Remaining: the owner's hook install (verified 2026-12-11)

Nothing is left to build: `tools/forward_span_guard.py`, migration 635 and both test files are on main, and `.claude/settings.json` holds no entry for the guard yet. The todo closes when the owner installs the hook and the verify step passes. The exact steps are `docs/operations/owner-action-sheet.md` section 10: (1) confirm migration 635 is applied; (2) add the PreToolUse Bash entry that section gives, with absolute paths to the main checkout's interpreter and `tools/forward_span_guard.py` and timeout 15, to `.claude/settings.json` in the main checkout; (3) commit and push that one file to main, because a worktree session reads its own commit's copy; (4) in a new session, an unbounded `select count(*) from feature_vectors` through psql is refused with a message starting `forward-span guard (todo 536)`, and the same query bounded below `oos_start` runs. Undo: delete the entry and start a new session. No session installs it, since sessions never edit their own hooks.

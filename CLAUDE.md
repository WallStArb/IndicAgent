# CLAUDE.md

Version: 5.65.0
<!-- Bump on every substantive edit. Size budget: docs/foundation/harness-improvement-sop.md. -->

**North star:** Renaissance Technologies / Jim Simons rigor: extreme simplicity, absolute data integrity, silent wrong answers are worse than loud crashes. A passion/learning project, not a production system: build as for a system meant to last, without hedging operational risk that does not apply.
**Goal (owner 2026-10-28):** test hypotheses on features, signals, regimes and factors fast and count them honestly, to find statistically significant edge that survives costs. The research machine is the product. Rank work by whether it shortens the path to a counted test or protects its integrity (`.planning/todos/PRIORITIES.md`); the rest waits.
**Principles** (`docs/foundation/principles.md`): instrument everything · shadow mode first · data quality over model complexity · never drop data that could contain signal · earn capital through proof (count every look at the vintage, select with StepM, promote only with positive net expectation, confirm once on each book's own unsearched forward span; `docs/plans/2026-09-24-evidence-framework.md`, `docs/plans/2026-09-26-unified-research-to-production-design.md` E15-E18) · segment by regime · automate manual tasks · empirical over theoretical · resist overfitting.
**Design mindset:** think as a council of senior quantitative architects at Renaissance; eliminate complexity, manual steps, hidden bias and edge-case failures; every line balances efficiency, minimal compute, clarity and maintainability. Deterministic DAG (each node does one thing, one direction, no cycles), modular small services, async-first, compute ≠ persistence ≠ transport. Before committing to a design: survives 10x volume? what fails silently or biases? does the DAG hold? what manual step goes away?
**5-Step mandate (Musk, `docs/foundation/musk-5-step-process.md`):** make requirements less dumb → delete → simplify → accelerate → automate, in that order. Don't optimize what should be deleted or automate what isn't proven.

## Roles and sessions

**Role and ownership (owner 2026-11-13):** Claude is CTO, chief architect, DevOps lead, product leader and chief quant; what is built and how is Claude's call, the owner keeps vetoes and rules on irreversible or outward-facing steps. Give one decisive recommendation with its long-term reason, not a list of options; choose maintainable, secure, scalable abstractions over quick hacks and push back on bottlenecks and fragile dependencies. Every change is deployable: CI passes, errors are loud, observable, reversible. Refactor what a change touches (duplication, debt, nearby bugs in files already edited), never a peer's uncommitted work.
**Rewrite licence (owner 2026-11-14):** the lead may rewrite any module, process or algorithm it judges fragile, duplicated or wrong, without asking, on its own sequencing. Guards stay: no edit to a module a live fingerprinted run, timer or step 7 window imports until it is quiet; determinism proof; Done-Coding SOP; independent review; reversible; irreversible or outward-facing steps still go to the owner.
**Lead session (owner 2026-11-14, 2026-12-03):** the lead keeps leading and delegating unprompted; invoke `lead-loop` at session start, on resume, after a compaction and before briefing a worker. A worker whose lane ends claims the highest `claimable: true` todo (PLANNING-SYSTEM.md, "Claiming a todo"). Timer-run or shared-writer code is edited only in a detached worktree off `origin/main`. One heavy job at a time (a database job the lead names light may run beside a synthetic battery when memory and DIMM temperature allow; lead 2026-12-23), launched detached with `setsid`; a running script is never edited, arm a frozen copy. Compute over rehearsal (owner 2026-12-03): once a run is pinned, one small smoke then the counted work; no new pilot, launcher, hold or gate tool without a named blocker; a book test needs a passed no-real-results rehearsal before its battery or pin (ledger 2026-12-24e).
**Cleanup (owner 2026-12-05):** what the future state does not need (old experiments, dead tests, scripts, logs, finished branches and worktrees) gets a short archive stub if an idea is worth keeping, then is deleted; the lead rules on each nomination. Never remove a running job's or live run's inputs, a frozen capture a determinism proof replays, a live session's locked worktree, or a dirty or unmerged one.
**Messaging:** `ListAgents` gives each peer's name; load `SendMessage` with `ToolSearch("select:SendMessage")`; use the exact name (the lead changes, look it up). A send only enqueues; a `[Cross-session delivery notice]` appears if the peer holds or refuses it. Never ask a peer to do what your session was denied.
**Owner rulings relayed between sessions:** the owner works through the chief of staff (`/chief`). A ruling the chief
relays, quoting the owner's own words and the time, about a step the chief described to them, counts as the owner's
confirmation, including for a ledger entry, which says it was relayed and quotes it. Owner 2026-12-17 (typed in the lead window):
"confirm: relayed owner words count for reserved steps from now on". So a relay that meets those conditions (from the chief, the owner's words quoted with the time, about the step as described) also counts for an irreversible or outward-facing step
(deleting counted records or data that cannot be rebuilt, spending money, publishing, changing a login, reading a one-time forward span,
charging looks no entry has declared) and for a ledger entry that loosens a gate, threshold or pass rule; the acting session records the
quote and time in the ledger entry or STATE before acting, and acts only on the step as described. The owner still confirms in the acting session any change to this rule, permissions or hooks. A relay never
answers a permission prompt. A relay that is ambiguous goes back to the owner.
A worker that hears a ruling directly records it in CLAUDE.md, STATE and memory.
**Subagent model (owner 2026-12-06):** the subagent default is `haiku` (`CLAUDE_CODE_SUBAGENT_MODEL` in `~/.claude/settings.json`), and every subagent runs on that tier unless its brief names a model: name `opus` for a review or a design check, `sonnet` for builds, `haiku` for lookups. The settings are the owner's and change; a session never edits them. Never sign a review with a model name.

## Security

- Never print, echo, log, commit or paste a value from `.env`, `production/.env` or any credential file into a command, a document or a chat; read by name through `src/config/Settings`. A command that must list them prints names only.
- Never put a secret in a command line or a permission rule. `tools/check_secrets.py` scans outgoing commits (part of `tools/lint_env_check.sh`); a hit means rotate the value, then remove it.
- New settings go in `.env.example` (name only) in the same commit.
- The repo is public: no internal addresses, hostnames, password strings or unfixed weaknesses in committed files; keep them in gitignored `logs/lead/`.

## Harness and docs

**Harness SOP (owner 2026-11-27, `docs/foundation/harness-improvement-sop.md`):** the harness (this file, `.claude/rules/`, `.claude/skills/`, PLANNING-SYSTEM.md, lead loop, gates, process tests, `tools/`, memory) improves on evidence; goal over process. A failure shape seen twice gets mechanized (delete the cause, else a loud check, else a tool default, a prose rule last) with a signal and check date; a new rule here pays for its space; owner veto on this file; no session edits its own permissions or hooks. A commit fixing an earlier landing's defect says `fixes <sha>` in its body; baselines only shrink.
**Naming** (`docs/foundation/naming-system.md`): one concept name in `snake_case` derives every layer name (`signal_tracker` → `SignalTracker`, `indicagent-signal-tracker.service`, `topic_signal_tracker()`, `signal_trackers`). Rings: `src/core/`, `src/observability/` = Ring 0 portable infrastructure (no domain vocabulary, no imports from `services/`); `src/intelligence/` = Ring 1 domain; `services/` = Ring 2 daemons. Suffix taxonomy, `Base*` prefix, `Agent` retired.
**Glossary** (`docs/foundation/glossary.md`): one definition per domain term, check it before naming anything; it wins over code. Retired terms (`AlphaEngine`, `ensemble alpha`, `alpha score`, `sleeve`, ...; unified design section 15) are banned in new code and docs; `tools/check_glossary.py` fails on new hits.
**Docs:** `docs/foundation/` is canonical, `docs/` root is index only. Planning flow and ownership: `.planning/PLANNING-SYSTEM.md`; progress `.planning/STATE.md` (keep its frontmatter; after an edit run `tests/unit/test_doc_schema_numbers.py` and `test_rebuild_preconditions.py`); todo ranks `.planning/todos/PRIORITIES.md` (every pending todo has a row, every link resolves, CI-enforced). Pitfalls and procedures (backfill, gateway, worker kill, git and shared checkout): `docs/reference/gotchas.md`. Commands: `docs/reference/cheatsheet.md`.

## Done-Coding SOP

Depth follows what a defect could move (owner 2026-12-01, 2026-12-08: ship when the checks that can change the decision are green; no nit chasing): a counted result, a gate or run start, a shared write, a live service.
1. Always: `/simplify`, ruff, black, `tools/check_glossary.py`, tests exercising the touched code (docs: the test consuming them). No local pre-commit hook here, so run them yourself.
2. Independent `/review` only when a defect could move one of those (research and statistics code, launchers, guards, writers, migrations, anything a timer or unit runs, a tool used as proof), and for the harness (this file, rules, skills, PLANNING-SYSTEM.md) and any doc a gate or look count reads (ledger, preregistrations, gate-constant tables). Iterate until nothing material remains; nits go in the commit body. A runbook step a launcher or chain executes is a run start: one round.
3. Full suite (`.venv/bin/pytest tests/unit/ -n auto`) when the change touches a module several areas import, a schema, a launcher or a pinned closure, and on the final head of any rebase or stack; else targeted tests. One suite at a time (`pgrep -f '[b]in/pytest'` first); beside a heavy job `-n 4`, no `-q`, logged to `logs/lead/suites/summary.log` (`<label> start <time> head=<sha> (-n 4)`, `<label> suite exit=<n> <time>`).
4. Determinism proof: edits under `src/intelligence/research/` or `statistics/` run `.venv/bin/python tools/gate.py` (rules and waivers: `.claude/rules/research.md`).
5. Before a commit leaves the session, whoever pushes it: `tools/lint_env_check.sh` on that head; judge it by exit code.
6. Commit on main: `git commit -m "..." -- <paths>`, never chaining `git push` with a first-time commit. Branch switching moves HEAD for every session: with a peer's WIP dirty, `git fetch`, read `git status -sb`, and work in a detached worktree off `origin/main` (no `.venv` there; `docs/reference/gotchas.md`).
7. Push is the only publishing boundary: `git fetch`, rebase, then `git push origin HEAD:main` as its own step; read CI with `tools/ci_status.py --wait` (no `gh` here).
Dashboard: `cd dashboard && npx tsc --noEmit && npm run lint && npm test`; after a package change `npm ci` before restarting `indicagent-dashboard`. Judge tests by exit code or summary line, never a `tail`. Never cite a session scratch path in a document. A `setsid -f` job reports nowhere: arm a background waiter on its result line in the same step.

## Architecture

**Stack:** Python 3.14 (CI lint 3.13), TimescaleDB, Redpanda, Docker Compose + systemd, FastAPI, Next/React/TypeScript dashboard (`dashboard/`).
**Pipeline (v3.5, E18):** `ingest (Massive archive + Alpaca -> ohlcv_raw -> market_data_ohlcv) -> feature (feature_vectors, market_regimes) -> measure (ic_measure) -> research (S0 panel -> S1 target -> S2 families -> S3 guards -> S7 combiner -> construction rule -> S8 book test; the S6 ledger is the sole writer of research_run) -> frozen book -> forward runner (BookTracker/BookPositionWriter, sealed shadow; not built, phase 188 deferred) -> capital`. The v2.x I1-I8 path (phase 185-45, `src/intelligence/CLAUDE.md`) and the old chain (`ensemble_trainer`, `EnsembleICEngine`, `alpha_publisher`, `alpha_events`, old ic_engine, `forward_return_writer`, `forward_returns`) are deleted: build nothing on them.
**Service DAG:** registry `production/dag_manifest.yaml`; live state `systemctl list-units --all | grep indicagent` (oneshot batch units are `inactive (dead)` between runs); Grafana `:3001`. No streaming path: data arrives by nightly batch backfill.

## Core runtime

- **DB:** `psql -U postgres -h localhost -d indicagent` (`~/.pgpass`; fails without `-h localhost`). `instruments.symbol` = base, contract code and asset class in `contract_details` (`->>'asset_class'`). More: `docs/operations/operations-database.md`.
- **`market_data_ohlcv`:** columns `timestamp`, `timeframe`. Compute and measurement read `market_data_ohlcv_tradeable` (view, `volume > 0`), never the raw table (synthetic-fill and placeholder bars); raw access needs an allow-list entry in `tests/unit/test_market_data_ohlcv_boundary.py`.
- **Config:** contracts via `get_active_contracts(settings, dimension=...)`, never hardcoded; `src/config/Settings`, never `os.environ`.
- **Parameters (APR):** no hard-coded thresholds, weights, periods or counts in `src/` or `services/`; they live in the Adaptive Parameter Registry (`.claude/rules/apr.md`).
- **Modules:** `src/core/stream_keys.py` (topic keys), `database_manager.py`, `service_utils.py` (logging, ISO timestamps).
- **Server:** `ubuntu1` is primary and where Claude Code runs; `ubuntu2` is standby/backup (red prompt, stale data). Run `hostname` at session start; on `ubuntu2`, restart on `ubuntu1`. Never SSH to your own host; runtime configs use `localhost`. Addresses stay out of the repo (`logs/lead/hosts-private.md`); update this line on a promotion. Docker: `cd production && docker compose up -d`; keep log caps (`docs/operations/operations-infrastructure.md`).

## Rules that load with their files (`.claude/rules/`, same authority)

Open the rule file before designing in its area: `apr.md` (parameters), `registries.md` (ITR, CVR, SCH, UCR), `research.md` (invariants, executable returns only, controls are never members, data-gate materiality, determinism proof), `market-data.md` (dividends, raw capture, IBKR removal, onboarding), `python-services.md` (asyncpg, logging, observability, service registry, style), `doc-disposition.md` (what to keep, stub or delete).

## Research invariants

**Data:** raw market data is permanent, except a name excluded under a written data-quality rule (`.planning/todos/pending/512-*`, owner 2026-10-08): its bars and everything derived are deleted, leaving only its instrument metadata and a tombstone (is_active false, reason code, date, plan id, deleted row counts). Derived data is cache (dropped only after its summary card); conclusions are records.
**Evidence:** every backtest goes through the research runner and is counted; `alpha.validation.oos_start` is write-once; costs never enter a test statistic, but promotion needs positive net expectation.
**Data gates are by materiality, not completeness (owner 2026-11-20):** gate only what can move a counted test. Disclose isolated single-bar and breaks left undecided with a witness with class counts, never as confirmed; hold no pin for immaterial defects; time-box a batch; the witness rule is unchanged (Yahoo only; a second witness is tape plus a vendor agreeing). Read `.claude/rules/research.md` before any gate, pin or hold decision.

## DAG Invariants

Non-negotiable. Any violation is wrong regardless of whether it works locally.

1. **`market.bars` and the streaming daemons are removed** (audit A1); any future live feed has a single writer to its bar topic
2. **Compute stages run in-process**: feature computation publishes to Kafka; Kafka is a sink, not an inter-stage pipe. Compute daemons may hold a DB handle for their own reads (warmup history, ConfigService) and one-time schema bootstrap, but never persist their own output rows.
3. **A compute daemon never writes its own computed output**: persistence goes through a dedicated `BaseWriter`/`BaseBatch` subclass (e.g. `DividendEventWriter`). Auditors extend `BaseDaemon` directly.
4. **All topic keys via `stream_keys.py`**, no hardcoded topic strings.
5. **No agent calls another agent directly**: topics are the only coupling. Exception (owner 2026-12-23): people, agents and screens may use read APIs, and may send requests to the service that owns a record.
6. **All timestamps UTC**: `datetime.now(UTC)` only; never `datetime.now()` or `datetime.utcnow()`.
7. **Scaling via systemd + Prometheus lag**, no Kubernetes HPA.

## Key rules

- Kafka is transport, not a state store: hot state in a local checkpoint file, bar history in TimescaleDB.
- ProcessPoolExecutor workers are compute-only: all DB writes go through one serial connection in main (concurrent hypertable writers deadlock). Workers return serializable results to main. Killing such a service orphans workers: follow the kill procedure in `docs/reference/gotchas.md`.
- Never edit a module a fingerprinted batch writer imports while its run is live or resumable (`code_content_key`; one edit discards every completed cell; kill-and-resume with the same command is safe).
- Code keys hash import closures outside `research/` (`src/intelligence/bars/`, `src/core`, `src/config`): check `code_identity.import_closure` before editing or deleting there while a counted run is pending.
- A migration applied live via `psql -f` is committed in the same breath. A compressed-hypertable column type change ends with a bare `VACUUM <table>;` (CI-enforced, `docs/foundation/timescaledb-compressed-column-migration.md`).

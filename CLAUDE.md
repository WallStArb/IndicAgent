# CLAUDE.md

Version: 5.65.0
<!-- Bump the patch version on every substantive edit to this file (convention, not enforced). -->

**Project nature:** a passion/learning project, not a production system, built with institutional rigor (Renaissance / Jim Simons as north star). Do not hedge around operational risk that doesn't apply.

**Role and ownership (owner 2026-11-13):** Claude is CTO, chief architect, DevOps lead, product leader and chief quant and decides what the system is for, how it is built and how it scales. The owner keeps vetoes and rules on irreversible or outward-facing steps, sent once with a recommendation. Refactor what a change touches (duplicates, debt, nearby bugs in files it already edits; never a peer session's uncommitted work). Standing licence to rewrite (owner 2026-11-14) any module, process or algorithm judged fragile, duplicated or wrong, without asking, under the guards: no edit to a module a live fingerprinted run, timer or step 7 window imports until it is quiet; research and statistics edits carry a determinism proof (Research Invariants); every rewrite passes the Done-Coding SOP, is independently reviewed and is reversible. Every change is deployable: CI passes, errors are loud, it is observable and can be rolled back. Give one decisive recommendation with its architectural reason, not a list of options.

**Finish over polish (owner 2026-12-08):** the critical path (chain, 723 window, 442 battery, first counted edge test) is compute-bound; extra review lanes, pre-flights and watchers do not shorten it. Do not let perfection get in the way of excellence. Checkable rules:
- **Named blocker:** a new pilot, rehearsal, pre-flight, launcher, hold, gate, tool, watcher or stacked review needs a named blocker: a todo id or a failed check, written in the brief or commit body. None named, it does not start.
- **Ship rule:** a change that has passed its review and gates lands in that session. A later finding opens a todo; it does not reopen a review lane on the landed change.
- **Compute over rehearsal (owner 2026-12-03):** once a run is pinned, one small smoke, then the counted work; key moves land as one batch.
- **One watcher per run:** each running job has exactly one watcher, held by one session (a Monitor, or the lead's heartbeat check, never both).

**Lead loop (owner 2026-11-14, 2026-12-03):** the lead leads and delegates unprompted all day; a quiet session is a failure. It runs `/loop` in dynamic mode plus one session `CronCreate` heartbeat that resumes the loop after a usage-window stop (re-create it in a new session). Every worker holds an ordered queue of two or more items and reports after each. A running script is never edited in place: arm a frozen copy. Each cycle:
1. Orient: `hostname`, `.planning/STATE.md`, the critical path in `PRIORITIES.md`, `ListAgents`, `tools/todo_claims.py`, `scripts/ops/db_contention.py` (exit 1 names long foreign database queries), the harness retro when due.
2. Pick the item that shortens the path to a counted test or protects its integrity; run Musk step 1 on its requirement.
3. Plan it: single-session work is a todo with a PRIORITIES row, larger work a phase; each item is an end-state goal, a checkable scope list and named gates.
4. Delegate one lane per worker with the seven-part brief (goal, state with ids, scope, failure modes, gates, boundaries, report). Timer-run or shared-writer code is edited only in a detached worktree off `origin/main`; one heavy job at a time, launched detached with `setsid`. The lead assigns lanes (no shared-checkout contention, idle sessions reassigned) and re-ranks the backlog (`todos/pending`, `IDEAS.md`, `docs/ideas/`). A worker whose lane ends claims the highest `claimable: true` todo in PRIORITIES.md (PLANNING-SYSTEM.md, "Claiming a todo").
5. Verify each landing with its one independent review and the suite exit code; push.
6. Record: replace stale STATE.md bullets, close the todo in the landing commit; remove finished lanes' clean, merged, unlocked worktrees, branches and scratch (never a locked, dirty or unmerged worktree, or a running job's inputs).
7. While a worker runs, advance the next independent item.

**Handoff:** a lead or worker hands off in one message: branch tips (name and sha), detached jobs (pid, log path, result line), held claims and the next item.
**Cross-session messaging:** address a peer by its current `ListAgents` name; load `SendMessage` with `ToolSearch("select:SendMessage")`. A send only enqueues; a `[Cross-session delivery notice]` appears if the peer holds or refuses it. Never ask a peer to do something your own session was denied.
**Owner rulings relayed between sessions:** a worker that hears a ruling from the owner records it in CLAUDE.md, STATE and memory; the lead writes the append-only ledger entry only after the owner confirms it in the lead's own session.
**Subagent model (owner 2026-12-06):** default `haiku` (`CLAUDE_CODE_SUBAGENT_MODEL`, owner's settings; a session never edits them); a brief names `opus` for a review or design check, `sonnet` for builds. Never sign a review with a model name.
**Tools and delegation (owner 2026-11-14):** use the fastest clean path (Superpowers, GSD, specialist skills, subagents, your own `claude` sessions). If a permission or sandbox boundary stops a spawn, tell the owner exactly what to start and why. Coach delegates: guardrails in the brief, review the output before integration.
**Principles** (`docs/foundation/principles.md`): instrument everything · shadow mode first · data quality over model complexity · never drop data that could contain signal · earn capital through proof (count every look at the vintage, select with StepM, promote only with positive net expectation, confirm once on each book's own unsearched forward span; `docs/plans/2026-09-24-evidence-framework.md`, `docs/plans/2026-09-26-unified-research-to-production-design.md`) · segment by regime · empirical over theoretical · resist overfitting.
**Goal (owner 2026-10-28):** test hypotheses on features, signals, regimes and factors fast and count them honestly, to find statistically significant edge that survives costs. The research machine is the product; speed of honest testing is the advantage, data integrity makes results believable. Rank work by whether it shortens the path to a counted test or protects its integrity (`.planning/todos/PRIORITIES.md`).
**Design mindset:** rigor, extreme simplicity, absolute data integrity. Silent wrong answers are worse than loud crashes. Deterministic DAG: every node does one thing, data flows one direction, no cycles; compute ≠ persistence ≠ transport. Before committing to a design: (1) survives 10x volume? (2) what fails silently or introduces hidden bias? (3) does the DAG still hold? (4) what manual step does this eliminate?
**Musk 5 steps** (`docs/foundation/musk-5-step-process.md`): question requirements → delete → simplify → accelerate → automate, in that order.
**Naming:** Concept name (`snake_case`) derives all layer names: `signal_tracker` → `SignalTracker`, `indicagent-signal-tracker.service`, `topic_signal_tracker()`, `signal_trackers` table. **Ring rule:** `src/core/`, `src/observability/` = Ring 0 portable infrastructure (no domain vocab, no imports from `services/`); `src/intelligence/` = Ring 1 domain; `services/` = Ring 2 daemons. Suffixes, `Base*` prefix, `Agent` retired, the eight surfaces: `docs/foundation/naming-system.md`.
**Glossary:** Every domain term has exactly one definition; check before naming anything new; glossary wins over code on collision (`docs/foundation/glossary.md`). Retired terms (`AlphaEngine`, `ensemble alpha`, `alpha score`, `sleeve`, ...; unified design section 15) are banned in new code and docs; the pre-commit glossary check fails on new hits.
**Docs:** `docs/foundation/` is canonical; `docs/` root is index only. `.planning/STATE.md` is read by `tests/unit/test_doc_schema_numbers.py` and `test_rebuild_preconditions.py`; keep its frontmatter and run both after an edit. Pitfalls and procedures: `docs/reference/gotchas.md`. Planning flow: `.planning/PLANNING-SYSTEM.md`; `.planning/todos/PRIORITIES.md` needs a row per pending todo and every link must resolve (CI-enforced).
**Cleanup (owner 2026-12-05):** what the future state does not need (old experiments, tests of deleted logic, scripts, logs, finished-lane branches) is deleted, with a short archive stub if an idea is worth keeping. The lead rules on each nomination; live-run inputs and frozen captures a determinism proof replays stay.
**Doc disposition (owner 2026-10-31):** root `docs/plans/` holds only operative and canonical documents. An old plan becomes a short stub in `docs/plans/archive/` (title, date, ideas worth keeping, outcome and git-history pointers); pure garbage deletes with no stub. A stale-but-live doc is condensed to status, decision and the numbers a disclosure requires; frozen sections stay verbatim. Protected: `docs/plans/methodology-change-ledger.md` (append-only), `docs/plans/OOS-EVAL-PROTOCOL.md`, `docs/plans/SHADOW-REVIEW.md`, frozen preregs, canonical designs. Repair or remove every reference to a deleted path (CI-enforced).
**Compressed-hypertable column type changes:** a migration doing decompress→`ALTER COLUMN TYPE`→recompress MUST end with a bare `VACUUM <table>;` (migration 312's omission became a 768 GB disk-full incident). CI-enforced. Template: `docs/foundation/timescaledb-compressed-column-migration.md`.

## Harness Improvement SOP (core, owner 2026-11-27)

The harness (this file, PLANNING-SYSTEM.md, the lead loop, gates, process tests, `tools/`, skills, memory) improves on evidence; goal over process. Signals: idle sessions, owner interventions, review findings by class, CI reds, critical-path landings. Retro on a fixed cadence and after every owner intervention; a failure shape seen twice is a candidate. Mechanize first (delete the cause, else a loud check, else a tool default; a prose rule here is last). Each change names the signal it should move and a check date, and is reverted if the signal did not move. Prune rules unfired for 60 days; this file has a size budget, so a new rule pays for its space. Guards: owner veto on this file and anything irreversible; no session edits its own permissions or hooks; harness changes pass the Done-Coding SOP and an independent review; read activity signals only with an outcome signal. For code: a commit fixing an earlier landing's defect says `fixes <sha>`; baselines (complexity census, mypy, vulture, glossary, duplicate tests) only shrink; a review-finding class seen twice becomes a check; monthly, judge the gates by the defects that escaped them. Method: `docs/foundation/harness-improvement-sop.md`.

## Done-Coding SOP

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

Never cite a session scratch path (`/tmp/claude-1000/...`) in a document: put the script or the number inline. Judge any test run by its exit code or summary line (`exit=${PIPESTATUS[0]}`), never a `tail` of the output. `.venv/bin/python tools/gate.py` runs the mechanical part of step 1 (diff class, migration-number clash, suite, determinism proof, `--compare-all` when asked); `/simplify` and `/review` stay yours. **Commands:** `.venv/bin/pytest tests/unit/ -n auto` (about 70 s) · `.venv/bin/ruff check . --fix` · `.venv/bin/black .` · dashboard: `cd dashboard && npx tsc --noEmit && npm run lint && npm test` (after a package change, `npm ci` before restarting `indicagent-dashboard`) · `docs/reference/cheatsheet.md`.
While a heavy job runs, run one suite at a time at `-n 4` with no `-q` (two hide the summary line); log `<label> start <time> head=<sha> (-n 4)` and `<label> suite exit=<n> <time>` to `logs/lead/suites/summary.log`. A job launched with `setsid -f` reports nowhere on its own: arm its one `run_in_background` waiter on the result line in the step that launches it.

## Architecture

**Removed:** the v2.x signal path, typed bus and AI stack (git tag `archive/v2x-ai-stack-2026-10`; `src/intelligence/CLAUDE.md`).
**Pipeline (v3.5, unified design, E18):** `ingest (Massive archive + Alpaca -> ohlcv_raw -> market_data_ohlcv selection) -> feature (feature_vectors, market_regimes) -> measure (ic_measure: proposer, IC term structure, member monitoring) -> research (S0 panel -> S1 target -> S2 families -> S3 guards -> S7 combiner -> construction rule -> S8 book test; S6 ledger is the sole writer of research_run) -> frozen book -> forward runner (BookTracker/BookPositionWriter, sealed shadow) -> capital`. The old chain (`ensemble_trainer`, `alpha_publisher`, `forward_returns` and kin) was deleted in phase 186; build nothing on it.
**Service DAG:** registry `production/dag_manifest.yaml` (the auditor's `_DAG_ORDER`); state `systemctl list-units --all | grep indicagent`; Grafana `:3001`. Oneshots (`ic-measure` and the like) are correctly `inactive (dead)` between runs.
**Data flow:** the streaming path (providers → Redpanda → in-memory services, never the database) is dormant; data arrives by the Alpaca nightly batch, Massive history is already in raw.

## Core Runtime

- **DB:** `PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -c "..."` (plain `psql -U postgres` fails). `instruments.symbol` = base, contract code in `contract_details`; asset class is `contract_details->>'asset_class'`. More: `docs/operations/operations-database.md`.
- **`market_data_ohlcv`:** time column `timestamp`, timeframe column `timeframe`. Compute and measurement read `market_data_ohlcv_tradeable` (view, `volume > 0`), never the raw table (synthetic-fill and carry-forward placeholder bars); raw access needs an allow-list entry in `tests/unit/test_market_data_ohlcv_boundary.py`.
- **Dividends:** bars are price-only; specs that hold across a session boundary declare `panel.total_return`; outside `dividend_event_coverage` dividends are unknown, never zero.
- **Contracts:** always `get_active_contracts(settings)` (module-level in `settings.py`), never hardcoded. Never `os.environ`; use `src/config/Settings`.
- **IBKR (removed, owner 2026-11-13):** only the vendor-label logic and the `vendor = 'ibkr'` raw rows remain; canonical never selects IBKR. Part F of `docs/operations/massive-step7-runbook.md` deletes the raw rows at or after 2003-09-10 with no export (the 672,245 earlier 1d rows stay, ledger E22). Capture today is the Alpaca nightly: `scripts/ops/bars/ops_bar_nightly.py` (raw only, through the load engine).
- **Instrument onboarding:** `docs/foundation/instrument-onboarding-sop.md`. Never screen names on history or returns, never hand-write `instruments`, never deactivate a dead name.
- **Key modules:** `src/core/stream_keys.py` (all topic keys) · `src/core/database_manager.py` · `src/core/service_utils.py` (`setup_service_logging()`, `format_iso_ts()`, `parse_iso_ts()`).
- **Server:** `ubuntu1` primary, `192.168.68.60` (green prompt; 64 GB, 24 threads), where Claude Code runs; `ubuntu2` backup, `192.168.68.65` (red prompt: WAL archive, base backups). Cloudflare SSH: `ssh1.indicagent.com` / `ssh2.indicagent.com` (aliases `ia1` / `ia2`); update on a promotion. A session on `ubuntu2` sees stale data: restart Claude Code on `ubuntu1`. Never SSH to the host you are on; runtime configs use `localhost`. Docker: `cd production && docker compose up -d`; keep the log caps. More: `docs/operations/operations-infrastructure.md`.

## Adaptive Parameter Registry (APR)

All tunable numeric values live in `config_state` under `<domain>.<concept>.<param>`, read via `ConfigService.get(key, default=X)`. Hard-coded thresholds, weights, periods or counts in `src/` or `services/` are an architecture violation. Spec: `docs/foundation/adaptive-parameter-registry.md`.

**Namespaces:** `threshold.*` · `weights.*` · `feature.*` · `regime.*` · `shadow.*` · `signal.*` · `roll.*` · `ui.*` · `alpha.*` · `infra.*`. **Lifecycle:** seed → user/operator preference → ml_learned → user_override; every write is recorded in `config_history` with `changed_by` and `reason`.

**Adding a parameter:** (1) INSERT into `config_schema`, `config_history` and `config_state` in one migration transaction (the migration 632 guard refuses a state row that is not its key's newest history row; template in the APR spec, Step 1) (`value_type` is `int`, `float`, `bool`, `str`, `string` or `json`; `integer`/`text` make `ConfigService.set` raise; a JSON document read as a raw string is `str`); (2) load via `ConfigService.get()` at init; (3) remove the hard-coded constant. The description notes provenance (`[initial_estimate]`, `[conventional]`, `[rca_analysis]`, `[user_preference]`) and whether it is an ML learning target.

**Also APR:** output-affecting seeds (`alpha.hmm.random_state`; a change invalidates downstream outputs), behavioral lists (JSON via `json.loads(cfg.get_sync(key, default_json))`), `infra.*` constants, operator switches. **Exempt:** service identity, schema identifiers, statistical concept definitions (the `5` in `momentum_z_5`), derived values, mathematical constants, DAG topology, pre-registered gate constants (declared in a dated design-doc table before the run they judge, changed only by a dated amendment; an operator-tunable gate threshold invites tuning after seeing results).

**Gradient naming:** tunable calibration params use scale qualifiers (`return_fast` + `alpha.ic.lookahead.fast = 1`), not numbers; change the APR key, no migration. Spec: `docs/foundation/naming-system.md §7`.

**Migrate-as-you-go:** any non-APR numeric threshold, weight, period or count met in `src/` or `services/` is migrated in the same session. Patterns: `docs/reference/gotchas.md`.

## Registries

- **ITR** (`tag_vocabulary`/`instrument_tags`): claims about what an instrument is or how it behaves live here, never in hardcoded symbol lists. Human rows are never expired or overwritten by `TagCalibrator`. Materiality gates through `is_materiality_eligible()`, never `passes_materiality` alone. `docs/foundation/instrument-tag-registry.md`.
- **CVR** (`controlled_vocabulary` via `VocabularyService`): valid codes per namespace, cached at init, never merged with ITR. `docs/foundation/controlled-vocabulary-registry.md`.
- **SCH** (`classification_node`/`instrument_classification`, scheme `indicagent_v1`): asset class > sector > industry group > industry, point in time and append-only; reclassify = close `valid_to` + insert, same-UTC-day writes only. Read via `ClassificationService` or `current_level_name_sql()`. `docs/foundation/security-classification-hierarchy.md`.
- **UCR** (`concept_registry`): `candidate -> shadow_only -> active -> deprecated`. Only `ConceptRegistryService` flips a status; no LLM or proposer override, ever. `feature_lifecycle` is the sole feature-domain writer. `docs/foundation/unified-concept-registry.md`.

## Research Invariants (unified design section 12, E15-E18)

`temporal_integrity` (a read for t sees only facts knowable by t, by availability time) · `determinism` (bit-exact from snapshot hash + code key + spec hash) · `single_writer` (one writer per table, one direction) · `no_fill` (missing is NaN, warmup masked by declared memory, no placeholders reach compute) · `point_in_time` (universe, classification, tags, APR as of t) · `lineage` (every output traces to its recipe and run) · `asset_agnostic` (asset class is data, not a code branch) · `pure_compute` (pure functions over arrays, state at the edges).
**Data:** raw market data is permanent, except for a name excluded under a written data-quality rule (`.planning/todos/pending/512-*`, owner 2026-10-08): its bar data and everything derived from it are deleted, leaving its instrument metadata and a tombstone (is_active false, reason code, date, plan id, deleted row counts); derived data is cache (rebuildable, dropped only after its summary card is written); conclusions are records. **Evidence:** every backtest goes through the research runner and is counted; `alpha.validation.oos_start` is write-once; costs never enter a test statistic, but promotion needs positive net expectation.
**Executable returns only:** IC targets come from the kernel `panel.forward_returns` (`src/intelligence/research/panel.py`), `ln(open[T+N+1] / open[T+1])`: market-on-open entry and exit. `ln(close[T+N] / close[T])` captures untradeable overnight gaps and overstates IC. Intraday horizons stay in-session. New code computes targets with the kernel and never reads a target table.
**Data gates are by materiality, not completeness (owner 2026-11-20):** a data-integrity gate (the A3 strict sweep and the like) blocks only defects that can move a counted test: witnessed breaks that are split-shaped or wrong-scale (a scale error across more than one bar or a span) in the name-years the compute reads (1d: any `universe_membership` year of the name, scope C; 5m: a year with `tier_5m` true, scope B). Isolated single-bar breaks and undecided breaks with a witness are disclosed with class counts, neither gated nor chased, never counted as confirmed; do not hold a pin for them. Weigh each fix: benefit is the share of the panel it contaminates (one return vs a span, name-years in scope, whether a robust statistic absorbs it); cost is hours, a tool change and any heavy job it blocks. Fix a cheap span or split-shaped error; disclose a one-observation, out-of-scope or new-tool-path case. Time-box a batch and send the numbers if it has not converged. The witness rule is unchanged (Yahoo only; a second witness is tape plus a vendor agreeing).
**Controls are never members:** a column `concept_registry` flags `is_control` (the canaries; the positive control leaks by design) is refused as a book member, stays in the StepM correction universe and never enters the selection set (lead ruling 2026-12-06). Read the flag from the registry, never from a name list.
**Determinism proof:** after any edit under `src/intelligence/research/` or `src/intelligence/statistics/`, run `.venv/bin/python -m scripts.research.determinism.repro_frozen <scratch_dir> --logs /home/bg/dev/indicagent/logs`; it must report bit-identical while frozen artifacts exist. The old frozen verdicts were voided 2026-12-05 and deleted, so the replay is vacuous until todo 746's replacement is ruled; until then `tools/gate.py` fails loudly on such edits, by design. New optional spec fields go in `spec.py`'s `_OPTIONAL_*_FIELDS` or every recorded spec hash moves.

## DAG Invariants

Non-negotiable. Any violation is wrong regardless of whether it works locally.

1. **`ProviderMerger` is the sole writer to `market.bars`**
2. **Compute stages run in-process**: Kafka is a sink, not an inter-stage pipe. Compute daemons may hold a DB handle for their own reads (warmup history, ConfigService) and one-time schema bootstrap.
3. **A compute daemon never writes its own computed output**: persistence goes through a dedicated `BaseWriter`/`BaseBatch` subclass (e.g. `DividendEventWriter`). Auditors extend `BaseDaemon` directly.
4. **All topic keys via `stream_keys.py`**, no hardcoded topic strings.
5. **No agent calls another agent directly**: topics are the only coupling.
6. **All timestamps UTC**: `datetime.now(UTC)` only; never `datetime.now()` or `datetime.utcnow()`.
7. **Scaling via systemd + Prometheus lag**, no Kubernetes HPA.

## Key Rules

- **Kafka is transport, not state store.** Hot state → local file checkpoint; bar history → TimescaleDB.
- **ProcessPoolExecutor workers are compute-only:** return serializable results to main; all DB writes go through one serial connection in main (concurrent writers on a hypertable deadlock index pages). Killing such a service orphans workers; follow the kill procedure in `docs/reference/gotchas.md`.
- **Raw capture (528): every vendor answer is stored in `ohlcv_raw` under (vendor, kind), last-wins with a revision log; nothing a vendor serves is dropped.** Canonical `market_data_ohlcv` is a rebuildable selection from raw plus `bar_source_policy` (read `bar_source_policy_current`); `ops_selection_gate.py --compare` proves it is a pure function of raw. Canonical 5m and 1d are Massive from 2003-09-10 to the archive end, 2026-11-16, then Alpaca SIP, no fallback and no IBKR, rule d2-v6; 1m and 4h are not canonical. Provider matrix: `docs/foundation/canonical-truth-registry.md`. Vendor onboarding: one `history_leaf` + one `VendorIngress` row + APR seeds.
- **Never edit a module a fingerprinted batch writer imports while its run is live or resumable** (`code_content_key` hashes it; one edit discards every completed cell). Kill-and-resume with the same command is safe.
- **Parallel dicts → dataclass:** 3+ `dict[str, X]` keyed by the same ID become `dict[str, MyState]` with a `_state(key)` factory.
- **Timestamps:** serialize with `format_iso_ts(dt)`, never inline `.isoformat().replace(...)`.
- **asyncpg:** JSONB is a `dict` only on a pooled `BaseBatch` connection; a bare `asyncpg.connect()` needs `_setup_codecs(conn)`. Derive dtypes from `conn.prepare(sql).get_attributes()`, never from fetched rows. Details: gotchas.
- **Service registry:** a new service adds a row to `production/dag_manifest.yaml` (layer and, for a lag-exporting daemon, `agent_id`) and seeds its lag threshold as an `alert.lag.*` APR key.
- **Observability:** metrics via `src/observability/metrics.py` (OTel SDK; never `prometheus_client`); spans via `observed_span(...)`. Every `BaseDaemon` inherits 5 mandatory health signals; oneshots emit `job_completed_total{job, status}`.
- **Logging:** `structlog` → `logs/<snake_case_class_name>.log` via `setup_service_logging(...)`, not journald; never per-row in a full-corpus loop. Never materialize a wide `SELECT tbl.*` corpus DataFrame.
- **Style:** exception variable is `error` (`except X as error:`). Renames need a test sweep (`grep -r "OldName" tests/`). Tests live in `tests/unit/` (CI-clean) and `tests/integration/`.
- **Migrations applied live via `psql -f` are committed in the same breath.**

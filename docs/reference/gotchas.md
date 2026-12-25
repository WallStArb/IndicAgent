# Gotchas & Rare Pitfalls

**Version:** 2.18
**Status:** current
**Last Updated:** 2026-10-08 (plan 185-43: fetch bookkeeping table dropped, split history, the fetcher replaces the pipeline CLI and lease)

Real issues that burned once — reference when touching the relevant area. Add here when you get burned.

## asyncpg

- **JSONB**: asyncpg returns `dict` directly — no `json.loads()`. Pass dicts for jsonb columns — never `json.dumps()`.
- **Timestamps**: asyncpg returns `datetime` objects, not strings.
- **UUIDs**: always `str()` before JSON/Kafka serialization.
- **LEFT JOIN NULL trap**: `dict.get(key, default)` fails when a LEFT JOIN produces a row where the key exists but is NULL — use `val if (val := row.get(key)) is not None else default`.
- **`conn.fetch()` must be consumed inside the context manager block**: assigning outside `async with get_connection()` risks `NameError` if `fetch()` raises.
- **`get_connection()` test mocks**: returns an async context manager, not a coroutine — mock with `MagicMock(side_effect=async_cm_func)` not `AsyncMock`. `AsyncMock` wraps the return in a coroutine and breaks `async with`.
- **A chunked-insert helper called inside an open `conn.transaction()` must take that same `conn`, never `pool.acquire()` a second connection**: if the transaction's own uncommitted DELETE (or any write) touches the same PK rows the chunk INSERT targets, Postgres blocks the INSERT until the DELETE's transaction resolves (`XactLockTableWait`) — but if the DELETE's transaction is being driven by the same sequential async code that's `await`ing the chunk INSERT, neither side can ever resolve. Self-deadlock within one process, broken only by `statement_timeout` (server default 30min). Confirmed live 2026-08-30 in `alpha_publisher.py`'s `_flush_chunk` (todo 351): it acquired a separate `wconn` for its `INSERT ... ON CONFLICT DO NOTHING`, whose target PKs (`event_id` encodes `weight_version`) exactly matched the rows an open `DELETE FROM alpha_events WHERE weight_version = $1` on `conn` had just removed — two consecutive production runs hung for exactly ~30min and wrote zero new rows before this was fixed. `ensemble_trainer.py` and `ic_engine.py`'s equivalent full-replace paths already thread one connection through DELETE+INSERT correctly; `alpha_publisher.py` was the sole outlier.

## Database

- **TimescaleDB migration**: Never use pg_dump/restore for hypertables — chunks do not restore cleanly. Use raw volume copy: `docker run --rm -v old-vol:/src:ro -v new-vol:/dst alpine sh -c "cd /src && cp -a . /dst/"`. Also: `pg_dump` with `2>&1` corrupts `--Fc` binary output — always redirect stderr separately.
- **psycopg2 → psycopg (psycopg3) migration (2026-08-03), two silent behavior changes**: (1) a bare `with conn:` on an already-open connection **closes** it on exit under psycopg — psycopg2's `with conn:` only committed/rolled back and left it open. Any caller-owned connection reused across multiple calls (e.g. a per-feature loop calling the same helper many times on one connection) will die after the first call. Fix: `with conn.transaction():` — commits/rolls back identically, never closes (confirmed empirically). (2) `conn.commit()`/`cur.commit()` with no explicit offsets/args commits whatever the driver's *last actual fetch/position* was — it does **not** pick up a prior bare `seek()`/state change with nothing else in between. Concretely bit us in `KafkaConsumerClient.skip_lag_if_needed()` (unrelated confluent-kafka API, same root shape): `commit()` right after `seek(OFFSET_END)` silently committed the stale pre-seek offset. Always resolve the target explicitly and pass it, don't rely on implicit "current position." `execute_values`/`execute_batch` have no direct psycopg3 equivalent — `execute_batch(cur, sql, rows)` → `cur.executemany(sql, rows)` (psycopg 3.1+ batches this internally); `execute_values`' single UPDATE-FROM-(VALUES) statement has no drop-in replacement, rewrite as a plain per-row `UPDATE ... WHERE <composite key> = %s` and call via `executemany()`. `psycopg2.extras.RealDictCursor` → `conn.cursor(row_factory=psycopg.rows.dict_row)` (works combined with a named/server-side cursor too). `psycopg2.extras.register_uuid()` has no equivalent and isn't needed — psycopg adapts `uuid.UUID` natively. Named server-side cursors + `.itersize` chunked streaming (the OOM-prevention pattern in `ic_engine.py`) ported with zero API change — confirmed identical semantics.
- **Disable compression order**: Must `SELECT decompress_chunk(...)` on all compressed chunks BEFORE `ALTER TABLE SET (timescaledb.compress = false)` — the ALTER fails if any chunk is still compressed.
- **Migration numbering**: always `ls production/migrations/ | sort -V | tail -3` to confirm the actual current max before assigning a new number — a doc's claimed "next migration" can be stale if a migration landed without every cross-reference being updated.
- **Hypertables don't support `CREATE INDEX CONCURRENTLY` or `ADD CONSTRAINT ... USING INDEX`** (confirmed on TimescaleDB 2.27.1): both error outright ("hypertables do not support concurrent index creation" / "...adding a constraint using an existing index"). A migration that drops an old unique constraint and expects to replace it with a concurrently-built index will fail the build step but the drop can still succeed if sequenced naively — always build-and-verify the replacement index first (`SELECT 1 FROM pg_indexes WHERE indexname = '...'` inside a `DO` block), then drop the old constraint, never the reverse. Converting a `UNIQUE` constraint to a declared `PRIMARY KEY` on a live hypertable therefore requires a full blocking index rebuild (no zero-downtime path exists) — usually not worth it since `NOT NULL` + `UNIQUE` is functionally equivalent to a PK for dedup/`ON CONFLICT` purposes.
- **Compressed chunks make `UPDATE` cost nothing like a `SELECT`/`EXPLAIN` would predict** (todo 149, `market_data_ohlcv`, 248/250 chunks compressed): any mutating row in a compressed chunk forces decompress-then-modify, and a correlated `EXISTS`/`IN` subquery driven from the large source table (not the small known-target population) can silently balloon into a near-full-table scan. A read-only test is not evidence the write is cheap. Fix pattern: drive joins from the small target set, add a literal time-range bound when the target population is fixed, and `decompress_chunk()` the affected chunks first — neither alone was sufficient in practice.
- **High chunk count makes per-row `UPDATE`/`DELETE` pay a per-execution chunk-routing tax, invisible to `EXPLAIN` on a single row** (todo 161, `alpha_frames`, 1034 chunks): measured 29 rows/sec writing through the hypertable vs. 10,423 rows/sec (358x) writing the identical rows directly to their resolved `_timescaledb_internal.<chunk>` table, on the same connection. `EXPLAIN ANALYZE` showed 0.86ms single-row execution — the ~34ms/row gap was TimescaleDB's runtime chunk-exclusion overhead, paid on every execution regardless of asyncpg prepared-statement reuse across a batch. Not disk I/O (confirm via `iostat -x 1`, should show near-0% util) or lock contention (confirm via `pg_stat_activity.wait_event` — empty means on-CPU, not waiting). Reusable fix pattern (from the deleted v2.x `counterfactual_tracker` service, git history): `_load_chunk_index`/`_route_chunk` (fetch `timescaledb_information.chunks`' ranges once per run, binary-search each row's target chunk, write directly to it). Full investigation method: `docs/foundation/performance-investigation-sop.md`.
- **`pg_total_relation_size('market_data_ohlcv')` returns ~32 kB on a hypertable — size lives in the chunks**: use `hypertable_size('market_data_ohlcv')` and `timescaledb_information.chunks` for size and compression state.
- **`bar_ts = ANY(<array>)` does not chunk-exclude cleanly on a compressed hypertable, unlike `BETWEEN`** (todo 356, `feature_vectors`/`forward_returns`, 84-85/85 chunks compressed): `_compute_cross_sectional_tf`'s chunked fetch (the since-deleted `ic_engine` service) took 95+ minutes and hadn't finished on the corpus's largest cross-sectional cell; `EXPLAIN (ANALYZE, BUFFERS)` showed the `ANY(<5000-element array>)` predicate expanding into a per-compressed-batch `OR`-chain of `_ts_meta_min_1`/`_ts_meta_max_1` range checks — one clause per array element, re-evaluated per batch (`O(batches × len(array))`) — instead of a single range exclusion. Fix: add a redundant `col BETWEEN array[0] AND array[-1]` predicate ahead of the `ANY()` clause when the array is a contiguous sorted slice (true here — `ts_chunk` is always a slice of an `ORDER BY ts` result). Measured 10,218ms → 315ms (~32x) on a representative chunk; correctness verified via matching row-count + order-sensitive checksum on real data.

- **A killed Python asyncpg client doesn't always close its server-side backend connection**: check `pg_stat_activity` for a backend still `active` with an old `xact_start` well after the owning process is confirmed dead (`ps -p <pid>` returns nothing) — don't assume the kill rolled back the transaction. `SELECT pg_terminate_backend(<pid>)` it directly.
- **`compressed_hypertable_write_session` (`services/batch_support/write_session.py`, hardened for `feature_vectors`/`feature_ic_scores` only) decompresses ALL compressed chunks of the whole table, not just the chunks a scoped write (e.g. `--symbols IHF`) will touch** — deliberate, incident-hardened design (2026-08-13/14), not a bug. Confirmed live 2026-09-22: a single-symbol `backfill_feature_factory.py --compute-only --symbols IHF` run took `AccessExclusiveLock` on ~40 `feature_vectors` chunks (plus their `compress_hyper_*` counterparts) for its whole decompress→write→recompress duration, blocking a concurrently-running `ensemble_trainer.py`'s unrelated read queries on the same table for ~10 minutes. Any write to either hardened table is a corpus-wide exclusive-lock operation regardless of how narrowly it's scoped — never run one concurrently with anything else that reads `feature_vectors`/`feature_ic_scores`, not just other writers.
- **TimescaleDB runs in Docker (`timescaledb` container)**: `pg_stat_activity.client_addr` shows the docker bridge gateway (`<docker-address>`), not a per-host-process identifier — correlate connections to a host PID via the backend PID / connection timing, never `client_addr`.
- **A compression policy job can report `last_run_status = 'Success'` while compressing zero chunks** (found 2026-08-02, `alpha_events`/`ensemble_alpha`, todo 233): both had `compress_after` policies scheduled every 12h with 57/57 successful runs logged in `timescaledb_information.job_stats`, yet 0 of 81 chunks compressed on either table despite most chunks being years past the compression threshold. A direct `CALL run_job(<job_id>)` (or manual `compress_chunk()`) fixed it instantly with no errors — the compression mechanism itself was fine, only the background-scheduler-triggered path was a silent no-op. Don't trust `job_stats.last_run_status` as proof a compression policy is doing anything; periodically check `timescaledb_information.chunks` grouped by `hypertable_name, is_compressed` instead. Root cause not yet diagnosed (todo 233).

See `docs/operations/operations-database.md` for query/schema gotchas. `instruments.symbol` = base symbol, contract code lives in `contract_details`.

## Redpanda / Kafka

- **`KafkaProducerClient.publish()` kwarg is `msg=`** — not `value=`. Wrong kwarg silently fails at flush.
- **Topic naming**: dots only (not colons). Always via `src/core/stream_keys.py`.
- **`INDICAGENT_ENV` consistency**: mixed env prefixes → services subscribe to different topics → zero data flow.

## structlog

- **`event` kwarg collision**: Never pass `event=<value>` as keyword — use `signal=`, `payload=`, `data=` instead.

## BaseWriter

- **`_parse_payload` return contract**: returns `(valid_rows, invalid_rows)`. The message goes to the DLQ path only when `valid` is empty and `invalid` is not; `([], [])` is skipped. `_flush_batch` must be idempotent (upsert): offsets commit only after a successful flush, so a restart replays rows. No writer overrides `_dlq_topic()`, so the DLQ path logs and discards.
- **`BaseWriter.__init__` requires `name: str`** (non-optional): when removing `name=` from any writer, also update `BaseWriter.__init__` to accept `name: str | None = None`.

## Columnstore (compressed) hypertables

**`ALTER TABLE ... DISABLE/ENABLE TRIGGER` fails on a columnstore hypertable** ("operation
not supported on hypertables that have columnstore enabled") even with every chunk
decompressed. For a deliberate delete past an append-only guard trigger, use
`SET LOCAL session_replication_role = replica;` inside the delete's transaction instead —
no DDL, and the guard re-arms on commit (2026-10-10 archive dedup). DML (DELETE/UPDATE) on
compressed chunks is supported directly; only the trigger DDL is refused.

**`config_state.version` is NOT NULL with no default**: an APR seed INSERT that omits it
fails partway — the `config_schema` rows land, the `config_state` rows refuse. Carry
`version = 1`; the idempotent rerun then completes (migration 469 is the precedent).

## Corpus Pipeline

**The corpus rerun has no skip flag** (`services/corpus_rerun.py`, 186-31): the deleted shell
orchestrator's resume-from-step flag silently skipped every earlier step, so a resumed run kept
consuming whatever those steps last wrote. The step runner refuses a step unless its upstream
step of the same run is completed, and `--through` re-invokes completed steps as no-ops. A code
fix mid-run needs a new run: the worktree pins the commit and the pin gate refuses a changed code
key. Procedure: `docs/operations/corpus-rerun-runbook.md`.

## Testing

- **Async mock gotcha**: `AsyncMock` with instance-level `__aiter__` silently yields 0 iterations — Python dunder lookup is on the type. Define `__aiter__` at class level in a real class when mocking async iterables (e.g., `KafkaConsumerClient.messages()`).
- **Mock gotcha**: `isinstance(val, (int, float))` not `if val` — MagicMock is truthy, `float(MagicMock())` returns 1.0.
- **Service test `__new__` pattern**: `tests/unit/service_tests/` uses `ServiceClass.__new__(ServiceClass)` to bypass `__init__`. Any new instance attribute added in `__init__` must also be manually set in the test — otherwise service silently fails mid-test with a misleading error.
- **Auditor registry fields in tests**: the old `ServiceSpec` registry is gone (much smaller `_DAG_ORDER`/`_AGENT_ID_TO_UNIT` now) — check `production/dag_manifest.yaml` for current fields before constructing test fixtures.
- **Pytest**: `.venv/bin/pytest` not bare `python -m pytest`.
- **Local-only suite failure**: `test_no_self_matching_pgrep` also scans the gitignored `logs/lead/`, so old notes can fail it on this host while CI passes.
- **DIMM launch gate**: guarded launches refuse above 75C (owner 2026-12-23; exit 3, no retry); pause the tape pull's job group, wait, launch, resume.
- **Integration tests can clobber a committed corpus manifest**: any `tests/integration/` suite that exercises a `BaseBatch` service (e.g. `-k cross_sectional_spread`) writes real `.planning/corpus_manifests/<service>.json` files as a side effect; running the suite after a real production run overwrites that manifest with synthetic test data. `git checkout -- .planning/corpus_manifests/<file>.json` to restore; this is expected test-fixture behavior, not corruption.

## Observability / Metrics

- **Two-tier OTel metric pattern**: `src/observability/metrics.py` is for shared/cross-cutting metrics (shadow promotion stats, persistence latency, circuit breaker state). Service-local counters (`_COMPUTE_CYCLES`, `_BARS_WRITTEN`, etc.) belong inline in the service file using `_xxx_meter = _otel_metrics.get_meter("indicagent")`. Do not add service-local counters to `metrics.py`; do not mix both patterns in the same file.
- **Label keys:** `agent_last_message_timestamp_seconds` uses `agent_id` (query with `r["metric"].get("agent_id")`), not `agent`; `agent_crash_total` is the exception and uses `agent`.
- **API health router prefix is `/health`**, not `/api/health` (`/health/system`, `/health/database`, ...).

## Systemd

- **Watchdog discipline**: add `WatchdogSec` + `NotifyAccess` only to units whose process sends `sd_notify("WATCHDOG=1")` heartbeats. `BaseDaemon` services send them (`src/core/agent/base.py`); oneshots and the dashboard do not.
- **`PYTHONUNBUFFERED=1` required** in all systemd service unit files — without it, Python buffers stdout and journald sees nothing even from print().

## Tooling

- **`grep` on this box is ugrep**: patterns like `'^*'` error out ("invalid syntax") — escape the asterisk when filtering git output (`grep -v '^\*'`).
- **`py-spy` isn't on the default `sudo.ws` PATH**: use the full path, e.g. `echo '<pw>' | /usr/bin/sudo.ws -S /home/bg/.local/bin/py-spy dump --pid <pid>`.
- **`ps`'s `%CPU` column is a lifetime average, not current activity**: a multi-day compute run can look "stuck" by it long after heavy compute ended. Sample `/proc/<pid>/stat` `utime+stime` twice a few seconds apart for the instantaneous rate, or `py-spy dump --pid <pid>` for the actual stack (then confirm in `pg_stat_activity` whether the backend is executing or lock-waiting).
- **GSD phase directory padding**: `gsd-sdk` returns `phase_dir` without zero-padding (e.g., `67-observability-alerting-automation`) but actual directories use padded names (`067-*`). If init returns `plan_count: 0` but plan files exist, check both directory variants.
- **`gsd-sdk query roadmap.annotate-dependencies` can report success without writing anything**: for phases created via `phase.insert` (decimal/INSERTED phases), it may return `"updated": false` with a correct wave count while ROADMAP.md's `Plans:` section still shows the `- [ ] TBD` placeholder. Verify the ROADMAP.md section directly after running it; manually write the wave/plan breakdown if the placeholder is still there.
- **Pre-commit runs 8 automated checks (`tools/pre-commit.hook`), including glossary enforcement**: a commit can fail with "glossary violation" because a changed file uses a term banned in `docs/foundation/glossary.md` in place of its canonical replacement, not because the hook is broken. Fix the term, don't bypass with `--no-verify`.
- **GSD worktree executors don't inherit gitignored `.venv`**: a fresh `git worktree add` has no `.venv`, so `.venv/bin/ruff`/`black`/`pytest` don't exist and the pre-commit hook's lint/format checks fail with "not found" on the first commit attempt. Fix: `ln -s <primary-checkout-path>/.venv .venv` from the worktree root before committing (the symlink is itself gitignored, won't be committed). Don't bypass with `--no-verify`.
- **Worktree isolation is unsafe for a GSD plan whose real deliverable is gitignored** (`logs/`, `.planning/corpus_manifests/*.json`): the worktree is force-removed after merge, silently destroying anything not committed. Route such plans through sequential (non-worktree) execution instead.
- **A local `.git/hooks/pre-commit` check is not a real gate; only a CI job is**: `tools/pre-commit.hook` is opt-in per clone and `--no-verify` bypasses it. All 8 hook checks now have a matching `ci.yml` step. Before citing a hook check as "enforced," confirm it also has a `ci.yml` step.
- **A tool in `pyproject.toml`/`requirements.txt` but absent from `ci.yml` is a gap class of its own** (`vulture` and `[tool.mypy]` both sat configured but never run). Now wired: vulture blocks new findings against the frozen baseline in `tools/vulture_whitelist.py` (triage backlog: todo 309); mypy is gated in CI through `mypy-baseline` (todo 311).
- **`pgrep -f` liveness checks must match a bare process/module name, not a path or flag-specific pattern**: `pgrep -f "services/<module>.py"` never matches a `-m services.<module>` invocation (found on the since-retired `regime_writer`). A recurring bug class (three scripts had it).
- **`git commit -m "..."` with backticks or inline-code in the message breaks bash** (the shell interprets backtick-quoted text as command substitution before git ever sees it) — use `git commit -F <file>` for any message containing backtick-quoted code references, which most detailed commit messages in this codebase do.

## Git / Concurrent Sessions

- **Isolated commits when concurrent work is suspected**: create a detached-HEAD scratch worktree off `origin/main` (`git worktree add /home/bg/dev/.wt/<lane> origin/main --detach`), copy in just the specific files to change, commit, push, then `git worktree remove --force`. Never commit directly in the primary checkout if `git status` shows unexpected uncommitted files — that's another session's in-progress work.
- **`git push origin HEAD:main` from a detached-HEAD worktree does NOT fast-forward the primary checkout's local `main`** — its `git log -1` can go stale relative to `origin/main` after repeated pushes. Use `git fetch origin main && git log origin/main -1` as ground truth, not the primary checkout's local branch.

## Scratch and run directories

- **Scratch lives in one place:** `data/scratch/<todo-id>`. Nothing under `cache/`, `.planning/tmp` or `/tmp`; the closing commit of the todo deletes its scratch dir.
- **A named run dir under `logs/` has an end of life:** its README names the owner and the todo or step that closes it, and says if a script reads it. At close, write the summary card, keep the sha256 files and the evidence the card cites, delete the rest. The nightly ubuntu2 mirror (`data_mirror.sh`, no `--delete`) already holds `logs/`, so a delete on ubuntu1 does not free space on ubuntu2. The step 7 collapse is todo 621.

## OHLCV prices are split-adjusted

Before step 7 (2026-11-16) `market_data_ohlcv` held IBKR `TRADES` bars, split-adjusted back through history; read the adjustment basis of the vendor's kind before relying on a stored absolute price
(NVDA closes at 8.81 on 2020-06-01, when it traded near 350; AAPL at 108.94 on 2020-08-03, before
its 4:1 split). Returns and ratios are unaffected. Anything that depends on the absolute price
level at the time (option strikes, round-number levels, tick-size regimes, "price below $5"
filters) is wrong for every name that later split, unless it un-adjusts with a split history
first. `corporate_action` (D5, read `corporate_action_current`) records splits only from the
point the split detector and the refetch path started writing (one row on 2026-10-08, ETHA's
2026-10-02 split); history before that is not recorded, so a pre-2026-10 split cannot be
un-adjusted from the database yet.

## Raw bar layer (phase 191): one table, last-wins, windows

`ohlcv_raw` is the one table of vendor answers, keyed (vendor, kind); every write goes through
`services/ohlcv_raw_writer.py` (`write_raw`), which replaces a changed row last-wins by serve
time and logs the old values to `ohlcv_revision`. Nothing a vendor serves is dropped; canonical
`market_data_ohlcv` is a rebuildable selection from raw plus policy (and the derived 15m/1h
grid), proven a pure function of raw by `scripts/ops/bars/ops_selection_gate.py --compare`.
Backup before an irreversible drop: plain tables take `pg_dump -Fc` (todo 571's pattern);
compressed hypertables and row-slice archives take `scripts/ops/db/ops_table_backup.py`
(COPY to per-year gzip CSV under `data/backups/`, one REPEATABLE READ transaction, `--verify`
compares manifest, live recount and file rows, `--where` for a row-slice archive such as todo
512's per-name dump; APR `infra.table_backup.disk_margin`). It succeeded
`ops_old_store_backup.py` (deleted 2026-11-12, todo 574); the 191-17 precedent still holds that a small table's drop migration and
the phase summaries are themselves a sufficient record. The phase 191 cutover tooling (`ops_raw_cutover_window.py` window
open/resume/record procedure, precedents 191-12, 191-14, 191-16, plus the one-shot swap tools
`ops_canonical_vendor_kind_swap.py`, `ops_d2_raw_equivalence.py` and the legacy re-stamp
`ops_legacy_restamp.py`, applied 2026-10-15, `logs/legacy_restamp_20261015T174031Z.json`) was
deleted at and after phase close (plans 191-17, 2026-11-01 cleanup); the drop migration, the
phase summaries and the archived `logs/raw_cutover_window.closed_*.json` records are the
pattern if a future swap ever needs a window again.

## Tests must never write raw bars or spawn derivation against the live database

`bar_derivation` takes the latest answer per bar from the raw layer (`ohlcv_request`, `ohlcv_raw`), so a
fixture row a test writes on a real symbol and date becomes a canonical bar (27 rows on SPY 2024-01-02 to
01-04 would have stored close 100.5 for 472.65; found 2026-10-03, in the phase 185 observation store that
`ohlcv_raw` replaced). Such rows are removable, but the exposure is the same until the derivation reads
them. The derivation excludes requests whose caller starts with `test-`; point every
test that appends at `indicagent_test`. Todo 494 tracks the CI guard.

## Grants are invisible to unit tests

`bar_derivation_writer` had SELECT, INSERT, DELETE on `market_data_ohlcv`; the daily stage's
`INSERT ... ON CONFLICT DO UPDATE` needs UPDATE and every unit test passed while the first apply failed on
all symbols (migration 435). On a compressed hypertable grant at table level: a column grant propagates to
the compressed hypertable, which has no such columns. Cover a new write path with an integration test that
runs the real statement under the real role on `indicagent_test`.

## The integration baseline lags the migrations above its cutoff

`tests/integration/baseline.py` replays only migrations above `_BASELINE_MIGRATION_CUTOFF` into the integration
template database, and its dump is schema-only. Data seeded by a migration at or below the cutoff (APR rows, vocabulary, tags) is absent unless a
seed file carries it (`seed_config_*.sql`), and a migration numbered below the cutoff but written later (phase 185's
reserved 404 to 408) never reaches the test database. Check this before trusting a green integration run
(todo 495).

## Moved from CLAUDE.md (5.60.0 trim): backfill

- Clock surfaces differ: host `uptime`/`journalctl` print EDT; Postgres and container logs are UTC. Correlate with `date -u` before computing elapsed times.
- Timers: `systemctl list-timers | grep indicagent`. The D7 audit (`indicagent-bar-reconciliation-audit.timer`, 02:00 EDT), the Yahoo dividend writer and the regime coverage auditor fire.

## Moved from CLAUDE.md (5.60.0 trim): data and code patterns

- Dividends (todo 428): stored bars are price-only. `dividend_events` (Yahoo daily, owner-approved) is read through `dividend_events_reconciled`; outside `dividend_event_coverage` a name's dividends are unknown, never zero. Any research spec that holds across a session boundary declares `panel.total_return` (`src/intelligence/research/dividends.py`); intraday-only families do not.
- Raw `market_data_ohlcv` was a continuous calendar grid with synthetic-fill and IBKR flat-carry-forward placeholder bars (~82% of intraday rows) before the 185-25 swap and the step 7 rebuild (2026-11-16); the table now holds real rows only, and the tradeable view still filters `volume > 0`. Raw-table access outside the allow-list needs a `tests/unit/test_market_data_ohlcv_boundary.py` entry with a reason; deleting an allow-listed script requires removing its entry in the same commit.
- Instrument filters: `instruments.contract_details->>'asset_class'` is `'equity'` (ETFs), `'futures'` or `'fx'`; there is no top-level column. Eligibility dimensions `compute_eligible` / `compute_eligible_1d` / `live_tradeable` (migration 337) are read via `get_active_contracts(dimension=)`; `is_active` alone conflates backfill, compute and live scope.
- Onboarding instruments: `docs/foundation/instrument-onboarding-sop.md`. Never screen names on history or returns, never hand-write `instruments`, never deactivate a dead name (185 D8).
- asyncpg: JSONB comes back as `dict` only on a pooled connection from `BaseBatch`'s `create_pool()` (codec registered). A bare `asyncpg.connect()` returns raw JSON text; call `src.core.database_manager._setup_codecs(conn)` first. UUIDs go through `str()` before Kafka. Derive column dtypes from `conn.prepare(sql).get_attributes()`, never from fetched rows (an all-NULL early chunk silently mistypes and a downstream `dtype.kind in "fc"` filter drops the column with no error).
- pandas 3: `DatetimeIndex.asi8` returns the index's own unit, not epoch-ns. Use `pd.DatetimeIndex(values).to_numpy(dtype="datetime64[ns]").astype(np.int64)` (the helper lived in `feature_matrix.py`, deleted 2026-11-24, todo 554; see git history).
- Never `SELECT tbl.*` a full corpus into a DataFrame (200+ columns x millions of rows; chunking or `del df` only moves the OOM, todo 234). Build the matrix from asyncpg rows (the pattern was `fetch_feature_matrix` in `feature_matrix.py`, deleted 2026-11-24, todo 554; see git history).
- Never log per-row inside a loop over the full corpus; accumulate a counter and log once per partition or run.
- Module-level APR pattern: `_config_service: Any | None = None` + `set_config_service()` + `get_sync()` wrapper, registered at pipeline init once ConfigService is available. Plugin dataclasses: `_config_service: Any = field(default=None, compare=False, repr=False)`, read via `cfg.get_sync(key, fallback) if cfg else fallback`.
- Metrics API (OTel SDK, never `prometheus_client`): counters `.add(1, attrs)`, histograms `.record(val, attrs)`, up-down gauges `.add(delta, attrs)`, point gauges `.set(value, attrs)`. Spans: `observed_span(name, attributes={...})` with `ATTR_*` constants.
- Every `BaseDaemon` inherits 5 OTel signals (the liveness one is set only by a service that records consumed messages): `agent_last_message_timestamp_seconds`, `agent_crash_total`, `agent_dlq_total`, `watchdog_notify_total`, `watchdog_notify_suppressed_total`. Four use label `agent_id`; `agent_crash_total` uses `agent`. Oneshots emit `job_completed_total{job, status}` with `job` equal to the kebab-case systemd unit `%n` suffix.
- Oneshot completion metrics: emit `job_completed_total{job, status}`; the collector renames the attribute `job` to `job_name`, so PromQL selects `job_name` (the scrape label `job` is `otel-collector`, `exported_job` the service name). Each oneshot run is a new series (`exported_instance` is host:pid; the nightly drops it so it stays one series) that starts at 1, so alert with `max_over_time`, never `increase`.
- Monitoring config bind mounts: a single-file mount (`./alertmanager-rules.yml:/etc/prometheus/...`) keeps the old inode after a `git pull` replaces the file, so the container serves a stale copy and a reload shows the old rules. The compose file mounts the `production/` directory for Prometheus, the collector and Alertmanager; a container created before that change keeps its old mounts and command through `docker restart`, so recreate it once (`cd production && docker compose up -d prometheus otel-collector alertmanager`). The collector reads its config only at start, so it needs `docker restart indicagent-otel-collector` after a config change; Prometheus needs `curl -X POST localhost:9090/-/reload`. Verify the loaded rule names at `:9090/api/v1/rules`, never by the reload's exit code.
- Service logs rotate daily (~00:3x UTC): an empty current `.log` does not mean the process died; check `.log.1` and `.log.N.gz`.

## Moved from CLAUDE.md (5.60.0 trim): processes, git and research

- Killing a ProcessPoolExecutor service orphans its forkserver workers (still holding DB connections and writing). After `kill <main_pid>`, run `ps -eo pid,cmd | awk '/<script.py>/ && !/awk/ {print $1}' | xargs kill` and confirm zero remain. Never `pkill -f`/`pgrep -f` a pattern that appears in your own command line (kills the invoking shell, exit 144; bracket the pattern). Then find any backend still running the killed query (`pg_stat_activity`, state `active`, wait `ClientWrite`) and `pg_terminate_backend()` it: it keeps its chunk locks and blocks the restart's writes.
- The D7 audit (`services/bar_reconciliation_audit.py`) judges its intraday names in `infra.bar_integrity.intraday_workers` forkserver workers (read-only connections, no writes); killing the audit orphans them with the procedure above, matching `forkserver` and the audit's module name, and a worker error fails the run (no partial verdicts). In the report's timings the per-check and `load` seconds are summed worker seconds (above wall time); `wall_total` is the loop's wall clock and `fact_collect` is in-memory fact collection, not a database write.
- Never edit a module the batch writer imports while its run is live or resumable: `code_content_key` hashes every first-party module it loads, so one edit discards every completed cell. Kill-and-resume with the same command is safe.
- A code fix does not recompute stored rows: trace a cited result to the path and run that produced it before calling it re-verified. A caveat on a result carries to every claim and decision that depends on it.
- Running from a git worktree: symlink `.env` (`ln -s /home/bg/dev/indicagent/.env <worktree>/.env`; `Settings` reads the `.env` beside its own source tree) and commit with `PATH=/home/bg/dev/indicagent/.venv/bin:$PATH` (worktrees have no `.venv`; pre-commit blocks on missing ruff/black).
- `git add` with several pathspecs aborts entirely if any path does not match (e.g. the pre-rename side of a moved todo): none get staged. Stage a renamed path alone (`git add -- <new_path>`) first. After `git mv`, re-`git add` the new path or earlier unstaged edits stay out of the commit.
- Shared checkout: `git commit -m "..." -- <paths>` always carries an explicit pathspec (a bare commit has swept another session's staged file to origin). Never chain `git push` with a first-time commit: commit, check `git show HEAD --stat`, push separately (`reset --soft HEAD^` is the only recovery in the unpushed window). The pathspec commits each named file's whole working-tree content, so another session's uncommitted hunks in a file you also edited go into your commit (56fa09baf carried 3a's reader-guard entries this way; the pre-commit ruff/black re-stage only re-adds the same content and is not the cause). Before committing a shared file such as `tests/unit/test_table_and_apr_key_readers.py`, read `git diff <file>`; if it holds hunks that aren't yours, commit from the scratch worktree above with only your hunks applied.
- Gate runs: `tools/gate.py` (run from the scratch worktree that holds the change) holds `logs/gate/parity.lock` while the capture replay and `--compare-all` run, so two sessions never replay at once; a waiter prints the holder. A hand-run replay or `compare-all` takes no lock, so use the gate or check `logs/gate/parity.lock` first. Each run leaves `logs/gate/<stamp>_<head>/` (one log per step and `result.json`).
- Arming a released heavy job: use `scripts/ops/gated_launch.sh` (todo 819), never a hand-written waiter. It waits for a file and a log line, then checks the launch window, MemAvailable and `timer_defer_if_heavy.sh`, refuses (exit 2) when a gate cannot be judged, checks pinned sha256 values (exit 3), holds a slot lock in the git common dir (`heavy_launch.lock`, one path for every worktree) through the run so two launchers cannot both start (exit 5), refuses a python command the registry regex misses and a wrapper without `--registered-as FRAGMENT` (a `heavy_jobs.txt` line) unless `--not-registered`, runs the command once under `nice` (a second arming of the same log exits 5; a retry needs a new `--log`) and logs `exit=N wall=Ss`. A killed launcher (TERM, INT, HUP) logs `launcher killed ... job pid N still running` and leaves the job running and holding the lock. List the job's whole import closure as `--pin`s; an unpinned module can change unseen. It runs from a frozen copy under `logs/lead/frozen-launchers/`. Usage is in the script header; tests: `tests/unit/test_gated_launch.py`.
- A migration applied live via `psql -f` has no forcing function to get committed; commit it in the same breath as applying it.
- Planning: `gsd-sdk query phase.add` numbers from `.planning/phases/` directories, not ROADMAP.md (check `grep -n "### Phase" .planning/ROADMAP.md | tail`; add by hand on a collision). ROADMAP.md plan checkboxes plus `NN-SUMMARY.md` presence are the granular truth; STATE.md phase entries lag (todo 383), so check `git log --oneline` before calling a phase unexecuted. STATE.md Strategic Plan edits replace stale bullets with plain corrected facts, no stacked `CORRECTED <date>` blocks. Orchestrator executor subagents are in-process and die with their session (`/clear` keeps the process alive); hand off via memory, per-task atomic commits make any plan resumable.
- Docs: `docs/research/` docs can be filename-stable (edited in place); check for a stale `YYYY-MM-DD-<name>.md` fork before citing or editing. Before archiving anything in `docs/plans/` or `docs/research/`, `grep -rl <filename>` first.
- Performance investigations of slow hypertable batch writes: follow `docs/foundation/performance-investigation-sop.md`; measure (`pg_stat_activity.wait_event`, `iostat -x 1`, `EXPLAIN ANALYZE`) before theorizing, never trust a read-only test for a write-path question, check chunk count and compression status first (todos 149, 161).
- Validating a test statistic: check the H0 mean and sd of t and rejection counts against a binomial bound at each level, never one-sided p ranges alone (E16's bias hid behind p 0.28-0.77). Commit the pass criterion before the result exists.
- Shift nulls have (sessions - L) / tau effective draws, not one per shift: a persistent signal (tau 40-60) gets about 60-90 and cannot resolve p < 0.00167.
- Ad hoc multiprocess scripts: build the pool with `make_worker_pool(n, blas_threads_per_worker=1)` or export `OMP_NUM_THREADS=1`; a bare pool spawns 24 BLAS threads per numpy worker.
- Removing a session worktree: its `data` entry is a symlink to the shared checkout's `data/`. Run `[ -L <wt>/data ] && rm <wt>/data` (never `rm -r`), then `git worktree remove <wt>`. Keep a worktree whose `logs/` holds unrecorded evidence or whose HEAD has commits not on origin/main.

## Split row operations (A3 sweep, `ops_split_calendar_audit`)

- `effective_date` is the last session on the old scale; `factor` uses the Yahoo calendar's orientation (forward split above 1, reverse split below 1).
- `--apply-rows` takes the operator-rows format and refuses a ratio outside the recognised set and a row across a gap in canonical bars. `--apply-market` takes an audit CSV with a `verdict` column. `--correct-massive` supersedes a wrong `massive_reference` row and is judged on Yahoo, so it refuses dead names.
- `--strict` takes no `--symbols`; scope (C for 1d, B for 5m) is applied to the unresolved list afterwards.
- `--quarantine-unconfirmed` needs an audit CSV (a header-only file works) and reads the whole `operator_bad_bars.csv`. A listed bar in neither canonical nor raw is moot, printed per line and written to `<csv stem>_moot_bad_bars.csv`; a bar raw holds inside the canonical series still raises. A new line needs a `todo NNN` citation and bumps the count in `test_the_shipped_bad_bar_list_is_exactly_the_reviewed_bars`.
- Config CSV edits under `config/corporate_actions/` are test-guarded: run `tests/unit/scripts/test_ops_split_calendar_audit.py` before pushing, or main goes red.
- `setsid cmd &` forks, so `$!` is the wrapper PID; take the real PID from `pgrep -af` and record it.

- A split found by the split feed or a restatement flag is recorded by hand: a row file under `config/corporate_actions/` (factor, last old-scale session), `--apply-rows`, a Yahoo witness, reselect the name's 1d (`services.bar_derivation --stage daily --apply`) and 5m (`select_and_write` in one transaction; no single-name CLI yet, todo 650), then `ops_selection_gate --compare --symbols` and mark the flag reviewed (`ops_restatement_review`).

## Golden digests depend on the OpenBLAS kernel (CI, 2026-11-26)

numpy's OpenBLAS is `DYNAMIC_ARCH`: the CPU picks the kernel at import (`OPENBLAS_VERBOSE=2` prints `Core: ...`). The committed goldens (`test_null_panels`, `test_production_path_golden`, `test_regime_kernel`) were recorded on an AVX-512 host, which takes SkylakeX. With `OPENBLAS_CORETYPE=Haswell`, `Zen` or `Sandybridge` the same code fails them (SkylakeX, and Cooperlake which maps to it, pass), because the kernels sum in a different order. GitHub's `ubuntu-latest` hands out AVX-512 and AVX2-only runners, so Unit Tests went red on 33e2c8f94, de01d3a51 and b5c4a75f7 with no code change. CI now prints the kernel and deselects the golden-digest tests with a warning when the core is neither SkylakeX nor Cooperlake, and fails when the probe prints no core; never regenerate the goldens to match another kernel, and the capture replay of `tools/gate.py` on the host is the determinism gate (todo 679). ubuntu1 and ubuntu2 are both Ryzen AI 9 HX 370 with `avx512f`, so a host with the same numpy wheel takes SkylakeX on both; ubuntu2 has no `.venv` today. `OPENBLAS_CORETYPE=SkylakeX` is not a fix: an AVX2-only runner has no AVX-512 kernel to take (untested there, likely an illegal instruction).

## Moved from CLAUDE.md (5.65.0 trim): landing, suites and dashboard

- Full unit suite: about 70 s idle at `-n auto`, 8 min at `-n 4` beside a heavy job; `-n 0` for pdb.
- `tools/gate.py` runs the mechanical part of Done-Coding steps 1-4 (diff class, migration-number clash, suite, proof; `--compare-all` on request).
- CI's mypy runs in a lint-only Python 3.13 env, not `.venv`; the pre-push hook runs `tools/lint_env_check.sh` too, small tests included, and prints baselined mypy errors on a pass. A new `raise` before a later use of an Optional field (`ctx.ledger`, `ctx.contribution`) moves the narrowing mypy expects.
- CI mirrors the pre-commit checks. A scratch worktree has no `.venv`: call `/home/bg/dev/indicagent/.venv/bin/pytest -n 0 -p no:cacheprovider <test>`. If main is ahead and behind, `git cherry -v origin/main HEAD` marks commits already upstream (`-`). `exit=${PIPESTATUS[0]}` keeps a piped run's exit code.
- Dashboard: `cd dashboard && npx tsc --noEmit && npm run lint && npm test`; after a package change, `npm ci` before restarting `indicagent-dashboard`.
- Pre-removal tree of the v2.x path: commit `12518ef9d`. Streaming-path ideas: `docs/plans/archive/2026-12-13-streaming-path.md`.
- Migration 312's missing `VACUUM` after a compressed-column change became a 768 GB disk-full incident.

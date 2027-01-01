---
objective: O3
gate: "a planned rebuild window with no live run (owner direction)"
priority: P2
filed: 2026-11-22
source: owner direction 2026-11-22 ("we eventually need the right postgres image, timescale and pgvector")
blocked_on: a planned database rebuild window (no live run, owner call); the 1d corpus runs counted
---

# Database image, CI integration tests and the idle-in-transaction timeout

Absorbs 443.

## What it gets us

One maintained database image for this project and ssfi (pgvector and toolkit, no custom build, proper locale support),
CI that runs the integration suite on it, and a database that cannot be stalled for an hour by an orphaned
transaction.

## Done when

The image is pinned, CI runs the integration tests, and the idle timeout is set.

## Order and gates

- Owner approves the window. Not before the daily residual and first counted runs finish, and not while a corpus run is
  open.
- Rehearsal passes with counts and checksums equal; a recorded run replayed with its inputs read from the
  restored database is bit-identical. No cutover while a fingerprinted run or step window is live.

## Move to the Debian timescaledb-ha image

Production runs `production-timescaledb`, built by `production/Dockerfile.timescaledb` on
`timescale/timescaledb:latest-pg18` (Alpine, musl; PG 18.6, TimescaleDB 2.32.0, pgvector 0.8.7 compiled in, no
`timescaledb_toolkit`), base pinned by digest (`7d7ac1506`). Target: `timescale/timescaledb-ha:pg18` at a pinned tag, as
ssfi runs.

Trap: the data directory cannot move between libc flavors. The database is `en_US.utf8` with the libc provider, which on
musl sorts by raw bytes and on glibc linguistically, so every text-keyed index (hypertable chunks included) would be
wrong. Create the new database with `C.UTF-8` and load by dump and restore.

- [ ] Decide the pinned HA tag (PG 18.x, TimescaleDB at or above 2.32.0, pgvector at or above 0.8.7); record
      `SELECT version()` and `pg_extension` before and after.
- [ ] Rehearsal on ubuntu2 from a base backup: create the `C.UTF-8` database on the HA image, restore, compare row
      counts per table and a checksum of the keyed text columns, run the integration suite against it.
- [ ] Replication: the ubuntu2 standby, the WAL archive (`pg_receivewal`) and base backups move to the same image in the
      same window; physical replication needs identical libc and image.
- [ ] Cutover runbook under `docs/operations/` (gate: no batch job, no research run, no timer within 30 minutes), with a
      rollback to the current image kept until verified.
- [ ] Delete `Dockerfile.timescaledb`, drop the alpine-only notes in `operations-database.md`, and make the integration
      harness use the same image. The CI `db-tests` job builds from that Dockerfile
      (`.github/workflows/ci.yml`), so move it to the pinned tag in the same change.
- [ ] Forward-span read backstop (todo 536, now in
      [745](../pending/745-phase-188-minimum-slice-sealed-shadow-ahead-of-the-selection-set.md),
      lead ruling 2026-11-29): enable `pgaudit` (check that the pinned image ships it) with object auditing on the tables
      in APR `alpha.validation.forward_span_guard.tables` and the views over them, and a parser oneshot that writes each
      audited read past `oos_start` from outside the allow-listed services into `forward_span_look` with
      `source = 'pgaudit'` (migration 635 reserves it). It records what the Bash hook cannot see: SQL inside script files
      and reads from a human terminal.

## CI integration suite

The test cluster harness is built (`production/docker-compose.testdb.yml`, `tests/integration/db.py`, the isolation and
boundary tests; 5960920bd). CI's `db-tests` job runs only the `requires_db` tests under `tests/unit/`, not
`tests/integration/`. After this work the cluster image is a public pinned tag.

- [ ] `.github/workflows/ci.yml`: an `integration` job with a service container on the pinned `timescaledb-ha` tag, the
      same server settings as the compose file, `pytest tests/integration -n auto` with the job failing on a non-zero
      exit.
- [ ] The image tag appears in the compose file and the workflow; a unit test asserts the two are equal, so the CI image
      cannot drift from the one sessions use.
- [ ] Record the measured template build time and per-session create time.
- [ ] The old shared `indicagent_test` database on the production cluster stays until the lead calls its removal.

Gates: the CI job green on a push; a deliberately broken migration on a scratch branch fails it.

Old text: `git show fe1ec86f3:.planning/todos/deferred/654-database-image-timescaledb-ha-with-pgvector-and-toolkit.md`.

## From 443: idle-in-transaction timeout and exporter cost

The exporter half is done and verified: per-table stats moved to a second exporter
(`indicagent-postgres-exporter-tables`, 5 minute scrape), about 1.6 minutes of query time a day against 305 minutes in
three days before; `DeadTupleRatioHigh` still evaluates. Gate for the rest: the counted run ends and long read
transactions are checked.

`idle_in_transaction_session_timeout` is still 1 hour, and nothing in the compose config sets it. An orphaned worker
that holds chunk locks can block writers for that long. On 2026-10-31 workers holding read transactions open over their
whole compute stalled the database for about 20 minutes behind a compression job.

- [ ] Order: fix the read pattern (`services/backfill_feature_factory.py`, the `rebuild_bars` server-side cursor:
      close the read transaction or fetch fully before compute; not while a run that imports it is live). That is what
      stops the stall. The rebuild's connection now sets the timeout to 0 (`NO_IDLE_TIMEOUT_OPTIONS` in the same file;
      the runner's copy is in `services/corpus_rerun.py`), so the cut neither kills those reads nor bounds them. Check
      that every other long reader does the same (APR write-session timeout, migration 315).
- [ ] Before setting it, check for sessions that idle in a transaction while waiting on a vendor (they would be
      killed).
- [ ] Set 5 to 10 minutes in the compose-managed Postgres config, not only by `ALTER SYSTEM`. It is reloadable
      (PGC_USERSET), no restart needed.
- [ ] Verify with `pg_stat_statements` and record before and after at closure; the exporter query stays out of the top by
      total time.

Old text: `git show fe1ec86f3:.planning/todos/deferred/443-postgres-exporter-chunk-scrape-cost-and-idle-in-transaction-timeout.md`.

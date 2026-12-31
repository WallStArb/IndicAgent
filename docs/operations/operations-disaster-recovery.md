# Disaster Recovery

**Version:** 3.0
**Status:** current (backups on the backup host; no streaming standby)
**Last Updated:** 2026-12-26

How the database and the permanent data survive the loss of `ubuntu1` (primary, `<ubuntu1-address>`). Design and build record: `docs/reference/server-migration-runbook.md`, Phase 5. Units and scripts: `production/standby/`. The earlier pg_dump-era procedures (v2.x tables, `/var/backups/indicagent`, plugin-state and Kafka sections) are gone; they survive in git history.

## Design

The backup is base backups plus the WAL archive, both pulled by `ubuntu2` (`<ubuntu2-address>`), and a mirror of the files nothing else holds. There is no streaming standby (retired 2026-12-04, owner via lead e2: it bought only fast failover, nothing runs live, and it grew 1:1 with the database on a 914 GB disk; a restore of a few hours costs nothing). The retirement record is in `production/standby/README.md`.

| Piece | What it gives | Schedule |
|---|---|---|
| WAL archive (`indicagent-pg-wal-archive.service`, `pg_receivewal`, slot `ubuntu2_archive`) | point-in-time restore to any moment since the oldest kept base backup (up to a week while one base is kept; each new base resets it); RPO seconds | continuous |
| Base backup (`pg_base_backup.sh`, timer) | self-contained `pg_basebackup` (tar, client zstd, its own WAL streamed in, so it restores with no archive), verified with `pg_verifybackup` against that WAL; one kept since 2026-12-31 (two again later: `production/standby/README.md`, "Retention"). A due base without room for a copy (newest base plus 10 GB, at least 100 GB) is skipped and its unit fails. Strict order: the new base lands and verifies, then the oldest base and the archive before the oldest kept base's start are deleted, so a failed backup leaves the old ones | Sunday 03:00 UTC |
| WAL bound (its timer and service in `production/standby/`) | `pg_base_backup.sh --if-wal-over`: an off-cycle base when the WAL archived since the newest base passes `WAL_BOUND_GB` (100 GB; measured 0.1 to 7 GB a quiet day, 40 to 46 GB a stage or load day), so a heavy-write week means an extra base, not a full disk; the archive peaks near the bound with one base kept, twice it with two. Under 180 GB free with 40 GB or more to prune it takes the base at once, over a busy slot. A base is about an hour of primary read, so it defers while ubuntu1's heavy slot is held (ubuntu1's standby probe publishes `logs/heavy_slot.state`: a heavy job from `heavy_jobs.txt`, or `db_contention.py` exit 1), unless the WAL since the newest base passes the 200 GB ceiling or the newest base is over 7.5 days old; the same check takes a base a busy Sunday deferred (ubuntu2 filled on 2026-12-03 holding the step-7 rebuild's WAL for the oldest of three bases) | every 3 hours |
| Restore drill (`restore_drill.sh`) | newest base backup plus WAL recovered to an LSN in a scratch container, table counts compared with the primary; `--self-contained` restores the base alone, with no archive | manual, after any change to the backup scripts and at least monthly |
| Data mirror (`data_mirror.sh`, timer) | an include-list pulled to `~/mirror/dev` with a read-only key, no delete (owner 2026-12-04: only what nothing else holds): `indicagent/data` (the Massive archive and the small hand-built sets), every project's `.env` and `.env.local`, the `.git` of projects with unpushed commits (indicagent, crd-agents), and projects with no git remote (`backups`, `crd-agents-share`). Excluded: logs, worktrees, pushed projects, `data/massive/pilot`, and the cost-calibration tape slice `data/massive/tapes` (425 GB, ubuntu1 only; todo 600). Each run checks `data/massive/files` matches the source; `--prune-excluded` removes from the mirror what the list no longer includes | daily 04:30 UTC |

The primary caps slot retention with `max_slot_wal_keep_size = 100GB`, so a dead archive cannot fill its disk. WAL volume follows writes and rewrites, not data size (the step 7 rebuild wrote about 335 GB of WAL in six days, which with 3-backup retention filled ubuntu2 on 2026-12-03), so the primary also runs `wal_compression = zstd`, `checkpoint_timeout = 30min` and `max_wal_size = 64GB` (set with `ALTER SYSTEM` 2026-12-04, no restart needed) to cut full-page writes. There is no off-site copy: the owner accepted that risk on 2026-11-15 (todo 618). Two machines in one room do not survive fire or theft.

## Recovery objectives

| Component | RPO | RTO | Basis |
|---|---|---|---|
| TimescaleDB | seconds (WAL streams continuously to the archive; bounded by archive lag) | about 16 minutes to a recovered instance, measured: drill 2026-12-06 01:30Z on the first self-contained base (20261205T182008Z, 78 GB zstd, no archive): extract 805 s, recovery 122 s, total 945 s; all five checked tables answered with live counts. Drills without a target LSN replay the whole kept archive, adding about 2 s a gzip segment (measured 2026-12-06: 12,256 segments replayed in this class of hardware in the 12-12 bound check's waldump pass) |
| Permanent files (data, `.env`) | 24 hours | the time to copy `~/mirror/dev` back | daily mirror; logs are not kept |
| Code | last push | `git clone`; the mirror holds unpushed commits | git |
| Python and Node environments | none | rebuild: `.venv` from `requirements.txt`, `npm ci` in `dashboard/` | excluded from the mirror |

RTO excludes provisioning a replacement server; restore time scales with the base and the WAL replayed.

## Recovery procedures

All run on `ubuntu2` unless stated. Confirm `hostname` first; a recovery here is declared by the owner.

**Primary lost:** recover the newest base plus the archive to its end (point-in-time restore below, with no target, so it replays every archived segment) into a new Postgres on `ubuntu2` or a replacement host, then follow the Cloudflare step below. RPO is the archive's lag, seconds.

**Before any compute runs on a promoted host:** the research digests depend on the OpenBLAS kernel numpy picks at import (`docs/reference/gotchas.md`, golden digests). ubuntu1 and ubuntu2 are the same CPU (Ryzen AI 9 HX 370, `avx512f`, so SkylakeX), but ubuntu2 has no `.venv` or numpy today. Build the `.venv` from the same pinned requirements and numpy wheel as ubuntu1, check `OPENBLAS_VERBOSE=2 .venv/bin/python -c "import numpy as n; n.dot(n.ones((4, 4)), n.ones((4, 4)))"` prints `Core: SkylakeX`, and run the golden-digest tests named in that gotchas section on the new primary before the first counted run. The `repro_frozen` replay is vacuous until todo 746 (the frozen artifacts were deleted 2026-12-05), so it proves nothing here.

**Point-in-time restore (deleted data, bad write):** stop writers on the primary first. Pick the target LSN or timestamp, then recover the newest verified base backup plus archived WAL into a scratch container exactly as `restore_drill.sh` does (its comments hold the container and `recovery_target` settings). The archive files are mode 600, so make them readable (`chmod a+r ~/backup/wal/*`) for the container's uid. Copy the needed tables or the whole cluster back with `pg_dump` and `pg_restore`.

**Server rebuilt from nothing:** install the same Ubuntu release, Docker and the repo path; bring up the Postgres image; restore as above. Then recover files from `~/mirror/dev` (`.env`, `production/.env`, `data/`; logs are not mirrored), `git clone` the repo, rebuild the environments, `cd production && docker compose up -d`, and start the services in the layer order of `production/dag_manifest.yaml`.

**Remote access after a failover:** the web hostnames (`api`, `dash`, `grafana`) route through the `ubuntu1` tunnel. Move them to the `ubuntu2` tunnel in `production/cloudflare/tunnels.yml` and apply with `scripts/ops/cloudflare/apply_tunnel_ingress.py`. `ssh2.<domain>` already reaches `ubuntu2`.
`apply_tunnel_ingress.py` needs `~/.cloudflare/domain` (one line, the public domain) beside the API token; the mirror does not carry it, so keep a copy on ubuntu2.

## Verification

Run the restore drill after any change to the backup scripts and at least monthly: take table counts and `pg_current_wal_lsn()` on the primary while it is quiet, run `pg_switch_wal()`, wait for the segment in `~/backup/wal`, then `restore_drill.sh <lsn> <counts file> | tee ~/backup/restore_drill.log`. The log feeds the drill metric below; a log with a `DIFF` line or no `extract` line is treated as a failed drill. An untested backup does not count as a backup.

## Monitoring

`production/standby/standby_probe.sh` runs on `ubuntu1` every 5 minutes (`indicagent-standby-probe.timer`), reads `ubuntu2` over key-based ssh and writes node-exporter textfile metrics.

| Metric | Meaning |
|---|---|
| `standby_job_last_success_timestamp_seconds{task}` | newest verified base backup, last "mirror complete" in the journal, last passing drill log |
| `standby_unit_active{unit}`, `standby_unit_failed{unit}` | archive service, base backup and mirror units |
| `standby_wal_archive_newest_timestamp_seconds` | newest file in the WAL archive (read with `find`: a `stat` glob overflowed the argument list at 82,584 segments and read 0 through the 2026-12-03 outage) |
| `standby_filesystem_avail_bytes{path,mountpoint}`, `standby_filesystem_size_bytes{path,mountpoint}` | free and total bytes for `/` and `~/backup` on ubuntu2, which has no node exporter of its own |
| `standby_probe_success`, `standby_probe_timestamp_seconds` | the probe itself; a missing fact becomes 0, so an unreadable job is red, never silent |

Prometheus rules (`alertmanager-rules.yml`, group `standby_backup`, tested by `alertmanager-rules.standby.test.yml` with `promtool test rules`): base backup older than 8 days, mirror older than 26 hours, WAL archive service inactive, any standby unit failed, probe blind, ubuntu2 disk more than 80% full (warning) or 90% (critical), disk metrics missing, WAL archive silent for over 2 hours (a pg_receivewal restart loop keeps the unit active, so file age is the live signal). The node-exporter `DiskSpace*` rules see only ubuntu1; ubuntu2 sat at 100% from 2026-12-03 15:16Z with nothing firing. Grafana: Operations dashboard, row "Standby backup (ubuntu2)". Alerting is not wired to a pager; failure is visible on the dashboard and on the Prometheus alerts page.

## Open items

- The restore drill is manual. Its age shows on the dashboard but has no threshold or alert rule; add one if the drill moves to a timer.

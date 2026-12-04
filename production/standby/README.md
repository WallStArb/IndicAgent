# ubuntu2 standby, backup and mirror

Units and scripts for the second server (`ubuntu2`, `192.168.68.65`). Plan and record: `docs/reference/server-migration-runbook.md`, Phase 5. Not part of `production/systemd/` (those units belong to `ubuntu1`).

| Piece | What it does |
|---|---|
| `indicagent-pg-wal-archive.service` | `pg_receivewal` into `~/backup/wal` (gzip), slot `ubuntu2_archive` |
| `pg_base_backup.sh` + timer (Sun 03:00 UTC) | self-contained `pg_basebackup` (tar, client zstd, its own WAL streamed in), `pg_verifybackup` with that WAL, keep 2, then prune the archive to the oldest kept base's start; `--dry-run` prints the plan |
| `indicagent-pg-wal-bound.{service,timer}` (every 3 h) | `pg_base_backup.sh --if-wal-over`: an off-cycle base when the WAL since the newest base passes `WAL_BOUND_GB` (100), so a heavy-write week cannot fill the disk; bases defer while ubuntu1's heavy slot is held (`logs/heavy_slot.state`, written by `standby_probe.sh` on ubuntu1) unless past `WAL_CEILING_GB` (200) or 180 h since the newest base |
| `restore_drill.sh` | newest base backup + archived WAL to an LSN, table counts compared with a reference file; `--self-contained` restores the base alone, with no archive |
| `data_mirror.sh` + timer (04:30 UTC) | pull an include-list from `ubuntu1` with a read-only key (`rrsync -ro /home/bg/dev`), no delete: `indicagent/data` without tapes and pilot, every project's `.env`, the `.git` of projects with unpushed commits, projects with no remote; checks `data/massive/files` matches the source; `--dry-run`, `--prune-excluded` |

Install: copy `*.sh` to `~/standby/`, units to `/etc/systemd/system/`, `systemctl enable --now` the archive service and the three timers (base backup, WAL bound, mirror). Needs `~/.pgpass` with the `replicator` password for db `replication`, and `~/.ssh/mirror_ed25519` whose public half sits in `ubuntu1`'s `authorized_keys` with `command="/usr/bin/rrsync -ro /home/bg/dev",restrict`.

Drill: take counts and `pg_current_wal_lsn()` on the primary while it is quiet, `pg_switch_wal()`, wait for the segment to appear in `~/backup/wal`, then `restore_drill.sh <lsn> <counts file>`.

Status metrics: `standby_probe.sh` and `indicagent-standby-probe.{service,timer}` run on `ubuntu1`, not here. They read this host over ssh every 5 minutes and write node-exporter textfile metrics (`/var/lib/node-exporter-textfile/standby.prom`, mounted into the `node-exporter` container); rules are group `standby_backup` in `production/alertmanager-rules.yml`. Create the folder once on `ubuntu1` (`sudo mkdir -p /var/lib/node-exporter-textfile && sudo chown bg: /var/lib/node-exporter-textfile`) before `docker compose up -d`, or Docker creates it root-owned and the probe cannot write. Pipe each restore drill to `~/backup/restore_drill.log` so its age is tracked.

Retirement of the streaming standby (lead e2 revision 3, 2026-12-04; each step only after the one before):
1. At the heavy slot, `pg_base_backup.sh` takes the first self-contained zstd base; `pg_verifybackup` passes in the run.
2. `restore_drill.sh --self-contained <tables file>` restores it alone, with no archive, and every listed table answers.
3. Then, on `ubuntu2`: `docker stop timescaledb && docker rm timescaledb`; on the primary: `SELECT pg_drop_replication_slot('ubuntu2_standby');`; on `ubuntu2`: `docker volume rm production_timescale-data` (156 GB). The archive slot `ubuntu2_archive` and `max_slot_wal_keep_size` stay.
4. The next base run prunes to the two-base rule; then `data_mirror.sh` runs and `data_mirror.sh --prune-excluded` cuts the mirror.

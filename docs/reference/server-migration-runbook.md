# Server migration runbook

**Version:** 2.0
**Status:** done. Cutover 2026-11-12 and Phase 5 the same day; the streaming standby built in Phase 5 was retired 2026-12-05 (`production/standby/README.md`).
**Last Updated:** 2026-12-12

The record of the move from the old server (24 threads, 29 GB RAM, 914 GB disk, now `ubuntu2`, the backup) to the new one (Ryzen AI 9 HX 370, 64 GB, 2 TB, now `ubuntu1`). The move copied Postgres physically (never `pg_dump`, hypertable chunks do not restore from dumps) and kept one writer at all times. The phase-by-phase plan is in git history; current backup and restore procedures are in `docs/operations/operations-disaster-recovery.md`.

## Cutover record (2026-11-12)

Executed from OLD over SSH, owner approving. Deviations from the plan above:

- Owner decision: NEW runs the latest of everything; on any mismatch OLD is upgraded, never NEW downgraded. The Postgres image was built on NEW from `latest-pg18` (PG 18.6, TimescaleDB 2.32.0, pgvector 0.8.7, llvm21 build deps) instead of copying OLD's image. A newer-minor standby replayed OLD's PG 18.4 / TimescaleDB 2.27.1 stream without trouble; the extension catalogs were updated with `ALTER EXTENSION` after promotion.
- Python: `uv.lock` covers only the dev group; the runtime set is `requirements.txt`. NEW's venv is built from it at the newest versions. scipy 1.18 changed three outputs, fixed in code and gated: `rank_float64` (float32 ranks), local skew and kurtosis in `research/evaluate.py` (d**3 and d**4 moments), regime goldens regenerated with a flip report (no label flips). `repro_frozen` is bit-identical on the new stack.
- The base backup took about six minutes for 88 GB; promotion was at LSN 204D/D84100E8 after OLD's clean shutdown (checkpoint 204D/D8410070). Counts matched the baseline in `data/scratch/migration-baseline/`.
- The IB Gateway first-prompt 2FA expired before approval; a container restart sent a fresh prompt and the probe then reported authenticated.
- The dashboard needed `npm ci` before first start; NEW also needed the Node install.
- OLD's units are disabled and its Postgres and gateway containers set to `restart=no`; OLD's Postgres volume is intact for rollback until the soak ends.
- Network identity: NEW took the old address `<ubuntu1-address>` and OLD moved to `<ubuntu2-address>`, both as fixed addresses in netplan (OLD first, then NEW, each with a rollback script). Router reservations for the two MAC addresses (NEW `38:05:25:30:cb:a3`, OLD `c8:ff:bf:0d:1a:d6`) are still worth adding so the DHCP pool never hands those addresses out. `.61` belongs to another device.
- Cloudflare tunnel (`cloudflared`, remotely managed ingress) and remote SSH through `ssh.<domain>` now run from NEW; OLD's tunnel is disabled.

## Phase 5 record (2026-11-12)

`ubuntu2` was reformatted the same day (soak dropped by the owner: still building, not production). Units and scripts: `production/standby/`.

- Standby (retired 2026-12-05): slot `ubuntu2_standby`, base backup 92.8 GB in about 6 minutes, streaming with zero replay lag. Settings scaled to 29 GB (`shared_buffers` 7GB, `work_mem` 128MB); `max_connections` and `max_locks_per_transaction` equal the primary's.
- Backup: `pg_receivewal` archive (slot `ubuntu2_archive`) plus weekly base backup (first one 40 GB gzip, verified).
- Restore drill passed: first base backup plus WAL recovered to LSN `204D/E90F2000` in a scratch container; 10 of 10 table counts equal the primary's at that point. Duration 497 s (extract 465 s, recovery 11 s).
- Mirror: `~/dev` pulled daily (87 GB first run). The pull key on `ubuntu1` allows only read-only rsync of `/home/bg/dev`; a write and a shell login were both refused.
- `pg_receivewal` writes mode 600 files, so a restore container running as another uid cannot read them; `restore_drill.sh` makes the archive readable first, and a real restore must do the same.
- Decided 2026-11-15 (owner): no off-site copy; ubuntu2 is the backup (accepted risk, todo 618). Failed or stale jobs are visible through `standby_probe.sh` metrics, rules and a Grafana row (2026-11-13); the disaster recovery doc is rewritten to match this design.


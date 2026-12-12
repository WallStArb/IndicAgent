# New machine setup

**Version:** 4.0
**Status:** current
**Last Updated:** 2026-12-12

To recover the platform after losing a server, follow
`docs/operations/operations-disaster-recovery.md`: the database comes from backup. There is no
supported way to build the schema by replaying `production/migrations/` on an empty database, and
`scripts/infrastructure/setup/infrastructure_db_setup.sh` must never run against a populated one (it
replays every migration, some of which delete or truncate data).

## Order

1. Clone the repo to `/home/bg/dev/indicagent` (the unit files use that path and user `bg`).
2. Restore `.env` and `production/.env` from the mirror; there is no `.env.example`. Variables are
   listed in `docs/reference/configuration.md`.
3. `cd production && docker compose up -d`.
4. Restore the database (disaster recovery doc).
5. `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt`; in `dashboard/`, `npm ci`.
6. Copy the unit files to `/etc/systemd/system/` and run `sudo systemctl daemon-reload`. Enable units
   by name only. A glob would also enable the dormant streaming units, the disabled auditors and the
   uninstalled Massive nightly. The set enabled on ubuntu1 on 2026-12-12:
   - `indicagent-api`, `indicagent-dashboard`, `indicagent-compression-auditor`
   - `indicagent-redpanda-ready`, `indicagent-timescaledb-ready`, `indicagent-infrastructure.target`
     and `indicagent-wave1.target` to `indicagent-wave4.target`
   - `indicagent-host-thermal-cap` (ubuntu1 only)
   - timers `indicagent-split-feed-auditor` and `indicagent-standby-probe` (the latter from
     `production/standby/`)
   - the six blocking timers, which were disabled that day only because a run held them:
     `indicagent-alpaca-nightly`, `indicagent-bar-derivation-daily`, `indicagent-bar-derivation-grid`,
     `indicagent-bar-reconciliation-audit`, `indicagent-dividend-event-writer-yahoo`,
     `indicagent-regime-coverage-auditor`
   - on `ubuntu2`, the backup units in `production/standby/` (its README)

Host sysctls and the thermal cap are described in `docs/operations/operations-infrastructure.md`.

# IndicAgent Production DB and Infra

**Version:** 2.3.0  
**Last Updated:** 2026-02-12  
**Status:** Current

Database, migrations, and infrastructure for IndicAgent. For the full list of runtime services (indicator-processor, timeframe-builder, intelligence-processor, coordination, etc.), see the root [README.md](../README.md) and [services/README.md](../services/README.md).

## Structure
- `migrations/`: Authoritative SQL migrations (run in order)
- `schemas/`: Dev convenience schema (aligned with migrations)
- `scripts/`: DB setup and verification helpers
- `config/`: Infra configs (e.g., Dragonfly)

## Usage

1. Database schema. Never replay `migrations/` over an existing database: several delete or truncate
   data. A lost database is restored from backup (`docs/operations/operations-disaster-recovery.md`).
2. Apply one new migration on its own, after a dry run, and not while a run is in flight:
```bash
.venv/bin/python tools/migration_dry_run.py production/migrations/NNN_name.sql
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 -f production/migrations/NNN_name.sql
```

3. Start databases with Docker Compose (`--no-recreate` leaves a running database in place when its
   compose definition has changed)
```bash
cd production
docker compose up -d --no-recreate

# TimescaleDB: postgres://postgres:postgres@localhost:5432/indicagent
```

## Runtime (systemd services)

Core services are managed by systemd (see `services/`):
- `indicagent-backend-api.service` (FastAPI, port 8000)
- `indicagent-websocket.service` (Socket.IO, port 8001)
- `indicagent-hf-tws.service` (IBKR high-frequency daemon)

Install and start:
```bash
sudo cp /home/bg/projects/indicagent/services/indicagent-*.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable indicagent-backend-api indicagent-websocket indicagent-hf-tws
sudo systemctl start indicagent-backend-api indicagent-websocket indicagent-hf-tws
```

## Dragonfly (Redis-compatible)
- Sample config: `production/config/dragonfly.conf`
- Start (example):
```bash
docker run -d --name dragonfly -p 6379:6379 \
  -v $PWD/production/config/dragonfly.conf:/etc/dragonfly.conf \
  docker.dragonflydb.io/dragonflydb/dragonfly \
  --redis-compatible yes --appendonly yes --dir /data --dbfilename dump.aof
```

Adjust flags to your environment.


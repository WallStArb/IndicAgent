# IndicAgent Command Cheatsheet

**Version:** 3.0
**Status:** current
**Last Updated:** 2026-11-13

## Development Setup
```bash
source .venv/bin/activate
pip install -r requirements.txt

# TimescaleDB and Redpanda run in Docker. --no-recreate starts stopped containers without replacing a
# running database whose compose definition has changed (operations-database.md, Postgres settings).
cd production && docker compose up -d --no-recreate timescaledb redpanda

# Database schema: never replay production/migrations/ over an existing database, several migrations
# delete or truncate data. A lost database is restored from backup
# (docs/operations/operations-disaster-recovery.md). Apply a new migration on its own, after a dry run:
#   .venv/bin/python tools/migration_dry_run.py production/migrations/NNN_name.sql
#   PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -v ON_ERROR_STOP=1 -f production/migrations/NNN_name.sql
```

## System Operations
```bash
# All services are systemd-managed (Restart=always, start on boot)
# Authoritative unit files: /etc/systemd/system/ (templates in production/systemd/);
# the authoritative service DAG is production/dag_manifest.yaml
sudo systemctl status 'indicagent-*'
sudo systemctl restart indicagent-api   # enabled; the streaming units (provider-merger, bar-aggregator) are dormant, restart them only when a feed returns

# The streaming path (provider-merger, bar-aggregator and the other compute daemons) is
# DORMANT while the live feed is down; today's data arrives by nightly batch backfill.
# the IBKR lane (provider, fetcher, gateway) was deleted 2026-11-13; step 7 rebuilt canonical
# from Massive and Alpaca (2026-11-16); the v2.x units (intelligence-pipeline, signal-writer, signal-tracker-compute,
# llm-writer, narrative-compute, alpha-swarm) were removed in 185-45 / todo 509.


# Health / metrics -- all agents emit via the OTel SDK (src/observability/metrics.py) to a
# single OTel Collector, which exposes one Prometheus exporter for every service (per-service
# metrics ports like the old 9113-9133 range no longer exist for most services):
curl http://localhost:8889/metrics   # OTel Collector Prometheus exporter -- every service's metrics

# A handful of services declare their own METRICS_PORT (production/systemd/*.service); the port answers
# only while that unit is enabled and running (all five below are disabled today):
curl http://localhost:9005/metrics   # Config Service
curl http://localhost:9006/metrics   # Outbox Dispatcher
curl http://localhost:9007/metrics   # Self-Healing Agent
curl http://localhost:9131/metrics   # Service Auditor
curl http://localhost:9132/metrics   # Alerting Agent

# Grafana & Prometheus (optional -- dashboards and alerts)
cd production && docker compose up -d prometheus grafana
# Grafana: http://localhost:3001. Prometheus data source is preconfigured.
# Prometheus UI: http://localhost:9090  (query and targets)
# Note: 3001 avoids conflict with IndicAgent dashboard (Next.js on 3000)

# Direct invocation (debugging only)
.venv/bin/python -m uvicorn src.api.main:app --host 0.0.0.0 --port 8000
```

## Bar data layer
# Every vendor answer lands in ohlcv_raw (last-wins, old values in ohlcv_revision); canonical
# market_data_ohlcv is a selection from raw by bar_source_policy. Sources and owners:
# docs/foundation/canonical-truth-registry.md. The v2.x pipeline reset script is gone (185-45).
```bash
systemctl list-timers | grep indicagent   # alpaca-nightly 04:40 UTC, grid 05:45 UTC, D7 06:00 UTC

# Alpaca SIP capture (dry run still asks the vendor; add --apply to write). Never --apply while
# logs/corpus_rerun_quiesce.json exists: even a raw-only load marks the series stale and the held run
# refuses its next step.
.venv/bin/python -m scripts.ops.bars.ops_bar_nightly --vendor alpaca --symbols AAPL MSFT --days 5

# Proof that canonical is a pure function of raw plus policy (read-only)
.venv/bin/python scripts/ops/bars/ops_selection_gate.py --compare --timeframes 5m --symbols AAPL

# Current source policy
PGPASSWORD=postgres psql -U postgres -h localhost -d indicagent -c \
  "SELECT timeframe, symbol, valid_from, valid_to, primary_source, fallback_source FROM bar_source_policy_current WHERE symbol IS NULL ORDER BY 1, 3"

# Re-derive canonical 1d for named symbols. This writes canonical bars: never run it while
# logs/corpus_rerun_quiesce.json exists, because any canonical write breaks the held run's
# hold continuity gate and forces a new run.
PYTHONPATH=. .venv/bin/python services/bar_derivation.py --stage daily --symbols AAPL,MSFT --apply
```

## Development & Testing
```bash
.venv/bin/pytest tests/unit/ -n auto   # Unit tests, parallel (-n 0 for pdb)
.venv/bin/pytest tests/integration/ -v # Integration, on the disposable cluster: docker compose -f production/docker-compose.testdb.yml -p indicagent-testdb up -d --wait
.venv/bin/ruff check . --fix           # Linting
.venv/bin/black .                      # Formatting
.venv/bin/vulture                      # Dead code (config + whitelist in pyproject.toml/tools/vulture_whitelist.py)
.venv/bin/mypy src/ --ignore-missing-imports | .venv/bin/mypy-baseline filter  # Gated in CI (todo 311); blocks only NEW errors, .mypy-baseline.txt grandfathers the rest
.venv/bin/mypy src/ --ignore-missing-imports 2>&1 | .venv/bin/mypy-baseline sync --sort-baseline  # Regenerate the baseline after cleaning up pre-existing errors
cd dashboard && npm run dev            # Frontend dev server
tools/lint_env_check.sh               # Before a push: the CI lint steps in CI's own env (py3.13, ruff/black/vulture/mypy/mypy-baseline only); the project .venv gives different mypy results
.venv/bin/python tools/ci_status.py --wait  # After a push: CI checks of origin/main from the GitHub API (no gh on this host); exit 0 only when all pass
```

## Environment Variables
```bash
INDICAGENT_ENV="development"
DATABASE_URL="postgresql://postgres:postgres@localhost:5432/indicagent"
KAFKA_BOOTSTRAP_SERVERS="localhost:19092"
```

## Cross-sectional spread tracker (deleted)

The cross_sectional_spread_tracker service was deleted in 186-19; the long-short construction role is the research package's R1 rule, and the decile spec is in `docs/research/summary-cards/legacy-ctf-momentum-decile-ls.md`.

## Kafka / Redpanda
```bash
# Topics
docker exec redpanda rpk topic list
docker exec redpanda rpk topic describe <topic-name>
docker exec redpanda rpk topic consume <topic-name> --from-beginning
docker exec redpanda rpk topic create <topic-name> --partitions 1 --replicas 1
docker exec redpanda rpk topic delete <topic-name>
docker exec redpanda rpk topic stats <topic-name>

# Retention (ms: 1h=3600000, 1d=86400000, 7d=604800000)
docker exec redpanda rpk topic create <name> --config retention.ms=86400000
docker exec redpanda rpk topic alter-config <name> --set retention.ms=86400000

# Consumer groups -- check lag, reset offsets
docker exec redpanda rpk group list
docker exec redpanda rpk group describe <group-name> --topic <topic>
docker exec redpanda rpk group reset-offset <group> --topic <topic> --to-earliest

```

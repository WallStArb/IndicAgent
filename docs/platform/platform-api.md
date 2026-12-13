# Platform API

The FastAPI service (`indicagent-api`, port 8000, `src/api/main.py`) serves the dashboard and operators. It is read only: CORS allows GET, HEAD and OPTIONS, and no route writes. It reads TimescaleDB and holds no state of its own.

There are no streaming routes. The SSE router went with the v2.x signal path; a future real-time surface starts from a named feed and consumer, not from restoring it.

## Routes

The route files in `src/api/routes/` are the reference.

| Prefix | Routes |
|---|---|
| `/health` | `/`, `/database`, `/full`, `/system` (also `GET /health` on the app) |
| `/api` | `/instruments`, `/instruments/{symbol}`, `/market-data/{symbol}/{timeframe}`, `/symbols` |
| `/api/pipeline` | `/config`, `/summary` |
| `/api/data` | `/summary` |
| `/api/system` | `/units`, `/dlq` |
| `/api/universe` | `/summary`, `/{symbol}` |
| `/api/concepts` | `/summary` |
| `/api/research` | `/summary` |
| `/api/vocabulary` | `/{namespace}` |

The health prefix is `/health`, not `/api/health`.

## Operations

The API emits `sd_notify` watchdog pings from a background health task that also sets the `api_health` gauge. Without `NotifyAccess=main` in the unit, `watchdog_notify_suppressed_total{agent_id="indicagent-api"}` rises and systemd restarts the service.

| Symptom | Cause | Fix |
|---|---|---|
| `Address already in use` on `:8000` | an old uvicorn process | `kill $(lsof -ti:8000)` |
| `ConnectionDoesNotExistError` | TimescaleDB not ready | wait for `indicagent-timescaledb-ready.service` |

```bash
systemctl status indicagent-api
curl -s http://localhost:8000/health/full
```

Metrics are pushed over OTel; there is no `/metrics` endpoint.

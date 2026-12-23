<!-- generated-by: gsd-doc-writer -->
# REST API Endpoints

**Version:** 4.0
**Status:** current
**Last Updated:** 2026-12-12

Read only: CORS allows GET, HEAD and OPTIONS and no route writes. There are no streaming routes; a future real-time surface starts from a named feed and consumer, not from restoring the v2.x SSE router. A 30 s background task sets the `api_health` gauge and sends the systemd watchdog ping.

FastAPI backend routes. Server: `uvicorn src.api.main:app` on `:8000`. Verified 2026-12-12 against `src/api/main.py` router registration (`app.include_router(...)`) and `@router.get/post/put/delete` decorators in every file under `src/api/routes/`.

---

## Root & Health

Registered directly on `app` (no router prefix) in `src/api/main.py`, plus the `health` router at prefix `/health`:

| Route | Description |
|-------|-------------|
| `GET /` | API identity/version banner |
| `GET /health` | Standards-compliant basic health check (separate from the `health` router below — defined inline in `main.py`) |
| `GET /metrics` | **Not a metrics endpoint.** Always returns `404` with JSON guidance: metrics are served by the OTel Collector at `:8889/metrics` (Prometheus scrape format), not by the API process itself. Grafana (`:3001`) points at the Collector, not at this route. |
| `GET /health/` | Basic health check (`health.router`'s own root) |
| `GET /health/database` | Database connectivity check |
| `GET /health/full` | Comprehensive health check — 503 if any component unhealthy |
| `GET /health/system` | Machine-readable system health: lag, DLQ depth, replay gauge, agent heartbeats |

> **Confirmed:** the health router prefix is `/health`, not `/api/health` — `app.include_router(health.router, prefix="/health", tags=["health"])` in `src/api/main.py`. All other routers below are mounted under `/api` (or a deeper `/api/...` prefix), health is the one exception.

---

## Market Data — `market_data.router`, prefix `/api`

| Route | Description |
|-------|-------------|
| `GET /api/market-data/{symbol}/{timeframe}` | Historical OHLCV bars. `limit` query param (default 100, max 1000). Timeframe: 1m/5m/15m/1h/4h/1d |
| `GET /api/symbols` | Active symbols with metadata |

## Instruments — `instruments.router`, prefix `/api`

| Route | Description |
|-------|-------------|
| `GET /api/instruments` | All active instruments |
| `GET /api/instruments/{symbol}` | Single instrument by base symbol |

## Dashboard surfaces

| Route | Router, prefix |
|-------|----------------|
| `GET /api/pipeline/config`, `GET /api/pipeline/summary` | `pipeline.router`, `/api/pipeline` |
| `GET /api/data/summary` | `data.router`, `/api/data` |
| `GET /api/system/units`, `GET /api/system/dlq` | `system.router`, `/api/system` |
| `GET /api/universe/summary`, `GET /api/universe/{symbol}` | `universe.router`, `/api/universe` |
| `GET /api/concepts/summary` | `concepts.router`, `/api/concepts` |
| `GET /api/research/summary` | `research.router`, `/api/research` |

## Vocabulary — `vocabulary.router`, prefix `/api/vocabulary`

| Route | Description |
|-------|-------------|
| `GET /api/vocabulary/{namespace}` | Codes/labels/groups for a Controlled Vocabulary namespace (see `docs/foundation/controlled-vocabulary-registry.md`). 404 for an unregistered namespace, 503 on genuine backend failure — the two are deliberately not collapsed into one status |

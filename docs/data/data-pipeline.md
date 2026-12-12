# Data Pipeline

**Version:** 3.0
**Status:** current for the tier concept; condensed 2026-12-12 (full text at commit `ebcbf9f7a`, including the v2.x service table and event bus, deleted in phase 185-45)
**Last Updated:** 2026-12-12

Data moves through three thermal tiers: hot (Redpanda streams, sub-millisecond), warm (processing services, under 10 ms per bar) and cold (TimescaleDB, async batch writes). The real-time path never touches the database directly; Kafka is transport, not a state store (CLAUDE.md "Key Rules").

```
Provider -> Hot (Redpanda) -> Warm (processing services) -> Cold (TimescaleDB)
```

The streaming path is dormant while no feed exists. Today's data arrives by nightly batch into `ohlcv_raw`, then canonical selection by `bar_source_policy`; the v3.5 research pipeline reads canonical bars (`docs/foundation/layer-map.md`).

## Hot tier

A provider publishes normalized bars to `{env}.market.bars.raw.{provider}`; `indicagent-provider-merger` routes them to `{env}.market.bars` (canonical 1m), and `indicagent-bar-aggregator` aggregates to `{env}.market.bars.htf` (5m to 1d). The env prefix is `{env}.` (`development.` in dev, empty in production). Always build topics through `src/core/stream_keys.py`. Each service reads through an exclusive consumer group, so offsets are per service and replay on restart is automatic.

## Warm tier

Each service owns one responsibility and is deployed, restarted and scaled on its own; the stream bus is the only contract between services. Self-healing: `indicagent-bar-auditor` detects gaps in `market_data_ohlcv` (no subscriber fills them today; the nightly batch chain does), and `indicagent-bar-replay` replays history into the pipeline for bootstrap or recovery (checkpointed, self-terminating).

## Cold tier

PostgreSQL with TimescaleDB, `:5432`, database `indicagent`, written by writers in async batches. `market_data_ohlcv` (primary time column `timestamp`) is written only by `ohlcv_raw` selection and `bar_derivation`. asyncpg needs an explicit JSONB codec on a bare connection, or JSONB returns as strings (details in `docs/reference/gotchas.md`).

See also: `docs/data/data-provider.md`, `docs/data/data-foundation.md`, `docs/concepts/dag-execution.md`.

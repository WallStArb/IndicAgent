"""
Stream key helpers and Kafka topic builders.

Version: 3.2.0
Last Updated: 2026-05-07

Kafka topic builder functions (topic_*) and message_key() are the API.

Removed in Phase 30 (no remaining callers in services or API):
  quote_latest, llm_scores_cache, setup_performance_weights_cache,
  drift_ks, drift_cusum, get_stream_maxlen,
  ticks_pattern, market_pattern, indicators_pattern,
  intelligence_pattern, intelligence_i7_pattern, intelligence_i8_pattern,
  signals_pattern, narratives_pattern

Removed in v2.2 (Phase 44.2 in-process consolidation + Phase 44.3):
  topic_intelligence_i7, topic_winner, topic_attribution

Removed in v3.2 (Phase 44.2 DAG retirement + Phase 80 spec cleanup):
  topic_indicators, topic_signals, topic_audit — retired topics, no live consumers
  topic_quality_gated, topic_regime_gated, topic_tod_adjusted,
  topic_calibrated, topic_ranked — Phase 40 6-stage microservice DAG retired
  topic_data_quality — pipeline.data_quality never created, unused
  topic_intelligence_pipeline_state — topic deleted (Kafka is transport not state store)

Removed in todo 509 (2026-10-26; producers deleted in 185-45 and earlier):
  DLQ topics for roll, feature_writer, signal_writer, lifecycle_writer, signal_tracker,
  llm_writer, transform_graduation and signal_lineage; topic_intelligence_i7_signals;
  the Redis key helpers (prefix, live_tick, market, intelligence, intelligence_i7, signals,
  signals_aggregated, narratives_group, system_events, llm_calls_stream, llm_outcomes_stream,
  intelligence_i8); topic_market_ticks (no producer) and topic_intelligence_shadow (its
  pipeline is gone); the I8 narrative topics (topic_narratives, topic_narratives_group,
  topic_intelligence_i8), whose producer went with the AI stack
Removed with the SSE bridge (dashboard v3.5 slice 1, 2026-10-26): topic_signals_aggregated,
  topic_intelligence_journal
Removed in todo 509 item 3 (2026-10-26, ML batch chain deleted): topic_ml_data_quality_alerts,
  topic_ml_discovery_results, topic_ml_orchestrator_dlq
"""

from __future__ import annotations

from src.core.service_utils import TF_SECONDS  # noqa: F401 — re-exported for consumers

# ---------------------------------------------------------------------------
# Kafka topic builders (Phase 30+)
# env_prefix() is period-separated; contrast with the Redis prefix() below.
# ---------------------------------------------------------------------------


def env_prefix(env_name: str) -> str:
    """Return Kafka topic prefix: 'dev.' for env_name='dev', '' for env_name=''."""
    return f"{env_name}." if env_name else ""


def topic_gap_requests(env_name: str) -> str:
    """Kafka topic for BarGapRequest gap-fill events from BarAuditor."""
    return f"{env_prefix(env_name)}market.events.gap_requests"


def topic_market_data_quality(env_name: str) -> str:
    """ProviderQualityEvent side-channel: provider latency, gaps, failovers.

    Distinct from topic_data_quality (pipeline.data_quality — pipeline-level
    signal gate events). This topic carries per-provider bar delivery telemetry
    for SLA monitoring and ML training signals.
    """
    return f"{env_prefix(env_name)}market.data.quality"


# ---------------------------------------------------------------------------
# ML topics (Phase 56)
# ---------------------------------------------------------------------------


def topic_config_updates(env_name: str) -> str:
    """Kafka topic for OPS config change propagation (compacted).

    Topic configuration (created via rpk/admin tools):
      - cleanup.policy=compact
      - min.cleanable.dirty.ratio=0.1
      - partitions=1 (single-partition for global ordering; key is config_key)

    Partition key: config_key (TEXT) - ensures per-key ordering.

    Event contract (JSON payload):
      {
        "schema_version": 1,            # config update event schema version
        "config_key": "regime.prob_min",
        "config_value": "0.35",          # string-encoded; consumer parses by value_type
        "value_type": "float",            # int|float|bool|json|string
        "version": 7,                     # config_state.version after update
        "changed_at": "2026-05-29T12:00:00Z",
        "changed_by": "operator@example.com",
        "operation": "set" | "revert",
        "reason": "optional reason text",
        "redacted": false,
        "correlation_id": "uuid4"
      }

    Tombstone behavior: value=null deletes key from compacted log (not used currently;
    revert publishes a new value, never null). New consumers receive full latest state
    by reading from beginning of compacted topic.

    NOTE: This topic carries OPS config only (hot-reloadable).
    INFRA config (DATABASE_URL, secrets) lives in .env files.
    STRUCT config (plugin tiers, DAG order) lives in code and requires deployment.
    """
    return f"{env_prefix(env_name)}config.updates"


def message_key(symbol: str, timeframe: str | None = None) -> str:
    """Kafka partition routing key.

    Returns 'SYMBOL:TF' when timeframe is provided, or 'SYMBOL' for tick topics.
    """
    if timeframe:
        return f"{symbol}:{timeframe}"
    return symbol

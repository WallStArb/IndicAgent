"""Tests for stream key helpers."""

from src.core.stream_keys import (
    env_prefix,
    message_key,
)

# ---------------------------------------------------------------------------
# Kafka topic builder tests (Phase 30+)
# ---------------------------------------------------------------------------


def test_env_prefix_with_name() -> None:
    assert env_prefix("dev") == "dev."


def test_env_prefix_empty() -> None:
    assert env_prefix("") == ""


def test_message_key_with_timeframe() -> None:
    assert message_key("ES", "1m") == "ES:1m"


def test_message_key_without_timeframe() -> None:
    assert message_key("ES") == "ES"


def test_message_key_none_timeframe() -> None:
    assert message_key("GC", None) == "GC"


# ---------------------------------------------------------------------------
# Provider abstraction stream key tests (Phase 54-01)
# ---------------------------------------------------------------------------


def test_topic_market_data_quality() -> None:
    from src.core.stream_keys import topic_market_data_quality

    assert topic_market_data_quality("development") == "development.market.data.quality"


# ---------------------------------------------------------------------------
# Plan 067-01 Task 4: Alerting and Gap-Fill DLQ stream keys — RED phase
# ---------------------------------------------------------------------------

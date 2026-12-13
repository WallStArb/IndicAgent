"""Tests for stream key helpers."""

from src.core.stream_keys import env_prefix

# ---------------------------------------------------------------------------
# Kafka topic builder tests (Phase 30+)
# ---------------------------------------------------------------------------


def test_env_prefix_with_name() -> None:
    assert env_prefix("dev") == "dev."


def test_env_prefix_empty() -> None:
    assert env_prefix("") == ""


# ---------------------------------------------------------------------------
# Provider abstraction stream key tests (Phase 54-01)
# ---------------------------------------------------------------------------


# ---------------------------------------------------------------------------
# Plan 067-01 Task 4: Alerting and Gap-Fill DLQ stream keys — RED phase
# ---------------------------------------------------------------------------

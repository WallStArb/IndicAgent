"""init_otel_providers raises when the collector does not accept the startup metrics export."""

import socket
from concurrent import futures
from unittest.mock import MagicMock

import grpc
import pytest
from opentelemetry.proto.collector.metrics.v1 import (
    metrics_service_pb2,
    metrics_service_pb2_grpc,
)
from opentelemetry.sdk.trace import TracerProvider

from src.observability import otel


@pytest.fixture
def set_provider(monkeypatch):
    """Run the real init without touching the process-global providers."""
    monkeypatch.delenv("OTEL_VALIDATION_DISABLED", raising=False)
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_METRICS_TIMEOUT", "1")
    monkeypatch.setattr(otel.metrics, "get_meter_provider", lambda: None)
    monkeypatch.setattr(otel.trace, "get_tracer_provider", lambda: TracerProvider())
    setter = MagicMock()
    monkeypatch.setattr(otel.metrics, "set_meter_provider", setter)
    yield setter
    for call in setter.call_args_list:
        call.args[0].shutdown()


def test_closed_port_raises(set_provider):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]

    with pytest.raises(otel.OTelInitError):
        otel.init_otel_providers("test", endpoint=f"http://127.0.0.1:{port}")

    set_provider.assert_not_called()


class _Collector(metrics_service_pb2_grpc.MetricsServiceServicer):
    def Export(self, request, context):
        return metrics_service_pb2.ExportMetricsServiceResponse()


def test_reachable_collector_sets_provider(set_provider):
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=1))
    metrics_service_pb2_grpc.add_MetricsServiceServicer_to_server(_Collector(), server)
    port = server.add_insecure_port("127.0.0.1:0")
    server.start()
    try:
        otel.init_otel_providers("test", endpoint=f"http://127.0.0.1:{port}")
        set_provider.assert_called_once()
        set_provider.call_args.args[0].shutdown()
        set_provider.reset_mock()
    finally:
        server.stop(None)

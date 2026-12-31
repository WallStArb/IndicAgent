"""A test run never reaches a metrics collector.

On 2026-12-31 a unit suite raised eight OneshotJobFailed alerts: one test started a daemon, whose
init_otel_providers pointed the worker at the live collector, and every later test in that worker
exported its deliberate failures. tests/conftest.py now installs providers with no exporter first.
"""

from __future__ import annotations

import os

import src.observability.otel as otel


def test_starting_the_providers_in_a_test_opens_no_exporter(monkeypatch):
    opened: list[str] = []
    for name in ("OTLPMetricExporter", "PeriodicExportingMetricReader", "BatchSpanProcessor"):
        monkeypatch.setattr(otel, name, lambda *_a, _name=name, **_k: opened.append(_name))
    otel.init_otel_providers(service_name="a-test")
    assert opened == []


def test_a_subprocess_of_a_test_does_not_inherit_the_live_endpoint():
    assert os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] == "http://127.0.0.1:9"

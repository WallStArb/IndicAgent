"""The daily borrow-flag snapshot (todo 860): files only, loud on an empty or short answer."""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from scripts.infrastructure.alpaca import alpaca_borrow_capture as cap
from scripts.infrastructure.massive import massive_reference_capture as reference

NOW = datetime(2026, 12, 28, 12, tzinfo=UTC)
PRODUCTION = Path(__file__).resolve().parents[2] / "production"


def _body(n, shortable=True):
    return json.dumps(
        [{"symbol": f"S{i}", "shortable": shortable, "easy_to_borrow": True} for i in range(n)]
    ).encode()


def test_a_snapshot_keeps_the_served_bytes_and_records_the_host(tmp_path):
    body = _body(10)
    path = cap.capture(tmp_path, NOW, lambda url: body)
    assert gzip.decompress(path.read_bytes()) == body
    assert path.name == "assets-20261228T120000Z.json.gz"
    (line,) = (tmp_path / "manifest.jsonl").read_text().splitlines()
    record = json.loads(line)
    assert (record["assets"], record["shortable"], record["file"]) == (10, 10, path.name)
    assert record["url"].startswith("https://paper-api.alpaca.markets/v2/assets?")


@pytest.mark.parametrize(
    "body", [b"[]", b'{"message": "unauthorized"}', _body(5, shortable=False), b"<html>"]
)
def test_an_answer_without_flags_is_refused_and_writes_nothing(tmp_path, body):
    with pytest.raises(cap.CaptureRefused):
        cap.capture(tmp_path, NOW, lambda url: body)
    assert list(tmp_path.iterdir()) == []


def test_an_answer_much_shorter_than_the_last_one_is_refused(tmp_path):
    cap.capture(tmp_path, NOW, lambda url: _body(100))
    with pytest.raises(cap.CaptureRefused, match="89 assets"):
        cap.capture(tmp_path, NOW + timedelta(days=1), lambda url: _body(89))
    assert len(list(tmp_path.glob("assets-*"))) == 1
    (kept,) = tmp_path.glob("rejected-*.json.gz")  # the day cannot be fetched again
    assert gzip.decompress(kept.read_bytes()) == _body(89)


def test_the_last_count_is_read_from_a_snapshot_that_has_no_manifest_line(tmp_path):
    (tmp_path / "assets-20261226T214934Z.json.gz").write_bytes(gzip.compress(_body(100)))
    with pytest.raises(cap.CaptureRefused):
        cap.capture(tmp_path, NOW, lambda url: _body(50))


def test_a_missed_day_raises_an_alert_and_the_timer_runs_daily():
    groups = yaml.safe_load((PRODUCTION / "alertmanager-rules.yml").read_text())["groups"]
    exprs = [r.get("expr", "") for g in groups for r in g["rules"]]
    assert f'absent_over_time(job_completed_total{{job_name="{cap.JOB}"}}[26h])' in exprs
    units = PRODUCTION / "systemd"
    assert "OnCalendar=*-*-* " in (units / "indicagent-alpaca-borrow-capture.timer").read_text()
    service = (units / "indicagent-alpaca-borrow-capture.service").read_text()
    assert "scripts.infrastructure.alpaca.alpaca_borrow_capture" in service


def _main_events(monkeypatch, module, init_error=False):
    """Run order of init, count and flush, with the export stubbed: a real one would write a test's
    completion into live Prometheus and mask a missed run."""
    events: list = []

    def init(name):
        events.append(("init", name))
        if init_error:
            raise module.OTelInitError("collector down")

    counter = type("C", (), {"add": lambda self, n, labels: events.append(labels["status"])})()
    monkeypatch.setattr(module, "init_otel_providers", init)
    monkeypatch.setattr(module, "JOB_COMPLETED_TOTAL", counter)
    monkeypatch.setattr(module, "flush_and_shutdown_metrics", lambda: events.append("flush"))
    return events


@pytest.mark.parametrize("init_error", [False, True])
def test_main_starts_the_meter_and_captures_even_with_the_collector_down(
    monkeypatch, tmp_path, init_error
):
    events = _main_events(monkeypatch, cap, init_error)
    monkeypatch.setattr(cap, "setup_service_logging", lambda *a: None)
    monkeypatch.setattr(cap, "OUT", tmp_path)
    monkeypatch.setattr(cap, "http_fetch", lambda url: _body(10))
    assert cap.main() == 0
    assert events == [("init", f"indicagent-{cap.JOB}"), "success", "flush"]
    assert len(list(tmp_path.glob("assets-*"))) == 1


def test_the_reference_capture_starts_the_meter_before_it_runs(monkeypatch):
    events = _main_events(monkeypatch, reference)
    monkeypatch.setattr(reference, "run", lambda args: events.append("run") or 0)
    assert reference.main(["--only", "splits"]) == 0
    assert events == [("init", f"indicagent-{reference.JOB}"), "run"]

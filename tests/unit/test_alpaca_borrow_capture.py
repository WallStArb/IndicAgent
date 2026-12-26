"""The daily borrow-flag snapshot (todo 860): files only, loud on an empty or short answer."""

from __future__ import annotations

import gzip
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import yaml

from scripts.infrastructure.alpaca import alpaca_borrow_capture as cap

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

"""tools/ic_build_share.py on a fixture recorder log and IC measure log (todo 709)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from tools import ic_build_share  # noqa: E402


def _line(ts: str, event: str, **fields) -> str:
    return json.dumps({**fields, "event": event, "timestamp": ts}) + "\n"


def _recorder_run(day: str, *, finished: bool) -> str:
    lines = [_line(f"{day}T10:00:00Z", "config_service_loaded", key_count=537)]
    lines.append(
        _line(f"{day}T10:00:01Z", "ic_measure.open_tf_phase", tf="1d", phase="setup", seconds=2.0)
    )
    for i, s in enumerate([10.0, 12.0, 11.0, 30.0], start=1):
        lines.append(
            _line(
                f"{day}T10:0{i}:00Z",
                "measure.panel_built",
                tf="1d",
                panel=i,
                of=4,
                first_symbol="A",
                seconds=s,
                peak_rss_mb=1000 * i,
            )
        )
    lines.append(
        _line(
            f"{day}T10:05:00Z",
            "ic_measure.open_tf_phase",
            tf="1d",
            phase="target_panels",
            seconds=63.0,
        )
    )
    lines.append(
        _line(
            f"{day}T10:05:01Z",
            "ic_measure.open_tf_phase",
            tf="1d",
            phase="after_digests",
            seconds=5.0,
        )
    )
    lines.append(
        _line(
            f"{day}T10:05:02Z",
            "ic_measure.open_tf_phase",
            tf="1d",
            phase="feature_keys",
            seconds=10.0,
        )
    )
    lines.append(
        _line(
            f"{day}T10:05:03Z",
            "ic_measure.open_tf_phase",
            tf="1d",
            phase="tf_context",
            seconds=20.0,
        )
    )
    blocks = 2 if finished else 1
    for b in range(1, blocks + 1):
        lines.append(
            _line(
                f"{day}T10:1{b}:00Z",
                "ic_sweep_recorder.block_measured",
                block=b,
                of=2,
                columns=64,
                rows=100,
                fetch_seconds=40.0,
                rank_seconds={"1": 5.0},
                seconds=150.0,
            )
        )
    if finished:
        lines.append(
            _line(
                f"{day}T10:20:00Z",
                "ic_sweep_recorder.measured",
                tf="1d",
                features=128,
                seconds=400.0,
            )
        )
    return "".join(lines)


def test_a_finished_recorder_run_reports_panels_build_measure_and_share(tmp_path):
    log = tmp_path / "ic_sweep_recorder.log"
    log.write_text(
        _recorder_run("2026-12-02", finished=True) + "Traceback (most recent call last):\n"
    )
    (seg,) = ic_build_share.segments([str(log)])
    row = seg.summary()
    assert row["kind"] == "recorder" and row["tf"] == "1d"
    assert row["panels"] == 4 and row["panels_of"] == 4
    assert row["panel_seconds_median"] == 11.5 and row["panel_seconds_p90"] == 30.0
    assert row["panel_seconds_sum"] == 63.0 and row["peak_rss_mb"] == 4000
    assert row["build_seconds"] == 100.0  # 2 + 63 + 5 + 10 + 20
    assert row["measure_seconds"] == 300.0 and row["block_fetch_seconds_sum"] == 80.0
    assert row["complete"] is True and row["build_share"] == 0.25


def test_since_keeps_one_run_apart_and_an_unfinished_run_reports_no_share(tmp_path):
    log = tmp_path / "ic_sweep_recorder.log"
    log.write_text(
        _recorder_run("2026-12-02", finished=True) + _recorder_run("2026-12-03", finished=False)
    )
    assert len(ic_build_share.segments([str(log)])) == 2
    (seg,) = ic_build_share.segments([str(log)], ic_build_share._parse_ts("2026-12-03T00:00:00Z"))
    row = seg.summary()
    assert row["started"].startswith("2026-12-03") and row["blocks"] == 1 and row["blocks_of"] == 2
    assert row["measure_seconds"] == 150.0  # what it has so far
    assert row["complete"] is False and row["build_share"] is None  # never extrapolated


def test_an_ic_measure_run_takes_the_measure_as_tf_complete_less_the_build(tmp_path):
    log = tmp_path / "ic_measure.log"
    log.write_text(
        _line("2026-12-03T10:00:00Z", "config_service_loaded")
        + _line(
            "2026-12-03T10:00:01Z",
            "ic_measure.open_tf_phase",
            tf="5m",
            phase="target_panels",
            seconds=90.0,
        )
        + _line("2026-12-03T10:00:02Z", "snapshot.intraday_axis_built", tf="5m", seconds=40.0)
        + _line(
            "2026-12-03T10:00:03Z",
            "ic_measure.open_tf_phase",
            tf="5m",
            phase="tf_context",
            seconds=10.0,
        )
        + _line("2026-12-03T11:00:00Z", "ic_measure.tf_complete", tf="5m", seconds=400.0)
    )
    (seg,) = ic_build_share.segments([str(log)])
    row = seg.summary()
    assert row["kind"] == "ic_measure" and row["tf"] == "5m"
    assert row["build_seconds"] == 100.0 and row["intraday_axis_seconds"] == 40.0
    assert row["measure_seconds"] == 300.0 and row["build_share"] == 0.25


def test_main_exits_1_when_no_segment_has_a_build_line(tmp_path, capsys):
    log = tmp_path / "x.log"
    log.write_text(_line("2026-12-03T10:00:00Z", "config_service_loaded"))
    assert ic_build_share.main([str(log)]) == 1
    log.write_text(_recorder_run("2026-12-02", finished=True))
    assert ic_build_share.main([str(log)]) == 0
    assert json.loads(capsys.readouterr().out)["build_share"] == 0.25

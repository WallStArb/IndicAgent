"""tools/key_results.py: every key result in OBJECTIVES.md is printed (todo 853)."""

from __future__ import annotations

import subprocess
from datetime import date

import pytest

from tools import key_results as kr

_TODAY = date(2026, 12, 25)


def _ids() -> list[str]:
    return kr.key_result_ids(kr.OBJECTIVES.read_text())


def test_every_objectives_key_result_has_a_source_or_a_named_record():
    ids = _ids()
    assert ids
    known = set(kr.sources(skip_unloaded=False)) | set(kr.NEEDS_RECORD)
    assert set(ids) == known


def test_every_id_is_printed_and_a_failed_source_is_loud():
    def boom() -> str:
        raise RuntimeError("database down")

    measures = dict.fromkeys(kr.sources(skip_unloaded=False), (lambda: "1", "src"))
    measures["K1.1"] = (boom, "research_run")
    lines, code = kr.report(_ids(), measures, _TODAY)
    assert code == 1
    assert [line.split()[0] for line in lines[1:]] == _ids()
    assert "K1.1  FAILED: database down [research_run]" in lines


def test_unloaded_days_needs_a_baseline_and_a_whole_count(tmp_path, monkeypatch):
    monkeypatch.setattr(kr, "REPO_ROOT", tmp_path)
    with pytest.raises(RuntimeError, match="baseline"):
        kr.unexplained_sessions()
    record = tmp_path / "data" / "unloaded_days" / "baseline-20261225.json.gz"
    record.parent.mkdir(parents=True)
    record.touch()

    def run(code: int, out: str):
        def fake(argv, **kwargs):
            assert argv[-2:] == ["--baseline", record]
            return subprocess.CompletedProcess(argv, code, out, "")

        return fake

    text = "unloaded days 2003..2026\n  unexplained: 302913 sessions, 13124 names\n"
    assert kr.unexplained_sessions(run(1, text)).startswith("302913 ")
    assert kr.unexplained_sessions(run(0, "unloaded days 2003..2026\n")).startswith("0 ")
    for code, out in ((2, ""), (1, text + "FAILED: 2 day files hold no traded row: []\n")):
        with pytest.raises(RuntimeError):
            kr.unexplained_sessions(run(code, out))


def test_a_part_sweep_does_not_count_its_timeframe():
    done = [
        f"research/sweeps/1d_h{h}_{s}_x.json" for h in (1, 5, 21, 63) for s in ("long", "short")
    ]
    text = kr.describe_sweeps([*done, "research/sweeps/5m_h1_long_x.json"])
    assert text.startswith("1 of 4 (1d)")
    assert "5m has 1 of 8 blocks" in text

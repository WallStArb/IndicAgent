"""tools/key_results.py: every key result in OBJECTIVES.md is printed (todo 853)."""

from __future__ import annotations

import subprocess
from datetime import date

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


def test_unloaded_days_exit_one_is_a_finding_and_two_is_a_failure():
    def run(code: int, out: str):
        return lambda *a, **k: subprocess.CompletedProcess(a, code, out, "")

    text = "unloaded days 2003..2026\n  unexplained: 302913 sessions, 13124 names\n"
    assert kr.unexplained_sessions(run(1, text)).startswith("302913 ")
    assert kr.unexplained_sessions(run(0, "unloaded days 2003..2026\n")).startswith("0 ")
    try:
        kr.unexplained_sessions(run(2, ""))
    except RuntimeError:
        pass
    else:
        raise AssertionError("exit 2 must not read as a count")

"""tools/pin_drift.py: the executed-file set is derived from the runner, and drift is reported."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools import pin_drift  # noqa: E402


def test_the_judges_come_from_the_runner_constants_not_a_hand_list():
    scripts = pin_drift.judge_scripts()
    assert scripts["COLUMN_SCREEN"] == Path("scripts/ops/ops_feature_column_screen.py")
    assert {"PILOT_COMPUTE_GATE", "CANARY"} <= set(scripts)
    assert all(p.suffix == ".py" and (ROOT / p).is_file() for p in scripts.values())


def test_the_executed_files_are_the_runner_its_judges_and_their_imports():
    files = pin_drift.executed_files()
    assert files["services/corpus_rerun.py"] == "runner"
    assert files["scripts/ops/ops_feature_column_screen.py"] == "judge COLUMN_SCREEN"
    assert files["services/corpus_rerun_data_gate.py"] == "import"
    assert all((ROOT / p).is_file() for p in files)


def test_drift_is_filtered_to_executed_files_with_their_roles(monkeypatch):
    files = {"services/corpus_rerun.py": "runner", "scripts/ops/x.py": "judge X"}
    seen = {}

    def fake_git(*args):
        seen["args"] = args
        return "scripts/ops/x.py\n"

    monkeypatch.setattr(pin_drift, "_git", fake_git)
    assert pin_drift.drifted("a", "b", files) == [("scripts/ops/x.py", "judge X")]
    assert seen["args"][:3] == ("diff", "--name-only", "a..b")
    assert set(seen["args"][4:]) == set(files)


def test_main_exits_1_on_drift_and_0_when_clean(monkeypatch, capsys):
    monkeypatch.setattr(pin_drift, "_run_commit", lambda run_id: "pin")
    monkeypatch.setattr(pin_drift, "_git", lambda *a: "same\n" if a[0] == "rev-parse" else "")
    monkeypatch.setattr(pin_drift, "executed_files", lambda: {"a.py": "runner"})
    monkeypatch.setattr(pin_drift, "drifted", lambda pin, ref, files: [])
    assert pin_drift.main(["run-1"]) == 0
    monkeypatch.setattr(pin_drift, "drifted", lambda pin, ref, files: [("a.py", "runner")])
    assert pin_drift.main(["run-1"]) == 1
    assert "re-pin first" in capsys.readouterr().out


def test_a_run_id_or_a_commit_is_required():
    with pytest.raises(SystemExit):
        pin_drift.main([])

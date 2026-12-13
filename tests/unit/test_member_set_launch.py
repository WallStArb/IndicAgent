"""The member-set resolver's heavy-slot launcher (scripts/ops/member_set_launch.sh, todo 442 plan 2): host_gate, then
run_guarded with the stage label the resolver requires, against the guarded-run lab's stubs."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_guarded_run_launch_paths import SCRIPTS, Lab, _commit

SCRIPT = SCRIPTS / "member_set_launch.sh"

_PYTHON = """#!/bin/sh
case "$*" in
  *resolve_combined_member_set*) echo "$PWD $* stage=$GUARDED_STAGE" >> "$STUB_LOG"; exit "${JOB_RC:-0}";;
esac
exec "$BASE_STUBS/python" "$@"
"""


class MemberSetLab(Lab):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        shutil.copy(SCRIPT, self.repo / "scripts" / "ops" / SCRIPT.name)
        base = tmp_path / "base_bin"
        base.mkdir()
        python = self.repo / ".venv" / "bin" / "python"
        shutil.move(python, base / "python")
        python.write_text(_PYTHON)
        python.chmod(0o755)
        self.env["BASE_STUBS"] = str(base)
        self.worktree = tmp_path / "wt-batch"
        _commit(self.worktree)
        self.capture = tmp_path / "capture.json"
        self.capture.write_text("{}")

    def launch(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.repo / "scripts" / "ops" / SCRIPT.name), *args],
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def jobs(self) -> list[str]:
        return [c for c in self.calls() if "resolve_combined_member_set" in c]


@pytest.fixture
def lab(tmp_path: Path) -> MemberSetLab:
    return MemberSetLab(tmp_path)


def test_the_launcher_parses() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


def test_the_resolver_runs_guarded_in_the_worktree_with_its_stage_label(lab: MemberSetLab) -> None:
    result = lab.launch(str(lab.worktree), str(lab.capture))
    assert result.returncode == 0, lab.status_text()
    (job,) = lab.jobs()
    assert job.startswith(f"{lab.worktree} scripts/research/resolve_combined_member_set.py ")
    assert job.endswith(f"{lab.capture} stage=member_set")
    assert "member_set exit=0" in lab.status_text()


def test_another_heavy_job_refuses_the_resolver(lab: MemberSetLab) -> None:
    assert lab.launch(str(lab.worktree), str(lab.capture), STUB_HEAVY="1").returncode == 3
    assert "another heavy job is live" in lab.status_text() and not lab.jobs()


def test_a_dirty_worktree_or_a_missing_capture_refuses(lab: MemberSetLab) -> None:
    assert lab.launch(str(lab.worktree), str(lab.root / "none.json")).returncode == 3
    assert "no capture file" in lab.status_text()
    (lab.worktree / "f").write_text("changed")
    assert lab.launch(str(lab.worktree), str(lab.capture)).returncode == 3
    assert "uncommitted tracked changes" in lab.status_text() and not lab.jobs()

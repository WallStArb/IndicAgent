"""Todo 819 live defect: a waiting gated launcher carries the job command in its argv, so the standby probe's slot
file called it the heavy job and the launcher's own guard deferred on it forever. These tests run the REAL guard, the
REAL standby probe slot block and the REAL tools/proc.py in a lab repo whose registry holds one dummy fragment.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FRAG = "selfmatch_dummy_7q3z"


@pytest.fixture
def lab(tmp_path):
    for rel in (
        "scripts/ops/gated_launch.sh",
        "scripts/ops/timer_defer_if_heavy.sh",
        "scripts/ops/guarded_run_common.sh",
        "tools/proc.py",
        "tools/run_resource.sh",
        "production/standby/standby_probe.sh",
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, tmp_path / rel)
    (tmp_path / "scripts/ops/heavy_jobs.txt").write_text(f"{FRAG}   # dummy\n")
    (tmp_path / "scripts/ops/db_contention.py").write_text("raise SystemExit(0)\n")
    (tmp_path / ".venv/bin").mkdir(parents=True)
    (tmp_path / ".venv/bin/python").symlink_to(sys.executable)
    (tmp_path / "txt").mkdir()
    (tmp_path / "logs").mkdir()
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/ssh").write_text("#!/bin/sh\nexit 1\n")
    (tmp_path / "bin/ssh").chmod(0o755)
    return tmp_path


def probe(lab):
    env = {
        **os.environ,
        "TEXTFILE_DIR": str(lab / "txt"),
        "PATH": f"{lab / 'bin'}:{os.environ['PATH']}",
    }
    subprocess.run(
        ["bash", str(lab / "production/standby/standby_probe.sh")],
        env=env,
        capture_output=True,
        timeout=120,
    )
    return (lab / "logs/heavy_slot.state").read_text()


def launcher(lab, log, *extra):
    cmd = f"import time; time.sleep(1)  # {FRAG}"
    env = {**os.environ, "GL_TEST": "1", "GL_NOW_HHMM": "1200", "GL_LOCK": str(lab / "heavy.lock")}
    return subprocess.Popen(
        ["bash", str(lab / "scripts/ops/gated_launch.sh"), "--name", "t", "--log", str(log), "--poll-s", "1",
         "--mem-floor-gib", "0", *extra, "--", "python3", "-c", cmd],
        env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
    )  # fmt: skip


def test_a_waiting_launcher_is_not_the_heavy_job_and_starts_its_job(lab):
    gate = lab / "release"
    log = lab / "l.log"
    p = launcher(lab, log, "--wait-file", str(gate), "--max-polls", "60")
    try:
        end = time.time() + 15
        while time.time() < end and not (log.exists() and "armed" in log.read_text()):
            time.sleep(0.1)
        slot = probe(lab)
        assert "busy=0" in slot, slot  # the old probe named the launcher's pid here
        gate.write_text("")
        p.communicate(timeout=60)
    finally:
        p.kill()
    assert p.returncode == 0, log.read_text()
    assert " exit=0 wall=" in log.read_text()


def test_a_foreign_matching_python_still_defers_the_launcher(lab):
    foreign = subprocess.Popen(["python3", "-c", f"import time; time.sleep(60)  # {FRAG}"])
    try:
        time.sleep(0.5)
        slot = probe(lab)
        assert "busy=1" in slot and str(foreign.pid) in slot
        p = launcher(lab, lab / "l.log", "--max-polls", "2")
        p.communicate(timeout=60)
        assert p.returncode == 4
        assert not (lab / "l.log.ran").exists()
        assert f"{foreign.pid}" in (lab / "l.log.defers").read_text()
    finally:
        foreign.kill()

"""tools/run_suite.sh: one suite at a time across worktrees, logged, pytest's exit code."""

import fcntl
import os
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]


def _start(tmp_path: Path, exit_code: int) -> subprocess.Popen:
    fake = tmp_path / "python"
    fake.write_text(f'#!/bin/sh\necho "$@" >"{tmp_path}/args"\nexit {exit_code}\n')
    fake.chmod(0o755)
    env = {**os.environ, "SUITE_DIR": str(tmp_path), "PYTHON": str(fake)}
    return subprocess.Popen(
        ["bash", "tools/run_suite.sh", "lane", "4", "-q"],
        cwd=REPO,
        env=env,
        stderr=subprocess.PIPE,
        text=True,
    )


def test_logs_the_run_and_exits_with_pytests_code(tmp_path):
    proc = _start(tmp_path, 3)
    proc.communicate(timeout=30)

    start, end = (tmp_path / "summary.log").read_text().splitlines()
    assert proc.returncode == 3
    assert start.startswith("lane start ") and start.endswith("(-n 4)") and " head=" in start
    assert end.startswith("lane suite exit=3 ")
    assert "tests/unit/ -n 4 -p no:cacheprovider -q" in (tmp_path / "args").read_text()


def test_waits_while_another_suite_holds_the_lock(tmp_path):
    (tmp_path / "suite.holder").write_text("other since then\n")
    with (tmp_path / "suite.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        proc = _start(tmp_path, 0)
        message = proc.stderr.readline()
        assert "waiting for the running suite (other since then)" in message
        assert proc.poll() is None and not (tmp_path / "args").exists()
    proc.communicate(timeout=30)

    assert proc.returncode == 0
    assert (tmp_path / "args").exists()

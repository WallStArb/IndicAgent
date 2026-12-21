"""scripts/ops/gated_launch.sh (todo 819): each gate, each refusal, the pin, the one-run rule and the frozen copy.

The clock, meminfo and the heavy guard are fakes passed through the launcher's GL_* test hooks.
"""

from __future__ import annotations

import hashlib
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ops" / "gated_launch.sh"


@pytest.fixture
def env(tmp_path):
    guard = tmp_path / "guard.sh"
    guard.write_text("#!/bin/bash\nexit ${FAKE_GUARD_RC:-0}\n")
    mem = tmp_path / "meminfo"
    mem.write_text(f"MemTotal: {64 * 1048576} kB\nMemAvailable: {32 * 1048576} kB\n")
    out = tmp_path / "out"
    return {
        "tmp": tmp_path,
        "log": tmp_path / "run.log",
        "out": out,
        "env": {
            **os.environ,
            "GL_REPO": str(tmp_path),
            "GL_GUARD": str(guard),
            "GL_MEMINFO": str(mem),
            "GL_NOW_HHMM": "1200",
            "GL_FROZEN_DIR": str(tmp_path / "frozen"),
        },
        "mem": mem,
    }


def run(e, *extra, cmd=("sh", "-c", "echo hi >> out"), max_polls="1", **env_over):
    args = [
        "bash",
        str(SCRIPT),
        "--name",
        "t",
        "--log",
        str(e["log"]),
        "--poll-s",
        "0",
        "--max-polls",
        max_polls,
        *extra,
        "--",
        *cmd,
    ]
    return subprocess.run(
        args, env={**e["env"], **env_over}, capture_output=True, text=True, timeout=60
    )


def test_all_gates_open_runs_the_command_once_with_a_result_line(env):
    r = run(env)
    assert r.returncode == 0, r.stderr
    assert env["out"].read_text() == "hi\n"
    assert " exit=0 wall=" in env["log"].read_text()


def test_the_commands_exit_code_is_the_launchers(env):
    assert run(env, cmd=("sh", "-c", "exit 7")).returncode == 7
    assert " exit=7 " in env["log"].read_text()


def test_a_second_arming_of_the_same_log_refuses(env):
    assert run(env).returncode == 0
    r = run(env)
    assert r.returncode == 5
    assert env["out"].read_text() == "hi\n"


def test_waits_for_the_file_then_the_log_line(env):
    gate = env["tmp"] / "release"
    r = run(env, "--wait-file", str(gate))
    assert r.returncode == 4 and not env["out"].exists()
    gate.write_text("")
    src = env["tmp"] / "src.log"
    src.write_text("nothing yet\n")
    env["log"].unlink()
    r = run(env, "--wait-file", str(gate), "--wait-log", str(src), "done exit=0")
    assert r.returncode == 4 and not env["out"].exists()
    src.write_text("run done exit=0\n")
    env["log"].unlink()
    assert run(env, "--wait-file", str(gate), "--wait-log", str(src), "done exit=0").returncode == 0


@pytest.mark.parametrize("hhmm", ["0100", "0300", "0459"])
def test_closed_window_waits(env, hhmm):
    r = run(env, GL_NOW_HHMM=hhmm)
    assert r.returncode == 4 and not env["out"].exists()
    assert "launch window closed" in env["log"].read_text()


@pytest.mark.parametrize("hhmm", ["0059", "0500", "2359"])
def test_open_window_edges_run(env, hhmm):
    assert run(env, GL_NOW_HHMM=hhmm).returncode == 0


def test_low_memory_waits(env):
    env["mem"].write_text("MemAvailable: 1048576 kB\n")
    r = run(env)
    assert r.returncode == 4 and not env["out"].exists()
    assert "under the 12 GiB floor" in env["log"].read_text()


def test_guard_defer_waits_and_a_bad_guard_exit_refuses(env):
    r = run(env, FAKE_GUARD_RC="1")
    assert r.returncode == 4 and not env["out"].exists()
    r = run(env, FAKE_GUARD_RC="255")
    assert r.returncode == 2 and "heavy guard exit 255" in r.stderr
    assert not env["out"].exists()


@pytest.mark.parametrize(
    "over",
    [{"GL_NOW_HHMM": "noon"}, {"GL_MEMINFO": "/nonexistent"}, {"GL_GUARD": "/nonexistent"}],
)
def test_a_gate_that_cannot_be_judged_refuses(env, over):
    r = run(env, **over)
    assert r.returncode == 2 and not env["out"].exists()
    assert "REFUSE" in env["log"].read_text() or "refused" in r.stderr


def test_malformed_meminfo_refuses(env):
    env["mem"].write_text("MemAvailable: lots kB\n")
    assert run(env).returncode == 2


def test_pin_match_runs_and_mismatch_stops(env):
    f = env["tmp"] / "job.py"
    f.write_text("print(1)\n")
    sha = hashlib.sha256(f.read_bytes()).hexdigest()
    assert run(env, "--pin", f"job.py={sha}").returncode == 0
    env["log"].unlink()
    (env["tmp"] / "run.log.ran").unlink()
    env["out"].unlink()
    f.write_text("print(2)\n")
    r = run(env, "--pin", f"job.py={sha}")
    assert r.returncode == 3 and not env["out"].exists()
    r = run(env, "--pin", f"missing.py={sha}")
    assert r.returncode == 3


@pytest.mark.parametrize("extra", [["--bogus"], ["--mem-floor-gib", "x"], ["--window-start", "9"]])
def test_bad_options_refuse(env, extra):
    assert run(env, *extra).returncode == 2


def test_arms_from_a_frozen_copy(env):
    run(env)
    copies = list((env["tmp"] / "frozen").glob("gated_launch-*.sh"))
    assert len(copies) == 1
    assert copies[0].read_bytes() == SCRIPT.read_bytes()
    assert f"frozen={copies[0]}" in env["log"].read_text()

"""scripts/ops/gated_launch.sh (todo 819): each gate, each refusal, the pin, the one-run rule and the frozen copy.

The clock, meminfo and the heavy guard are fakes passed through the launcher's GL_* test hooks.
"""

from __future__ import annotations

import fcntl
import hashlib
import os
import signal
import subprocess
import threading
import time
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
            "GL_TEST": "1",
            "GL_HEAVY_RE": ".*",
            "GL_LOCK": str(tmp_path / "heavy.lock"),
        },
        "mem": mem,
    }


def run(
    e,
    *extra,
    cmd=("sh", "-c", "echo hi >> out"),
    max_polls="1",
    poll="0",
    log=None,
    reg=True,
    **env_over,
):
    args = [
        "bash",
        str(SCRIPT),
        "--name",
        "t",
        "--log",
        str(log or e["log"]),
        "--poll-s",
        poll,
        "--max-polls",
        max_polls,
        *(["--not-registered"] if reg else []),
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
    # a line already in the source log at arm time is stale and never satisfies the gate
    src.write_text("old run done exit=0\n")
    env["log"].unlink()
    r = run(env, "--wait-file", str(gate), "--wait-log", str(src), "done exit=0")
    assert r.returncode == 4 and not env["out"].exists()
    env["log"].unlink()
    threading.Timer(0.6, lambda: src.open("a").write("new run done exit=0\n")).start()
    r = run(
        env,
        "--wait-file",
        str(gate),
        "--wait-log",
        str(src),
        "done exit=0",
        poll="1",
        max_polls="20",
    )
    assert r.returncode == 0 and env["out"].read_text() == "hi\n"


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


OPTS_WITH_VALUES = [
    "--name",
    "--log",
    "--wait-file",
    "--wait-log",
    "--pin",
    "--mem-floor-gib",
    "--window-start",
    "--window-end",
    "--poll-s",
    "--max-polls",
]


@pytest.mark.parametrize("opt", OPTS_WITH_VALUES)
def test_a_valued_option_with_no_value_refuses_loudly(env, opt):
    # the old script spun at 100 percent of a core with no output (shift 2 failing); timeout 20 is the loud-failure bound
    r = subprocess.run(
        ["bash", str(SCRIPT), "--name", "t", "--log", str(env["log"]), opt],
        env=env["env"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert r.returncode == 2 and "usage:" in r.stderr


def test_wait_log_with_one_value_refuses(env):
    r = subprocess.run(
        ["bash", str(SCRIPT), "--name", "t", "--log", str(env["log"]), "--wait-log", "f"],
        env=env["env"],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert r.returncode == 2


def _spawn(e, log, cmd):
    args = [
        "bash",
        str(SCRIPT),
        "--name",
        "t",
        "--log",
        str(log),
        "--poll-s",
        "0",
        "--max-polls",
        "1",
        "--not-registered",
        "--",
        *cmd,
    ]
    return subprocess.Popen(
        args, env=e["env"], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True
    )


def _wait_for(path, text, secs=15):
    end = time.time() + secs
    while time.time() < end:
        if path.exists() and text in path.read_text():
            return
        time.sleep(0.05)
    raise AssertionError(f"{text!r} never appeared in {path}")


def test_two_launchers_with_different_logs_cannot_both_start(env):
    p1 = _spawn(env, env["tmp"] / "a.log", ("sh", "-c", "echo a >> jobs; sleep 4"))
    try:
        _wait_for(env["tmp"] / "a.log", "start:")
        p2 = _spawn(env, env["tmp"] / "b.log", ("sh", "-c", "echo b >> jobs"))
        p2.communicate(timeout=20)
        assert p2.returncode == 5
        assert (env["tmp"] / "jobs").read_text() == "a\n"
    finally:
        p1.communicate(timeout=30)


def test_the_slot_lock_is_released_when_the_guard_defers(env):
    assert run(env, FAKE_GUARD_RC="1").returncode == 4
    assert run(env, log=env["tmp"] / "other.log").returncode == 0


def test_a_python_command_must_match_the_registry_regex(env):
    r = run(env, cmd=("python3", "-c", "pass"), reg=False, GL_HEAVY_RE="python.*(run_spec)")
    assert r.returncode == 2 and "heavy_jobs.txt" in r.stderr
    r = run(
        env, cmd=("python3", "-c", "print('run_spec')"), reg=False, GL_HEAVY_RE="python.*(run_spec)"
    )
    assert r.returncode == 0


def test_a_wrapper_needs_a_registered_fragment_and_a_decoy_does_not_pass(env):
    jobs = env["tmp"] / "heavy_jobs.txt"
    jobs.write_text("# reasons\nrun_spec   # a counted run\n")
    over = {"GL_HEAVY_JOBS": str(jobs), "GL_HEAVY_RE": "python.*(run_spec)"}
    assert run(env, reg=False, **over).returncode == 2
    r = run(env, cmd=("echo", "python", "run_spec"), reg=False, **over)
    assert r.returncode == 2 and not env["out"].exists()
    assert run(env, "--registered-as", "bogus", reg=False, **over).returncode == 2
    r = run(env, "--registered-as", "run_spec", reg=False, **over)
    assert r.returncode == 0 and "registered_as=run_spec" in env["log"].read_text()
    env["log"].unlink()
    (env["tmp"] / "run.log.ran").unlink()
    assert run(env, "--not-registered", reg=False, **over).returncode == 0


def test_a_killed_launcher_logs_it_clears_ran_and_leaves_the_job_holding_the_slot(env):
    p = _spawn(env, env["log"], ("sh", "-c", "echo $$ > jobpid; sleep 20"))
    pid = None
    try:
        _wait_for(env["log"], "start:")
        _wait_for(env["tmp"] / "jobpid", "")
        time.sleep(0.2)
        pid = int((env["tmp"] / "jobpid").read_text())
        p.send_signal(signal.SIGTERM)
        p.communicate(timeout=20)
        assert p.returncode == 143
        text = env["log"].read_text()
        assert "exit=143 launcher killed by TERM, job pid" in text and "still running" in text
        assert not (env["tmp"] / "run.log.ran").exists()
        os.kill(pid, 0)  # the job survived
        r = run(env)  # re-arming is blocked by the slot lock the job still holds
        assert r.returncode == 5
    finally:
        if pid:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass


def test_test_hooks_are_refused_outside_tests(env):
    e = {k: v for k, v in env["env"].items() if k != "GL_TEST"}
    r = subprocess.run(
        ["bash", str(SCRIPT), "--name", "t", "--log", str(env["log"]), "--", "true"],
        env=e,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert r.returncode == 2 and "test hooks" in r.stderr and not env["out"].exists()


def test_armed_line_lists_the_hooks_in_use(env):
    run(env)
    assert "test_hooks=" in env["log"].read_text() and "GL_GUARD" in env["log"].read_text()


def test_a_pin_typo_is_found_at_arm_time_not_after_the_wait(env):
    gate = env["tmp"] / "never"
    (env["tmp"] / "job.py").write_text("x\n")
    r = run(env, "--wait-file", str(gate), "--pin", "job.py=" + "0" * 64)
    assert r.returncode == 3
    assert "armed" not in env["log"].read_text()


def test_a_wrapped_window_refuses(env):
    r = run(env, "--window-start", "2200", "--window-end", "0600")
    assert r.returncode == 2 and not env["out"].exists()


def test_slot_lock_is_shared_by_every_worktree_of_a_repo(env, tmp_path):
    repo = tmp_path / "scratch"
    repo.mkdir()
    g = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@t",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@t",
    }
    for cmd in (["git", "init", "-q"], ["git", "commit", "-q", "--allow-empty", "-m", "x"]):
        subprocess.run(cmd, cwd=repo, env=g, check=True)
    trees = []
    for n in ("wt1", "wt2"):
        wt = tmp_path / n
        subprocess.run(
            ["git", "worktree", "add", "-q", "--detach", str(wt)], cwd=repo, env=g, check=True
        )
        (wt / "scripts" / "ops").mkdir(parents=True)
        (wt / "scripts" / "ops" / "gated_launch.sh").write_bytes(SCRIPT.read_bytes())
        trees.append(wt)
    e = {k: v for k, v in env["env"].items() if k not in ("GL_LOCK", "GL_REPO", "GL_FROZEN_DIR")}

    def spawn(wt, log, cmd):
        a = [
            "bash",
            str(wt / "scripts/ops/gated_launch.sh"),
            "--name",
            "t",
            "--log",
            str(log),
            "--poll-s",
            "0",
            "--max-polls",
            "1",
            "--not-registered",
            "--",
            *cmd,
        ]
        return subprocess.Popen(a, env=e, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)

    p1 = spawn(trees[0], tmp_path / "a.log", ("sh", "-c", f"echo a >> {tmp_path}/jobs; sleep 4"))
    try:
        _wait_for(tmp_path / "a.log", "start:")
        p2 = spawn(trees[1], tmp_path / "b.log", ("sh", "-c", f"echo b >> {tmp_path}/jobs"))
        p2.communicate(timeout=20)
        assert p2.returncode == 5
        assert (tmp_path / "jobs").read_text() == "a\n"
    finally:
        p1.communicate(timeout=30)


def test_the_jobs_own_result_is_logged_after_the_launcher_is_killed(env):
    p = _spawn(env, env["log"], ("sh", "-c", "sleep 4; exit 9"))
    _wait_for(env["log"], "start:")
    time.sleep(1.5)
    p.send_signal(signal.SIGTERM)
    p.communicate(timeout=20)
    assert p.returncode == 143
    _wait_for(env["log"], " exit=9 wall=", secs=15)


def _hold(path):
    f = open(path, "w")
    fcntl.flock(f, fcntl.LOCK_EX)
    return f


def test_a_busy_check_lock_is_waited_for_a_bounded_time(env):
    check = str(env["tmp"] / "heavy.lock") + ".check"
    f = _hold(check)
    threading.Timer(1.0, f.close).start()
    r = run(env, GL_LOCK_WAIT_S="15")
    assert r.returncode == 0 and "waiting up to 15s" in env["log"].read_text()
    f = _hold(check)
    try:
        env["log"].unlink()
        (env["tmp"] / "run.log.ran").unlink()
        r = run(env, GL_LOCK_WAIT_S="1")
        assert r.returncode == 5 and "stayed held" in r.stderr
    finally:
        f.close()


def test_a_lock_held_by_a_running_job_refuses_at_once(env):
    f = _hold(str(env["tmp"] / "heavy.lock"))
    try:
        t = time.time()
        r = run(env, GL_LOCK_WAIT_S="30")
        assert r.returncode == 5 and time.time() - t < 10 and not env["out"].exists()
    finally:
        f.close()


def test_a_group_interrupt_kills_the_launcher_not_the_job(env):
    # the job sleeps 3 s and exits 0; it runs in its own session, so killpg of the launcher's group cannot reach it
    args = [
        "bash",
        str(SCRIPT),
        "--name",
        "t",
        "--log",
        str(env["log"]),
        "--poll-s",
        "0",
        "--max-polls",
        "1",
        "--not-registered",
        "--",
        "sh",
        "-c",
        "sleep 3; exit 0",
    ]
    p = subprocess.Popen(
        args,
        env=env["env"],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    _wait_for(env["log"], "start:")
    time.sleep(0.3)
    os.killpg(p.pid, signal.SIGINT)
    p.communicate(timeout=20)
    _wait_for(env["log"], " exit=0 wall=", secs=15)
    assert "launcher killed by INT" in env["log"].read_text()


def test_a_truncated_wait_log_still_matches(env):
    src = env["tmp"] / "src.log"
    src.write_text("x" * 200 + "\n")
    threading.Timer(0.6, lambda: src.write_text("new run done exit=0\n")).start()
    r = run(env, "--wait-log", str(src), "done exit=0", poll="1", max_polls="20")
    assert r.returncode == 0

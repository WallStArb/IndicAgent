"""tools/proc.py: matching by command line never matches the caller's own process tree."""

from __future__ import annotations

import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from tools import proc  # noqa: E402


def _p(pid, ppid, cmd, pgid=None):
    return proc.Proc(pid, ppid, pgid or pid, 0, cmd)


# 1 init -> 10 bash -c "tools/proc.py find job" -> 11 (the tool) -> 12 (its child)
#        -> 20 python job.py (the target) -> 21 job worker
TREE = {
    1: _p(1, 0, "/sbin/init"),
    10: _p(10, 1, "bash -c python tools/proc.py find job"),
    11: _p(11, 10, "python tools/proc.py find job", pgid=10),
    12: _p(12, 11, "sh -c job helper", pgid=10),
    20: _p(20, 1, "python job.py"),
    21: _p(21, 20, "python job.py --worker", pgid=20),
}


def test_own_tree_is_self_ancestors_and_descendants():
    assert proc.own_tree(TREE, 11) == {1, 10, 11, 12}


def test_matches_skip_the_invoking_shell_that_holds_the_pattern():
    assert [p.pid for p in proc.matches(TREE, "job", 11)] == [20, 21]


def test_read_parses_stat_with_spaces_and_parentheses_in_the_name(tmp_path):
    d = tmp_path / "42"
    d.mkdir()
    (d / "cmdline").write_bytes(b"python\0-m\0x (y)\0")
    (d / "stat").write_text(
        "42 (we ird) name)) S 7 9 9 0 -1 0 0 0 0 0 0 0 0 0 20 0 1 0 12345 0 0\n"
    )
    assert proc._read(d) == proc.Proc(42, 7, 9, 12345, "python -m x (y)")
    k = tmp_path / "43"
    k.mkdir()
    (k / "cmdline").write_bytes(b"")
    (k / "stat").write_text("43 (kthreadd) S 2 0 0\n")
    assert proc._read(k) is None


def test_kill_signals_matches_and_never_the_own_group(monkeypatch, capsys):
    tree = {**TREE, 22: _p(22, 1, "python job.py --other", pgid=10)}
    monkeypatch.setattr(proc, "snapshot", lambda: tree)
    monkeypatch.setattr(proc.os, "getpid", lambda: 11)
    sent = []
    monkeypatch.setattr(proc.os, "kill", lambda pid, sig: sent.append(("pid", pid)))
    monkeypatch.setattr(proc.os, "killpg", lambda pgid, sig: sent.append(("group", pgid)))
    assert proc.main(["kill", "job"]) == 0
    assert sent == [("pid", 20), ("pid", 21), ("pid", 22)]
    sent.clear()
    assert proc.main(["kill", "job", "--group"]) == 0
    assert sent == [("group", 20)]
    assert "skipped a process group" in capsys.readouterr().err


def test_no_match_exits_1_and_bad_input_exits_2(monkeypatch):
    monkeypatch.setattr(proc, "snapshot", lambda: TREE)
    monkeypatch.setattr(proc.os, "getpid", lambda: 11)
    assert proc.main(["find", "nothing-like-this"]) == 1
    assert proc.main(["find", "("]) == 2
    assert proc.main(["kill", "job", "--signal", "NOPE"]) == 2


def test_real_processes_the_caller_is_excluded_and_the_target_found():
    marker = f"proc-test-{uuid.uuid4().hex}"
    target = subprocess.Popen([sys.executable, "-c", f"import time; time.sleep(60)  # {marker}"])
    try:
        tool = [sys.executable, str(ROOT / "tools/proc.py")]
        found = subprocess.run([*tool, "find", marker], capture_output=True, text=True)
        assert found.returncode == 0, found
        assert [line.split("\t")[0] for line in found.stdout.splitlines()] == [str(target.pid)]
        killed = subprocess.run([*tool, "kill", marker], capture_output=True, text=True)
        assert killed.returncode == 0, killed
        assert target.wait(timeout=10) != 0
        assert subprocess.run([*tool, "find", marker], capture_output=True).returncode == 1
    finally:
        target.kill()


def test_matches_skip_another_probe_that_holds_the_same_pattern():
    tree = {
        **TREE,
        30: _p(30, 1, "/venv/bin/python /repo/tools/proc.py find job.*x"),
        31: _p(31, 1, "python job_probe_not_proc.py"),
    }
    assert [p.pid for p in proc.matches(tree, "job", 11)] == [20, 21, 31]


def test_launchers_match_by_default_and_are_skipped_on_request():
    tree = {
        **TREE,
        40: _p(40, 1, "bash /repo/scripts/ops/gated_launch.sh --name t -- python job.py", pgid=40),
        41: _p(
            41,
            1,
            "bash /repo/logs/frozen/gated_launch-ab12-7.sh --name t -- python job.py",
            pgid=41,
        ),
        42: _p(42, 40, "python job.py --run", pgid=42),
    }
    assert [p.pid for p in proc.matches(tree, "job", 11)] == [20, 21, 40, 41, 42]
    assert [p.pid for p in proc.matches(tree, "job", 11, skip_launchers=True)] == [20, 21, 42]


def test_cli_skip_launchers_option(monkeypatch, capsys):
    tree = {**TREE, 40: _p(40, 1, "bash scripts/ops/gated_launch.sh -- python job.py", pgid=40)}
    monkeypatch.setattr(proc, "snapshot", lambda: tree)
    monkeypatch.setattr(proc.os, "getpid", lambda: 11)
    monkeypatch.setattr(proc, "_elapsed", lambda p: 0)
    assert proc.main(["find", "gated_launch"]) == 0
    assert proc.main(["find", "gated_launch", "--skip-launchers"]) == 1
    assert proc.main(["kill", "gated_launch", "--skip-launchers"]) == 1

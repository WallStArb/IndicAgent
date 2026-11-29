"""The run-exit watcher in `guarded_run_common.sh` (todo 704): every guarded job appends one JSON line to
`logs/harness/run_exits.jsonl`, and a job that exits 0 without its declared `--report` fails loudly.

The watcher records and never gates: a failed write (an unwritable directory, no python3, jq or git, errexit in the
caller) keeps the job's own exit code. Every test points GUARDED_RUN_EXITS at a private file, so the primary
checkout's log is never written."""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from pathlib import Path

import pytest

from tests.unit.test_guarded_run_launch_paths import RUN_ID, _git
from tests.unit.test_ic_sweep_launch import Sweep

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "ops" / "guarded_run_common.sh"
REPORT_MISSING_RC = 73


class Exits:
    """The common file sourced with a fake hwmon tree, a private status file and a private exits file."""

    def __init__(self, root: Path) -> None:
        self.root = root
        for index in (0, 1):
            sensor = root / "hw" / f"hwmon{index}"
            sensor.mkdir(parents=True)
            (sensor / "name").write_text("spd5118\n")
            (sensor / "temp1_input").write_text("40000\n")
        self.exits = root / "harness" / "run_exits.jsonl"
        self.job_dir = root / "job"
        self.job_dir.mkdir()
        self.env = {
            "GUARDED_RUN_DIR": str(root),
            "GUARDED_RUN_EXITS": str(self.exits),
            "DIMM_HWMON_ROOT": str(root / "hw"),
            "PATH": "/usr/bin:/bin",
        }

    def command(self, body: str, options: str = "") -> list[str]:
        preamble = (
            f'{options}source "{SCRIPT}"; STATUS="{self.root}/status"; TEMPLOG="{self.root}/temp.log"; '
            'POLL_S=0.2; KILL_GRACE_S=1; : >> "$STATUS"; GUARDED_STAGE=stage_x; GUARDED_RUN_ID=r1; '
            f'cd "{self.job_dir}"; '
        )
        return ["bash", "-c", preamble + body]

    def run(self, body: str, options: str = "", **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            self.command(body, options),
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def guarded(self, job: str, options: str = "", **env: str) -> int:
        """run_guarded on the job command line (errexit-safe call); returns its exit code."""
        body = f'rc=0; run_guarded "{self.root}/out" {job} || rc=$?; echo "rc=$rc"'
        result = self.run(body, options, **env)
        (line,) = [x for x in result.stdout.splitlines() if x.startswith("rc=")]
        return int(line[3:])

    def records(self) -> list[dict[str, object]]:
        return [json.loads(x) for x in self.exits.read_text().splitlines()]

    def status(self) -> str:
        return (self.root / "status").read_text()


@pytest.fixture
def lab(tmp_path: Path) -> Exits:
    return Exits(tmp_path)


def test_a_job_that_writes_its_report_records_it_and_exits_0(lab: Exits) -> None:
    rc = lab.guarded("bash -c 'sleep 0.3; echo {} > \"$2\"' _ --report r.json")
    assert rc == 0
    (record,) = lab.records()
    assert record["stage"] == "stage_x" and record["run_id"] == "r1" and record["end"] == "exited"
    assert record["job_exit_code"] == 0 and record["exit_code"] == 0
    assert record["report"] == str(
        lab.job_dir / "r.json"
    )  # relative to the job's working directory
    assert record["report_exists"] is True and record["report_ok"] is True
    assert str(record["started_at"]).endswith("Z") and str(record["ended_at"]).endswith("Z")
    assert record["output"] == str(lab.root / "out")
    assert "ERROR" not in lab.status() and "WARN" not in lab.status()


def test_a_job_that_exits_0_without_its_report_fails_loudly(lab: Exits) -> None:
    assert lab.guarded("bash -c 'sleep 0.3' _ --report r.json") == REPORT_MISSING_RC
    (record,) = lab.records()
    assert record["job_exit_code"] == 0 and record["exit_code"] == REPORT_MISSING_RC
    assert record["report_exists"] is False and record["report_ok"] is False
    assert "ERROR stage stage_x exited 0 but its declared report" in lab.status()


def test_an_empty_report_fails_loudly(lab: Exits) -> None:
    report = lab.root / "empty.json"
    assert (
        lab.guarded(f"bash -c ': > \"${{1#--report=}}\"' _ --report={report}") == REPORT_MISSING_RC
    )
    (record,) = lab.records()
    assert record["report"] == str(report)
    assert record["report_exists"] is True and record["report_ok"] is False


def test_a_failed_job_keeps_its_code_and_is_not_judged_on_its_report(lab: Exits) -> None:
    assert lab.guarded("bash -c 'exit 3' _ --report r.json") == 3
    (record,) = lab.records()
    assert record["job_exit_code"] == 3 and record["exit_code"] == 3
    assert "ERROR" not in lab.status()


@pytest.mark.parametrize("code", [0, 5])
def test_a_job_without_a_report_records_null_and_its_own_code(lab: Exits, code: int) -> None:
    assert lab.guarded(f"bash -c 'exit {code}'") == code
    (record,) = lab.records()
    assert record["report"] is None and record["report_exists"] is None
    assert record["exit_code"] == code


def test_the_last_report_argument_wins(lab: Exits) -> None:
    lab.guarded("bash -c 'echo x > b' _ --report=a --report b")
    assert lab.records()[0]["report"] == str(lab.job_dir / "b")


@pytest.mark.parametrize("code", [0, 3])
def test_an_unwritable_harness_dir_keeps_the_jobs_code(lab: Exits, code: int) -> None:
    locked = lab.root / "locked"
    locked.mkdir(mode=0o500)
    exits = str(locked / "harness" / "run_exits.jsonl")
    assert lab.guarded(f"bash -c 'exit {code}'", GUARDED_RUN_EXITS=exits) == code
    assert "WARN run-exit line not written for stage stage_x" in lab.status()


def test_errexit_nounset_pipefail_no_python_jq_or_git_and_an_unwritable_dir(lab: Exits) -> None:
    """Lead constraint 2026-11-29: the watcher never aborts the launch or changes a code under strict options."""
    bin_dir = lab.root / "bin"
    bin_dir.mkdir()
    for tool in (
        "bash setsid ps tr sleep date wc cat grep sort tail awk sed mkdir dirname basename env"
    ).split():
        found = shutil.which(tool, path="/usr/bin:/bin")
        assert found, tool
        (bin_dir / tool).symlink_to(found)
    locked = lab.root / "locked"
    locked.mkdir(mode=0o500)
    env = {"PATH": str(bin_dir), "GUARDED_RUN_EXITS": str(locked / "h" / "run_exits.jsonl")}
    for code, report in ((7, "--report r.json"), (0, ""), (0, "--report gone.json")):
        result = lab.run(
            f'rc=0; run_guarded "{lab.root}/out" bash -c "exit {code}" _ {report} || rc=$?; echo "rc=$rc"',
            options="set -euo pipefail; ",
            **env,
        )
        expected = REPORT_MISSING_RC if report.endswith("gone.json") else code
        assert f"rc={expected}" in result.stdout, (result.stdout, result.stderr)
    for absent in ("python3", "jq", "git"):
        assert not (bin_dir / absent).exists()
    assert lab.status().count("WARN run-exit line not written") == 3


@pytest.mark.parametrize("options", ["", "set -euo pipefail; "])
def test_a_watchdog_kill_records_143(lab: Exits, options: str) -> None:
    (lab.root / "hw" / "hwmon0" / "temp1_input").write_text("101000\n")
    assert lab.guarded("bash -c 'sleep 31.704' _ --report r.json", options) == 143
    (record,) = lab.records()
    assert record["end"] == "watchdog_kill" and record["exit_code"] == 143


def test_a_signalled_launcher_records_143(lab: Exits) -> None:
    process = subprocess.Popen(
        lab.command(f'run_guarded "{lab.root}/out" sleep 31.705'),
        env=lab.env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    temp_log = lab.root / "temp.log"
    for _ in range(200):  # the trap is armed before the first poll writes the temperature log
        if temp_log.exists() and temp_log.stat().st_size:
            break
        time.sleep(0.05)
    else:
        process.kill()
        pytest.fail("run_guarded never reached its first watchdog poll")
    process.send_signal(signal.SIGTERM)
    process.communicate(timeout=30)
    assert process.returncode == 143
    (record,) = lab.records()
    assert record["end"] == "signalled" and record["exit_code"] == 143


def test_hostile_arguments_stay_valid_json(lab: Exits) -> None:
    name = 'a"b\\c\nd'
    body = (
        f'name=$\'a"b\\\\c\\nd\'; GUARDED_STAGE="$name"; '
        f'run_guarded "{lab.root}/out" bash -c "exit 0" _ --report "$name"; echo "rc=$?"'
    )
    result = lab.run(body)
    assert f"rc={REPORT_MISSING_RC}" in result.stdout
    (record,) = lab.records()
    assert record["stage"] == name and record["report"] == str(lab.job_dir / name)


def test_a_report_left_by_an_earlier_run_fails_loudly(lab: Exits) -> None:
    stale = lab.job_dir / "r.json"
    stale.write_text("{}")
    os.utime(stale, (time.time() - 3600, time.time() - 3600))
    assert lab.guarded("bash -c 'exit 0' _ --report r.json") == REPORT_MISSING_RC
    (record,) = lab.records()
    assert record["report_exists"] is True and record["report_ok"] is False


@pytest.mark.parametrize(("job", "expected"), [("exit 0", 0), ("exit 6", 6), ("true", None)])
def test_a_plain_call_under_errexit_records_the_line_and_keeps_the_code(
    lab: Exits, job: str, expected: int | None
) -> None:
    """errexit is live here (no `||` around the call), so any aborting line in run_guarded shows up."""
    report = "" if expected is None else "--report gone.json"
    code = REPORT_MISSING_RC if expected == 0 else (expected or 0)
    result = lab.run(
        f'run_guarded "{lab.root}/out" bash -c "{job}" _ {report}; echo after',
        options="set -euo pipefail; ",
    )
    assert result.returncode == code, result.stderr
    assert ("after" in result.stdout) is (code == 0)
    (record,) = lab.records()
    assert record["exit_code"] == code


def test_without_git_the_line_goes_under_this_checkout(tmp_path: Path) -> None:
    """No git on PATH and no GUARDED_RUN_EXITS: the line lands in the sourced checkout's logs, the code stands."""
    repo = tmp_path / "repo"
    (repo / "scripts" / "ops").mkdir(parents=True)
    (repo / "tools").mkdir()
    shutil.copy(SCRIPT, repo / "scripts" / "ops" / SCRIPT.name)
    shutil.copy(SCRIPT.parents[2] / "tools" / "run_resource.sh", repo / "tools")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for (
        tool
    ) in "bash setsid ps tr sleep date wc cat grep sort tail awk sed mkdir dirname basename stat env".split():
        (bin_dir / tool).symlink_to(shutil.which(tool, path="/usr/bin:/bin") or tool)
    lab = Exits(tmp_path)
    env = {k: v for k, v in lab.env.items() if k != "GUARDED_RUN_EXITS"}
    body = (
        f'set -euo pipefail; source "{repo}/scripts/ops/{SCRIPT.name}"; STATUS="{tmp_path}/status"; '
        f'TEMPLOG="{tmp_path}/temp.log"; POLL_S=0.2; : >> "$STATUS"; cd "{lab.job_dir}"; '
        f'run_guarded "{tmp_path}/out" bash -c "exit 0" _ --report gone.json'
    )
    result = subprocess.run(
        ["bash", "-c", body],
        env={**env, "PATH": str(bin_dir)},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == REPORT_MISSING_RC, result.stderr
    (line,) = (repo / "logs" / "harness" / "run_exits.jsonl").read_text().splitlines()
    assert json.loads(line)["exit_code"] == REPORT_MISSING_RC


def test_the_exits_file_lives_under_the_primary_checkout(tmp_path: Path) -> None:
    primary = tmp_path / "primary"
    primary.mkdir()
    _git(primary, "init", "-q", "-b", "main")
    _git(primary, "commit", "-q", "--allow-empty", "-m", "c")
    linked = tmp_path / "linked"
    _git(primary, "worktree", "add", "-q", "--detach", str(linked))
    env = {"PATH": "/usr/bin:/bin", "GUARDED_RUN_DIR": str(tmp_path / "scratch")}
    for repo in (primary, linked):
        result = subprocess.run(
            ["bash", "-c", f'source "{SCRIPT}"; REPO="{repo}"; run_exits_file'],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        assert result.stdout == f"{primary}/logs/harness/run_exits.jsonl"
    outside = tmp_path / "plain"
    outside.mkdir()
    result = subprocess.run(
        ["bash", "-c", f'source "{SCRIPT}"; REPO="{outside}"; run_exits_file'],
        env={**env, "GIT_CEILING_DIRECTORIES": str(tmp_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.stdout == f"{outside}/logs/harness/run_exits.jsonl"  # no git repo: this checkout


def test_a_check_writes_no_exit_line(tmp_path: Path) -> None:
    sweep = Sweep(tmp_path)
    sweep.launch("--check", "dry-run", str(sweep.worktree), RUN_ID)
    assert not (sweep.repo / "logs" / "harness").exists()
    assert not Path(sweep.env["GUARDED_RUN_EXITS"]).exists()


def test_a_full_disk_under_errexit_keeps_a_healthy_launch_going(lab: Exits) -> None:
    """Review 2026-11-29: with STATUS and the exits file both on a full disk (/dev/full, ENOSPC), a failing
    log line never aborts an errexit caller that calls run_guarded bare (outside any || list)."""
    body = (
        f'STATUS=/dev/full; run_guarded "{lab.root}/out" bash -c "sleep 0.6; exit 0"; echo after=$?'
    )
    result = lab.run(body, options="set -euo pipefail; ", GUARDED_RUN_EXITS="/dev/full")
    assert "after=0" in result.stdout, (result.stdout, result.stderr)


def test_a_full_disk_still_returns_the_missing_report_code(lab: Exits) -> None:
    """A bare call under errexit, a job that exits 0 before the first watchdog poll and no report: 73, not 1."""
    body = f'STATUS=/dev/full; run_guarded "{lab.root}/out" bash -c "exit 0" _ --report gone.json; echo after'
    result = lab.run(body, options="set -euo pipefail; ", GUARDED_RUN_EXITS="/dev/full")
    assert result.returncode == REPORT_MISSING_RC and "after" not in result.stdout, (
        result.stdout,
        result.stderr,
    )


@pytest.mark.parametrize("raw", ["\\xff", "x\\xc3\\tz", "caf\\xc3\\xa9"])
def test_non_utf8_bytes_stay_a_valid_utf8_json_line(lab: Exits, raw: str) -> None:
    """Review 2026-11-29: a byte at or above 0x80 is escaped, so every line decodes as UTF-8 JSON."""
    lab.run(f"GUARDED_STAGE=$'{raw}'; run_guarded \"{lab.root}/out\" bash -c 'exit 0'; echo rc=$?")
    (line,) = lab.exits.read_bytes().splitlines()
    record = json.loads(line.decode("utf-8"))
    assert record["exit_code"] == 0 and isinstance(record["stage"], str)

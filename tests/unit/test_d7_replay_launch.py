"""The guarded D7 replay launcher (scripts/ops/d7_replay_launch.sh, todo 702): the pure judges, then the launch
paths against stub psql, systemctl and python in the private repo copy the guarded-run tests build.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_guarded_run_launch_paths import SCRIPTS, Lab, _commit, _git

SCRIPT = SCRIPTS / "d7_replay_launch.sh"
OPEN_RUN = "0e020c5a-1111-4222-8333-444455556666"

_PSQL = """#!/bin/sh
[ -n "${PGPASSWORD:-}" ] || { echo "psql: no password supplied" >&2; exit 2; }
case "$*" in
  *string_agg*) [ -z "${OPEN_RUNS_FAIL:-}" ] || exit 1; echo "${OPEN_RUNS-}"; exit 0;;
  *mem_floor_gib.ic_sweep*) echo "${FLOOR_NOW-24}"; exit 0;;
esac
exec "$BASE_STUBS/psql" "$@"
"""
_PYTHON = """#!/bin/sh
case "$*" in
  *ops_d7_refactor_equivalence*) echo "$PWD $*" >> "$STUB_LOG"; sleep 0.3
    want=""; for a in "$@"; do
      [ -z "$want" ] || [ -n "${STUB_NO_REPORT:-}" ] || echo '{}' > "$a"; want=""; [ "$a" != --report ] || want=1
    done
    exit "${JOB_RC:-0}";;
esac
exec "$BASE_STUBS/python" "$@"
"""


def _bash(body: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", "-c", f'source "{SCRIPT}"; {body}'],
        env={"GUARDED_RUN_DIR": "/nonexistent", "PATH": "/usr/bin:/bin"},
        capture_output=True,
        text=True,
        check=False,
    )


def _q(*args: str) -> str:
    return " ".join(f"'{a}'" for a in args)


def test_launcher_parses() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


@pytest.mark.parametrize(("mode", "exists"), [("run", "no"), ("resume", "yes")])
def test_a_new_run_needs_a_free_label_and_a_resume_an_existing_one(mode: str, exists: str) -> None:
    assert _bash(f"replay_args_judge {_q(mode, 'full-1', exists)}").returncode == 0


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("run", "full-1", "yes"), "never overwritten"),
        (("resume", "full-1", "no"), "nothing to resume"),
        (("stop", "full-1", "no"), "is not run or resume"),
        (("run", "../x", "no"), "not 1 to 64"),
        (("run", "", "no"), "not 1 to 64"),
    ],
)
def test_each_args_refusal_names_its_reason(args: tuple[str, ...], message: str) -> None:
    result = _bash(f"replay_args_judge {_q(*args)}")
    assert result.returncode == 1 and message in result.stdout


def test_an_open_corpus_run_holds_the_slot_unless_it_is_named_abandoned() -> None:
    assert _bash("replay_slot_judge '' ''").returncode == 0
    refused = _bash(f"replay_slot_judge {_q(OPEN_RUN, '')}")
    assert refused.returncode == 1 and OPEN_RUN in refused.stdout and "heavy slot" in refused.stdout
    assert _bash(f"replay_slot_judge {_q(OPEN_RUN, OPEN_RUN)}").returncode == 0
    assert (
        _bash(f"replay_slot_judge {_q(OPEN_RUN + ' b', OPEN_RUN)}").returncode == 1
    )  # b is not named


def test_a_dirty_or_unpublished_worktree_is_refused() -> None:
    assert _bash(f"replay_worktree_judge {_q('/tmp', '', 'yes')}").returncode == 0
    assert "uncommitted" in _bash(f"replay_worktree_judge {_q('/tmp', ' M x.py', 'yes')}").stdout
    assert (
        "ancestor of origin/main" in _bash(f"replay_worktree_judge {_q('/tmp', '', 'no')}").stdout
    )
    assert "no worktree" in _bash(f"replay_worktree_judge {_q('/nonexistent', '', 'yes')}").stdout


class Replay(Lab):
    """The guarded-run lab plus the replay launcher, its stubs and a published worktree."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        shutil.copy(SCRIPT, self.repo / "scripts" / "ops" / SCRIPT.name)
        base = tmp_path / "base_bin"
        base.mkdir()
        shutil.move(self.stubs / "psql", base / "psql")
        (self.stubs / "psql").write_text(_PSQL)
        (self.stubs / "psql").chmod(0o755)
        python = self.repo / ".venv" / "bin" / "python"
        shutil.move(python, base / "python")
        python.write_text(_PYTHON)
        python.chmod(0o755)
        self.env["BASE_STUBS"] = str(base)
        (tmp_path / "meminfo").write_text("MemAvailable:   31457280 kB\n")  # 30 GiB
        self.worktree = tmp_path / "wt-replay"
        _commit(self.worktree)
        _git(self.worktree, "update-ref", "refs/remotes/origin/main", "HEAD")
        self.out = self.repo / "logs" / "d7_replay"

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
        return [c for c in self.calls() if "ops_d7_refactor_equivalence" in c]


@pytest.fixture
def replay(tmp_path: Path) -> Replay:
    return Replay(tmp_path)


def test_a_run_replays_in_the_worktree_writes_its_report_and_never_touches_the_timers(
    replay: Replay,
) -> None:
    result = replay.launch("run", str(replay.worktree), "full-1", "--runs", "5", "--reports", "all")
    assert result.returncode == 0, replay.status_text()
    (job,) = replay.jobs()
    assert job.startswith(str(replay.worktree) + " ")
    assert "-m scripts.ops.bars.ops_d7_refactor_equivalence" in job
    assert f"--report {replay.out / 'full-1.json'} --runs 5 --reports all" in job
    assert "--resume" not in job
    assert not [c for c in replay.calls() if "--quiesce" in c or "--release" in c]
    text = replay.status_text()
    assert (
        "d7_replay run exit=0" in text and "(timers untouched)" in text and "floor 24 GiB" in text
    )
    record = json.loads(Path(replay.env["GUARDED_RUN_EXITS"]).read_text())
    assert (
        record["stage"] == "d7_replay" and record["exit_code"] == 0 and record["report_ok"] is True
    )
    assert record["report"] == str(replay.out / "full-1.json")


def test_a_replay_that_exits_0_without_its_report_fails_loudly(replay: Replay) -> None:
    result = replay.launch("run", str(replay.worktree), "full-1", STUB_NO_REPORT="1")
    assert result.returncode == 73
    assert "exited 0 but its declared report" in replay.status_text()


def test_a_resume_passes_resume_and_needs_the_existing_report(replay: Replay) -> None:
    assert replay.launch("resume", str(replay.worktree), "full-1").returncode == 3
    assert "nothing to resume" in replay.launch("resume", str(replay.worktree), "full-1").stdout
    assert not replay.jobs()
    replay.out.mkdir(parents=True)
    (replay.out / "full-1.json").write_text("{}")
    assert replay.launch("resume", str(replay.worktree), "full-1", "--runs", "5").returncode == 0
    (job,) = replay.jobs()
    assert job.endswith("--runs 5 --resume")
    assert replay.launch("run", str(replay.worktree), "full-1").returncode == 3  # never overwritten
    assert len(replay.jobs()) == 1


def test_a_corpus_run_between_its_pin_gate_and_its_ic_measure_holds_the_slot(
    replay: Replay,
) -> None:
    assert replay.launch("run", str(replay.worktree), "x", OPEN_RUNS=OPEN_RUN).returncode == 3
    assert OPEN_RUN in replay.status_text() and not replay.jobs()
    acked = replay.launch(
        "run", str(replay.worktree), "x", OPEN_RUNS=OPEN_RUN, D7_REPLAY_SLOT_ACK=OPEN_RUN
    )
    assert acked.returncode == 0, replay.status_text()
    assert f"slot ack for: {OPEN_RUN}" in replay.status_text()


def test_a_replay_beside_another_heavy_job_refuses(replay: Replay) -> None:
    assert replay.launch("run", str(replay.worktree), "x", STUB_HEAVY="1").returncode == 3
    assert "another heavy job is live" in replay.status_text() and not replay.jobs()


def test_a_dirty_worktree_refuses(replay: Replay) -> None:
    (replay.worktree / "tracked.txt").write_text("changed")
    _git(replay.worktree, "add", "-N", "tracked.txt")
    assert replay.launch("run", str(replay.worktree), "x").returncode == 3
    assert "uncommitted tracked changes" in replay.status_text() and not replay.jobs()


def test_a_floor_that_is_not_an_integer_refuses(replay: Replay) -> None:
    assert replay.launch("run", str(replay.worktree), "x", FLOOR_NOW="").returncode == 3
    assert "is not an integer from 8 to 512" in replay.status_text()


def test_a_replay_check_reports_every_refusal_and_runs_nothing(replay: Replay) -> None:
    result = replay.launch(
        "--check",
        "run",
        str(replay.worktree),
        "x",
        OPEN_RUNS=OPEN_RUN,
        FLOOR_NOW="",
        STUB_HEAVY="1",
    )
    assert result.returncode != 0
    assert "is between its pin gate" in result.stdout
    assert "is not an integer from 8 to 512" in result.stdout
    assert "another heavy job is live" in result.stdout
    assert not replay.jobs() and not replay.out.exists()


def test_a_passing_check_prints_nothing_and_writes_nothing(replay: Replay) -> None:
    result = replay.launch("--check", "run", str(replay.worktree), "x")
    assert result.returncode == 0, result.stdout
    assert not replay.jobs() and not replay.out.exists()


def test_an_unreadable_open_run_list_refuses_the_slot(replay: Replay) -> None:
    assert replay.launch("run", str(replay.worktree), "x", OPEN_RUNS_FAIL="1").returncode == 3
    assert "cannot read the open corpus runs" in replay.status_text() and not replay.jobs()

"""scripts/ops/record_then_measure_launch.sh (todo 774): the ledger check, the record, the optional
selection and the measure, against stub launchers that log how they were called."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_guarded_run_launch_paths import RUN_ID, SCRIPTS, Lab, _commit, _git

SCRIPT = SCRIPTS / "record_then_measure_launch.sh"
LEDGER = "docs/plans/methodology-change-ledger.md"

_SWEEP = """#!/bin/sh
echo "sweep pg=${PGOPTIONS:-unset} $*" >> "$STUB_LOG"
exit "${RECORD_RC:-0}"
"""
_MEASURE = """#!/bin/sh
echo "measure pg=${PGOPTIONS:-unset} pre=${PREFLIGHT_ONLY:-} norec=${NO_RECORD:-} $*" >> "$STUB_LOG"
exit "${MEASURE_RC:-0}"
"""
# 1624 recorded 1d rows outside the sweep head; after the record the timeframe holds 1960
_PSQL = """#!/bin/sh
case "$*" in
  *"not (code_commit = "*) echo "base $*" >> "$STUB_LOG"; echo "${BASE_ROWS-1624}";;
  *"spec_path like"*) echo "${AFTER_ROWS-1960}";;
  *research_run_series*) echo "${LAST_SESSION-2025-12-22}";;
  *oos_start*) echo "2025-12-24T00:00:00Z";;
esac
"""
_PYTHON = """#!/bin/sh
case "$*" in
  *select_books.py*) echo "select $PWD $*" >> "$STUB_LOG"; exit "${SELECT_RC:-0}";;
esac
"""
ARGS = ("--declared-n-looks", "336", "--features", "a,b")
ENTRY = ("--ledger-entry", "2026-12-12b")
LAST = "1=2025-12-19,63=2025-09-23"


class Seq(Lab):
    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        ops = self.repo / "scripts" / "ops"
        shutil.copy(SCRIPT, ops / SCRIPT.name)
        (ops / "ic_sweep_launch.sh").write_text(_SWEEP)
        (ops / "ic_measure_launch.sh").write_text(_MEASURE)
        for path, text in (
            (self.stubs / "psql", _PSQL),
            (self.repo / ".venv" / "bin" / "python", _PYTHON),
        ):
            path.write_text(text)
            path.chmod(0o755)
        # origin/main carries the ledger; the launcher fetches it
        upstream = tmp_path / "upstream"
        _commit(upstream)
        (upstream / "docs" / "plans").mkdir(parents=True)
        (upstream / LEDGER).write_text(
            "## 2026-12-12a: first\n- 1d n_looks = 9\n\n"
            "## 2026-12-12b: relaunch\n- 1d n_looks = 1,960\n\n## 2026-12-13a: later\n"
        )
        _git(upstream, "add", "docs")
        _git(upstream, "commit", "-q", "-m", "ledger")
        _git(self.repo, "init", "-q", "-b", "main")
        _git(self.repo, "remote", "add", "origin", str(upstream))
        self.worktree = tmp_path / "wt-sweep"
        _commit(self.worktree)
        self.battery_wt = tmp_path / "wt-battery"
        _commit(self.battery_wt)
        self.publish_select_books("--last-sessions")
        self.record = tmp_path / "record.json"
        self.record.write_text("{}")

    def publish_select_books(self, text: str) -> None:
        path = self.battery_wt / "scripts" / "research" / "select_books.py"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        _git(self.battery_wt, "add", "scripts")
        _git(self.battery_wt, "commit", "-q", "-m", "select_books")
        _git(self.battery_wt, "update-ref", "refs/remotes/origin/main", "HEAD")

    def launch(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.repo / "scripts" / "ops" / SCRIPT.name), *args],
            env={**self.env, "PGOPTIONS": "-c x=1", **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def run_args(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return self.launch(RUN_ID, "abc", str(self.worktree), *ENTRY, *args, **env)

    def run_select(
        self, *, last: tuple[str, ...] = ("--last-sessions", LAST), **env: str
    ) -> subprocess.CompletedProcess[str]:
        select = ("--select", str(self.battery_wt), str(self.record))
        return self.run_args(*select, *last, *ARGS, **env)

    def steps(self) -> list[str]:
        return [c for c in self.calls() if c.startswith(("sweep ", "measure ", "select "))]

    def order(self) -> list[str]:
        return [c.split()[0] for c in self.steps()]


@pytest.fixture
def seq(tmp_path: Path) -> Seq:
    return Seq(tmp_path)


def test_the_record_runs_first_then_the_measure(seq: Seq) -> None:
    result = seq.run_args(*ARGS)
    assert result.returncode == 0, seq.status_text()
    record, measure = seq.steps()
    assert record == (
        f"sweep pg=-c idle_session_timeout=0 record {seq.worktree} {RUN_ID} {' '.join(ARGS)}"
    )
    assert measure == f"measure pg=unset pre= norec= {RUN_ID} abc"
    assert "declares 1d n_looks = 1960 (1624 recorded + 336)" in seq.status_text()


@pytest.mark.parametrize(
    ("entry", "env", "message"),
    [
        ("2026-12-11a", {}, "declares no '1d n_looks = N'"),
        ("2026-12-13a", {}, "declares no '1d n_looks = N'"),
        ("2026-12-12a", {}, "declares 1d n_looks = 9, but"),
        ("2026-12-12b", {"BASE_ROWS": "1000"}, "is 1336"),
    ],
)
def test_no_record_without_the_matching_ledger_declaration(
    seq: Seq, entry: str, env: dict[str, str], message: str
) -> None:
    result = seq.launch(RUN_ID, "abc", str(seq.worktree), "--ledger-entry", entry, *ARGS, **env)
    assert result.returncode == 3 and message in seq.status_text()
    assert not seq.steps()


def test_a_call_without_a_ledger_entry_starts_nothing(seq: Seq) -> None:
    result = seq.launch(RUN_ID, "abc", str(seq.worktree), *ARGS)
    assert result.returncode == 3 and "--ledger-entry <id> is required" in result.stdout
    assert not seq.steps()


def test_the_ledger_line_and_the_sweep_launcher_take_the_timeframe(seq: Seq) -> None:
    refused = seq.run_args("--tf", "5m", *ARGS)
    assert refused.returncode == 3 and not seq.steps()
    assert "declares no '5m n_looks = N'" in seq.status_text()


def test_a_failed_record_stops_before_the_measure(seq: Seq) -> None:
    result = seq.run_args(*ARGS, RECORD_RC="5")
    assert result.returncode == 5
    assert seq.order() == ["sweep"]
    assert "the measure does not start and the timers stay held" in seq.status_text()
    assert "record done" not in seq.status_text()


def test_a_record_that_left_another_row_count_stops_before_the_measure(seq: Seq) -> None:
    result = seq.run_args(*ARGS, AFTER_ROWS="1900")
    assert result.returncode == 3 and seq.order() == ["sweep"]
    assert "holds 1900 1d rows, not the declared 1960" in seq.status_text()


def test_a_rerun_after_a_failed_measure_does_not_record_again(seq: Seq) -> None:
    assert seq.run_args(*ARGS, MEASURE_RC="7").returncode == 7
    assert seq.run_args(*ARGS).returncode == 0
    assert seq.order() == ["sweep", "measure", "measure"]
    assert "already done, not measured again" in seq.status_text()


def test_other_record_arguments_record_again(seq: Seq) -> None:
    assert seq.run_args(*ARGS).returncode == 0
    assert seq.run_args(*ARGS[:-1], "a,c").returncode == 0
    assert seq.order() == ["sweep", "measure"] * 2


def test_the_selection_is_read_between_the_record_and_the_measure(seq: Seq) -> None:
    result = seq.run_select()
    assert result.returncode == 0, seq.status_text()
    assert seq.order() == ["sweep", "select", "measure"]
    assert seq.steps()[1].startswith(f"select {seq.battery_wt} scripts/research/select_books.py")
    assert f"--battery {seq.record}" in seq.steps()[1]
    # the ledger's total (not this record's increment, 336) and its dates; neither reaches the record
    assert seq.steps()[1].endswith(f"--declared-n-looks 1960 --last-sessions {LAST}")
    assert "--last-sessions" not in seq.steps()[0]
    assert "last_session=2025-12-22" in seq.status_text()


def test_the_base_leaves_out_only_this_runs_rows_at_the_sweep_head(seq: Seq) -> None:
    assert seq.run_args(*ARGS).returncode == 0
    (query,) = [c for c in seq.calls() if c.startswith("base ")]
    head = _git(seq.worktree, "rev-parse", "HEAD")
    assert (
        f"not (code_commit = '{head}' and coalesce(started_at >= (select created_at from "
        f"corpus_run where run_id = '{RUN_ID}'), false))"
    ) in query


@pytest.mark.parametrize("state", ["dirty", "unpublished"])
def test_a_battery_worktree_that_is_not_clean_and_published_refuses(seq: Seq, state: str) -> None:
    (seq.battery_wt / "f").write_text("changed")
    if state == "unpublished":
        _git(seq.battery_wt, "commit", "-q", "-am", "local only")
    result = seq.run_select()
    assert result.returncode == 3 and "must be clean and at a commit on" in seq.status_text()
    assert not seq.steps()


def test_a_failed_fetch_refuses_before_the_record(seq: Seq) -> None:
    _git(seq.repo, "remote", "set-url", "origin", str(seq.root / "gone"))
    result = seq.run_args(*ARGS)
    assert result.returncode == 3 and "git fetch failed" in seq.status_text()
    assert not seq.steps()


@pytest.mark.parametrize(("env", "rc"), [({}, 0), ({"LAST_SESSION": "2025-12-24"}, 5)])
def test_a_rerun_does_not_read_the_selection_again(seq: Seq, env: dict[str, str], rc: int) -> None:
    assert seq.run_select(MEASURE_RC="7", **env).returncode == 7
    assert seq.run_select().returncode == rc  # the first read's verdict stands
    assert seq.order() == ["sweep", "select", "measure", "measure"]
    assert "already read, not read again" in seq.status_text()


def test_a_refused_read_is_tried_again(seq: Seq) -> None:
    assert seq.run_select(SELECT_RC="1", MEASURE_RC="7").returncode == 7
    assert seq.run_select().returncode == 0
    assert seq.order() == ["sweep", "select", "measure", "select", "measure"]


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"SELECT_RC": "1"}, "select_books refused or failed"),
        ({"LAST_SESSION": "2025-12-24"}, "not before oos_start"),
    ],
)
def test_a_bad_selection_is_loud_and_the_measure_still_runs(
    seq: Seq, env: dict[str, str], message: str
) -> None:
    result = seq.run_select(**env)
    assert result.returncode == 5 and message in seq.status_text()
    assert seq.order() == ["sweep", "select", "measure"]


def test_a_missing_battery_record_refuses_before_the_sweep_record(seq: Seq) -> None:
    seq.record.unlink()
    result = seq.run_select()
    assert result.returncode == 3 and "no battery record" in seq.status_text()
    assert not seq.steps()


@pytest.mark.parametrize("last", [(), ("--last-sessions", "1=2025-12-19;5=2025-12-15")])
def test_a_select_without_the_ledgers_last_sessions_refuses_before_the_record(
    seq: Seq, last: tuple[str, ...]
) -> None:
    result = seq.run_select(last=last)
    assert result.returncode == 3 and "--select needs --last-sessions" in seq.status_text()
    assert not seq.steps()


def test_a_battery_worktree_whose_select_books_lacks_the_flag_refuses_before_the_record(
    seq: Seq,
) -> None:
    seq.publish_select_books("--declared-n-looks")
    result = seq.run_select()
    assert result.returncode == 3 and "does not take --last-sessions" in seq.status_text()
    assert not seq.steps()


def test_check_runs_the_ledger_check_and_both_read_only_forms(seq: Seq) -> None:
    result = seq.launch("--check", RUN_ID, "abc", str(seq.worktree), *ENTRY, *ARGS, RECORD_RC="1")
    assert result.returncode == 1 and "ledger ok" in result.stdout
    record, measure = seq.steps()
    assert record.startswith("sweep ") and "--check record" in record
    assert "pre=1 norec=1" in measure


@pytest.mark.parametrize("args", [(), (RUN_ID, "abc", "/tmp"), ("x", "abc", "/tmp", "--tf")])
def test_a_bad_call_starts_nothing(seq: Seq, args: tuple[str, ...]) -> None:
    assert seq.launch(*args).returncode == 3
    assert not seq.steps()

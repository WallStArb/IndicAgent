"""The guarded IC sweep launcher (scripts/ops/ic_sweep_launch.sh, todo 690): the pure judges, then the launch paths
against stub psql, systemctl and python in the private repo copy the guarded-run tests build.

The recorder runs inside the window the corpus stage holds (lead ruling 2026-11-28): the launcher refuses unless the
hold has been unbroken since the run's pin gate and the blocking timers are quiesced now (todo 713), and never quiesces
or releases them; only ic_measure_launch.sh releases.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from scripts.ops import book_launch_check, build_s0_grid, extract_member_masks
from scripts.research import combined_features_power_study
from tests.unit.test_guarded_run_launch_paths import (
    RUN_ID,
    SCRIPTS,
    Lab,
    _commit,
    _git,
    _scope_calls,
)

SCRIPT = SCRIPTS / "ic_sweep_launch.sh"

_PSQL = """#!/bin/sh
[ -n "${PGPASSWORD:-}" ] || { echo "psql: no password supplied" >&2; exit 2; }
case "$*" in
  *data_gate_scope*) echo "${SCOPE_NOW-1d}"; exit 0;;
  *"select code_key from corpus_run"*) echo "${RUN_KEY_NOW-key-1}"; exit 0;;
  *"step='feature_complete'"*) echo "${FC_STATUS-completed}"; exit 0;;
  *"step='ic_measure'"*) echo "${ICM_STATUS-}"; exit 0;;
  *mem_floor_gib.e17_battery*) echo "${E17_FLOOR_NOW-24}"; exit 0;;
  *mem_floor_gib.book_run*) echo "${BOOK_FLOOR_NOW-24}"; exit 0;;
  *disk_floor_gib.book_run*) echo "${DISK_FLOOR_NOW-200}"; exit 0;;
  *mem_floor_gib.member_masks*) echo "${MASKS_FLOOR_NOW-28}"; exit 0;;
  *mem_floor_gib.s0_grid*) echo "${GRID_FLOOR_NOW-16}"; exit 0;;
  *research_runner.workers.book_run*) echo "${BOOK_WORKERS_NOW-1}"; exit 0;;
  *research_runner.workers*) echo "${RUNNER_WORKERS_NOW-3}"; exit 0;;
  *mem_floor_gib.ic_sweep_recorder*) echo "${RECORDER_FLOOR_NOW-24}"; exit 0;;
  *mem_floor_gib.ic_sweep*) echo "${FLOOR_NOW-24}"; exit 0;;
  *stepm_battery.workers*) echo "${WORKERS_NOW-4}"; exit 0;;
  *e17_battery.workers*) echo "${E17_WORKERS_NOW-4}"; exit 0;;
esac
exec "$BASE_STUBS/psql" "$@"
"""
_DF = """#!/bin/sh
echo "Filesystem 1024-blocks Used Available Capacity Mounted on"
echo "/dev/stub 999999999 1 ${DF_AVAIL_KB-976562500} 1% /"
"""
_SYSTEMCTL = """#!/bin/sh
if [ "$1" = is-active ]; then
  case "$2" in *.timer) echo "${STUB_TIMER_ACTIVE:-inactive}"; exit 0;; esac
fi
exec "$BASE_STUBS/systemctl" "$@"
"""
_PYTHON = """#!/bin/sh
case "$*" in
  *book_launch_check*) echo "$PWD $*" >> "$STUB_LOG"; [ -z "${CHECK_OUT:-}" ] || echo "$CHECK_OUT"; exit "${CHECK_RC:-0}";;
  *run_spec*|*replay_segment_table*|*extract_member_masks*|*build_s0_grid*|*combined_features_power_study*)
    echo "$PWD $* stage=$GUARDED_STAGE blas=$OPENBLAS_NUM_THREADS,$OMP_NUM_THREADS,$MKL_NUM_THREADS" >> "$STUB_LOG"
    exit "${JOB_RC:-0}";;
  *battery_reuse.py*) echo "$PWD battery_reuse PYTHONPATH=$PYTHONPATH" >> "$STUB_LOG"; echo "a log line of APR loading"; printf '%s\\n' "${REUSE_OUT-$PWD/r.json
no record at this path}" | sed 's/^/judge: /'; exit "${REUSE_RC-10}";;
  *rebuild_code_key*) [ -z "${WT_KEY_FAILS:-}" ] || exit 1; echo "${WT_KEY_NOW-key-1}"; exit 0;;
  *tools/sweep_nlooks.py*) echo "$PWD $*" >> "$STUB_LOG"; [ -z "${NLOOKS_FAILS:-}" ] || exit 1; case "$*" in *--exclude-recorded*) echo "[{\\"new_looks\\": ${NEW_NOW-336}, \\"plan_n_looks\\": ${PLAN_NOW-336}}]";; *) echo "[{\\"tf\\": \\"1d\\", \\"n_looks\\": ${NLOOKS_NOW-1808}}]";; esac; exit 0;;
  *ic_sweep_recorder*|*stepm_sweep_scale_check*|*stepm_null_battery*|*e17_null_battery*)
    case "$*" in
      *null_battery*) echo "$PWD $* blas=$OPENBLAS_NUM_THREADS,$OMP_NUM_THREADS,$MKL_NUM_THREADS" >> "$STUB_LOG";;
      *) echo "$PWD $*" >> "$STUB_LOG";;
    esac
    printf '%s\\0' "$PWD" "$@" >> "$STUB_ARGV"; echo >> "$STUB_ARGV"; sleep 0.3
    want=""; for a in "$@"; do   # the job writes its --report unless STUB_NO_REPORT is set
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


def test_sweep_launcher_parses() -> None:
    assert subprocess.run(["bash", "-n", str(SCRIPT)], check=False).returncode == 0


@pytest.mark.parametrize("mode", ["dry-run", "record"])
def test_a_run_inside_the_held_window_passes_the_judge(mode: str) -> None:
    assert _bash(f"sweep_preflight_judge {_q(mode, '1d', 'completed', '')}").returncode == 0


@pytest.mark.parametrize(
    ("tf", "scope"),
    [
        ("", "1d"),
        ("", "all"),
        ("1d", "1d"),
        ("1d", "all"),
        ("1h", "all"),
        ("15m", "all"),
        ("5m", "all"),
    ],
)
def test_a_timeframe_on_a_run_of_its_scope_passes_the_judge(tf: str, scope: str) -> None:
    for mode in ("dry-run", "record"):
        assert _bash(f"sweep_preflight_judge {_q(mode, scope, 'completed', tf)}").returncode == 0


@pytest.mark.parametrize(
    ("tf", "scope", "message"),
    [
        ("1h", "1d", "a 1h sweep reads a run of scope all"),
        ("15m", "1d", "a 15m sweep reads a run of scope all"),
        ("5m", "1d", "a 5m sweep reads a run of scope all"),
        ("5m", "", "a 5m sweep reads a run of scope all"),
        ("5m", "5m", "a 5m sweep reads a run of scope all"),
        ("", "5m", "a 1d sweep reads a run of scope 1d or all"),
        ("1d", "", "a 1d sweep reads a run of scope 1d or all"),
        ("4h", "all", "timeframe '4h' is not 1d, 1h, 15m or 5m"),
        ("1D", "all", "timeframe '1D' is not 1d, 1h, 15m or 5m"),
    ],
)
def test_a_timeframe_outside_its_scope_refuses(tf: str, scope: str, message: str) -> None:
    result = _bash(f"sweep_preflight_judge {_q('record', scope, 'completed', tf)}")
    assert result.returncode == 1 and message in result.stdout


@pytest.mark.parametrize("mode", ["stepm-check", "battery"])
def test_a_synthetic_mode_refuses_a_timeframe_it_would_ignore(mode: str) -> None:
    result = _bash(f"sweep_preflight_judge {_q(mode, '', '', '1d')}")
    assert result.returncode == 1 and "--tf applies to dry-run and record only" in result.stdout


@pytest.mark.parametrize("arg", ["--tf", "--tf=5m", "--t", "--t=5m"])
def test_a_job_arg_that_sets_the_timeframe_refuses(arg: str) -> None:
    result = _bash(f"recorder_args_judge {_q('--horizons', '1', arg, '5m')}")
    assert result.returncode == 1 and "use the launcher's --tf" in result.stdout
    assert (
        _bash(f"recorder_args_judge {_q('--horizons', '1', '--report', 'r.json')}").returncode == 0
    )


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (
            ("bogus", "1d", "completed", ""),
            "is not dry-run, record, stepm-check, battery, e17-battery, member-masks, s0-grid, "
            "power-study, book-smoke, book-run or segment-replay",
        ),
        (("dry-run", "5m", "completed", ""), "a 1d sweep reads a run of scope 1d or all"),
        (("dry-run", "1d", "running", ""), "feature_complete step is 'running'"),
        (("record", "all", "running", "5m"), "feature_complete step is 'running'"),
    ],
)
def test_each_judge_refusal_names_its_reason(args: tuple[str, ...], message: str) -> None:
    result = _bash(f"sweep_preflight_judge {_q(*args)}")
    assert result.returncode == 1 and message in result.stdout


@pytest.mark.parametrize(
    "mode",
    [
        "stepm-check",
        "battery",
        "e17-battery",
        "member-masks",
        "s0-grid",
        "power-study",
        "book-smoke",
        "book-run",
    ],
)
def test_the_synthetic_modes_need_no_run_state(mode: str) -> None:
    assert _bash(f"sweep_preflight_judge {_q(mode, '', '', '')}").returncode == 0


@pytest.mark.parametrize(
    ("value", "workers"), [("4", "4"), ("0000000000000000004", "4"), ("1", "1"), ("24", "24")]
)
def test_the_battery_worker_count_in_bounds_passes(value: str, workers: str) -> None:
    result = _bash(f"battery_workers_judge {_q(value)}")
    assert result.returncode == 0 and result.stdout.strip() == workers


@pytest.mark.parametrize("value", ["", "0", "000", "25", "4.5", "-1", "abc", "100"])
def test_a_battery_worker_count_out_of_bounds_refuses(value: str) -> None:
    result = _bash(f"battery_workers_judge {_q(value)}")
    assert result.returncode == 1 and "is not an integer from 1 to 24" in result.stdout


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (("/nonexistent", "no", "", "yes"), "no sweep worktree"),
        (("/tmp", "yes", "", "yes"), "is a corpus run worktree"),
        (("/tmp", "no", " M services/x.py", "yes"), "uncommitted tracked changes"),
        (("/tmp", "no", "", "no"), "not an ancestor of origin/main"),
    ],
)
def test_each_worktree_refusal_names_its_reason(args: tuple[str, ...], message: str) -> None:
    result = _bash(f"sweep_worktree_judge {_q(*args)}")
    assert result.returncode == 1 and message in result.stdout
    assert _bash(f"sweep_worktree_judge {_q('/tmp', 'no', '', 'yes')}").returncode == 0


MULTI = "src.intelligence.research.null_battery_combined_features"


class Sweep(Lab):
    """The guarded-run lab plus the sweep launcher, its stubs and a published sweep worktree."""

    def __init__(self, tmp_path: Path) -> None:
        super().__init__(tmp_path)
        shutil.copy(SCRIPT, self.repo / "scripts" / "ops" / SCRIPT.name)
        base = tmp_path / "base_bin"
        base.mkdir()
        for name, text in (("psql", _PSQL), ("systemctl", _SYSTEMCTL)):
            shutil.move(self.stubs / name, base / name)
            (self.stubs / name).write_text(text)
            (self.stubs / name).chmod(0o755)
        (self.stubs / "df").write_text(_DF)  # about 931 GiB free unless DF_AVAIL_KB says otherwise
        (self.stubs / "df").chmod(0o755)
        python = self.repo / ".venv" / "bin" / "python"
        shutil.move(python, base / "python")
        python.write_text(_PYTHON)
        python.chmod(0o755)
        self.env["BASE_STUBS"] = str(base)
        # the job stub's argv, NUL-separated per argument and one line per call: a quoting or
        # word-splitting change shows here, where the space-joined STUB_LOG line would hide it
        self.argv_log = tmp_path / "job_argv"
        self.env["STUB_ARGV"] = str(self.argv_log)
        (tmp_path / "meminfo").write_text("MemAvailable:   31457280 kB\n")  # 30 GiB
        self.worktree = tmp_path / "wt-sweep"
        _commit(self.worktree)
        _git(self.worktree, "update-ref", "refs/remotes/origin/main", "HEAD")

    def launch(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.repo / "scripts" / "ops" / SCRIPT.name), *args],
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )


@pytest.fixture
def sweep(tmp_path: Path) -> Sweep:
    return Sweep(tmp_path)


def _job_argvs(sweep: Sweep) -> list[list[str]]:
    """Each job call as [cwd, *argv], exactly as the job received it."""
    lines = sweep.argv_log.read_text().splitlines() if sweep.argv_log.exists() else []
    return [line.split("\0")[:-1] for line in lines]


def _jobs(sweep: Sweep) -> list[str]:
    names = (
        "ic_sweep_recorder",
        "stepm_sweep_scale_check",
        "stepm_null_battery",
        "e17_null_battery",
        "run_spec",
        "replay_segment_table",
        "extract_member_masks",
        "build_s0_grid",
        "combined_features_power_study",
    )
    return [c for c in sweep.calls() if any(name in c for name in names)]


def test_a_dry_run_in_the_held_window_runs_in_the_worktree_and_never_touches_the_timers(
    sweep: Sweep,
) -> None:
    result = sweep.launch("dry-run", str(sweep.worktree), RUN_ID, "--report", "r.json")
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert job.startswith(str(sweep.worktree) + " ")
    assert "-m services.ic_sweep_recorder --tf 1d --dry-run --report r.json" in job
    assert not [c for c in sweep.calls() if "--quiesce" in c or "--release" in c]
    text = sweep.status_text()
    assert "ic_sweep dry-run exit=0" in text and "(timers untouched)" in text
    assert "floor 24 GiB" in text
    (line,) = Path(sweep.env["GUARDED_RUN_EXITS"]).read_text().splitlines()
    record = json.loads(line)
    assert record["stage"] == "ic_sweep_dry_run" and record["run_id"] == RUN_ID
    assert record["exit_code"] == 0 and record["report"] == str(sweep.worktree / "r.json")
    assert record["report_ok"] is True


def test_a_dry_run_that_exits_0_without_its_report_fails_loudly(sweep: Sweep) -> None:
    """Todo 704: a dry run that exits 0 without its report is an error, never a silent success."""
    result = sweep.launch(
        "dry-run", str(sweep.worktree), RUN_ID, "--report", "r.json", STUB_NO_REPORT="1"
    )
    assert result.returncode == 73
    assert "ERROR stage ic_sweep_dry_run exited 0 but its declared report" in sweep.status_text()
    record = json.loads(Path(sweep.env["GUARDED_RUN_EXITS"]).read_text())
    assert record["job_exit_code"] == 0 and record["exit_code"] == 73
    assert record["report_exists"] is False


def test_a_record_passes_its_arguments_without_dry_run(sweep: Sweep) -> None:
    args = ("--horizons", "1", "--declared-n-looks", "8")
    assert (
        sweep.launch("record", str(sweep.worktree), RUN_ID, *args, NLOOKS_NOW="8").returncode == 0
    )
    (job,) = _jobs(sweep)
    assert "--tf 1d --horizons 1 --declared-n-looks 8" in job and "--dry-run" not in job
    assert job.endswith(f"--run-id {RUN_ID}")  # todo 778: the recorder bounds a resume by it


@pytest.mark.parametrize("arg", ["--run-id", "--run-id=x", "--run", "--ru", "--run-i=x"])
def test_a_job_arg_that_sets_the_run_refuses(arg: str) -> None:
    result = _bash(f"recorder_args_judge {_q('--horizons', '1', arg, 'x')}")
    assert result.returncode == 1 and "launcher's run id" in result.stdout


# The 1d recorder argv and launcher log lines as they stood before --tf (origin/main 215f304c3): the default path, with
# or without an explicit --tf 1d, must reproduce them byte for byte.
# One job argument in each mode holds a space, so the exact argv (_job_argvs) proves the launcher
# passes every argument through as one word.
_1D_JOB = {
    "dry-run": "-m services.ic_sweep_recorder --tf 1d --dry-run --report r one.json",
    "record": "-m services.ic_sweep_recorder --tf 1d --horizons 1 --declared-n-looks 8 "
    f"--symbols BRK B --run-id {RUN_ID}",
}
_1D_ARGS = {
    "dry-run": ("--report", "r one.json"),
    "record": ("--horizons", "1", "--declared-n-looks", "8", "--symbols", "BRK B"),
}
_1D_ENV = {
    "dry-run": {},
    "record": {"NLOOKS_NOW": "8"},
}  # the precheck's measured n_looks must equal the declared 8
_1D_ARGV = {
    "dry-run": [
        "-m",
        "services.ic_sweep_recorder",
        "--tf",
        "1d",
        "--dry-run",
        *_1D_ARGS["dry-run"],
    ],
    "record": [
        "-m",
        "services.ic_sweep_recorder",
        "--tf",
        "1d",
        *_1D_ARGS["record"],
        "--run-id",
        RUN_ID,
    ],
}


@pytest.mark.parametrize("mode", ["dry-run", "record"])
def test_the_default_1d_job_argv_and_plan_are_unchanged(sweep: Sweep, mode: str) -> None:
    result = sweep.launch(mode, str(sweep.worktree), RUN_ID, *_1D_ARGS[mode], **_1D_ENV[mode])
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert job == f"{sweep.worktree} {_1D_JOB[mode]}"
    assert _job_argvs(sweep) == [[str(sweep.worktree), *_1D_ARGV[mode]]]
    text = sweep.status_text()
    assert f"ic_sweep {mode} preflight ok: run {RUN_ID} worktree {sweep.worktree} head " in text
    out = sweep.repo / "logs" / "guarded_run" / f"ic_sweep_{mode}_{RUN_ID}.out"
    assert f"ic_sweep {mode} exit=0 run={RUN_ID} " in text
    assert f"output={out} (timers untouched)" in text
    (line,) = Path(sweep.env["GUARDED_RUN_EXITS"]).read_text().splitlines()
    assert json.loads(line)["stage"] == f"ic_sweep_{mode.replace('-', '_')}"


@pytest.mark.parametrize("mode", ["dry-run", "record"])
def test_an_explicit_1d_runs_the_default_job(sweep: Sweep, mode: str) -> None:
    result = sweep.launch(
        "--tf", "1d", mode, str(sweep.worktree), RUN_ID, *_1D_ARGS[mode], **_1D_ENV[mode]
    )
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert job == f"{sweep.worktree} {_1D_JOB[mode]}"
    assert _job_argvs(sweep) == [[str(sweep.worktree), *_1D_ARGV[mode]]]


def test_the_default_scope_reexec_carries_no_timeframe(sweep: Sweep) -> None:
    sweep.launch(
        "dry-run", str(sweep.worktree), RUN_ID, "--report", "r.json", STUB_SCOPE_RECORD="1"
    )
    (scope,) = _scope_calls(sweep)
    script = sweep.repo / "scripts" / "ops" / SCRIPT.name
    assert scope.endswith(f"-- bash {script} dry-run {sweep.worktree} {RUN_ID} --report r.json")


def test_an_intraday_timeframe_reaches_the_reexec(sweep: Sweep) -> None:
    sweep.launch("--tf", "5m", "record", str(sweep.worktree), RUN_ID, STUB_SCOPE_RECORD="1")
    (scope,) = _scope_calls(sweep)
    assert scope.endswith(f"ic_sweep_launch.sh --tf 5m record {sweep.worktree} {RUN_ID}")


@pytest.mark.parametrize("mode", ["dry-run", "record"])
@pytest.mark.parametrize("tf", ["1h", "15m", "5m"])
def test_an_intraday_sweep_on_a_scope_all_run_passes_its_timeframe(
    sweep: Sweep, mode: str, tf: str
) -> None:
    args = ("--report", "r.json")
    result = sweep.launch("--tf", tf, mode, str(sweep.worktree), RUN_ID, *args, SCOPE_NOW="all")
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    dry = " --dry-run" if mode == "dry-run" else ""
    run = f" --run-id {RUN_ID}" if mode == "record" else ""
    assert job.endswith(f"-m services.ic_sweep_recorder --tf {tf}{dry} --report r.json{run}")
    text = sweep.status_text()
    assert f"ic_sweep {mode} --tf {tf} preflight ok" in text
    assert f"ic_sweep_{mode}_{tf}_{RUN_ID}.out (timers untouched)" in text
    (line,) = Path(sweep.env["GUARDED_RUN_EXITS"]).read_text().splitlines()
    assert json.loads(line)["stage"] == f"ic_sweep_{mode.replace('-', '_')}_{tf}"


def test_a_1d_sweep_on_a_scope_all_run_passes(sweep: Sweep) -> None:
    assert sweep.launch("record", str(sweep.worktree), RUN_ID, SCOPE_NOW="all").returncode == 0
    (job,) = _jobs(sweep)
    assert job.endswith(f"-m services.ic_sweep_recorder --tf 1d --run-id {RUN_ID}")


@pytest.mark.parametrize("tf", ["1h", "15m", "5m"])
def test_an_intraday_sweep_on_a_scope_1d_run_refuses(sweep: Sweep, tf: str) -> None:
    result = sweep.launch("--tf", tf, "record", str(sweep.worktree), RUN_ID, SCOPE_NOW="1d")
    assert result.returncode == 3
    assert f"a {tf} sweep reads a run of scope all" in sweep.status_text() and not _jobs(sweep)
    check = sweep.launch(
        "--check", "--tf", tf, "record", str(sweep.worktree), RUN_ID, SCOPE_NOW="1d"
    )
    assert check.returncode != 0
    assert f"REFUSED: preflight: run scope is '1d', a {tf} sweep" in check.stdout


def test_an_unknown_timeframe_refuses_loudly(sweep: Sweep) -> None:
    result = sweep.launch("--tf", "4h", "record", str(sweep.worktree), RUN_ID, SCOPE_NOW="all")
    assert result.returncode == 3
    assert "timeframe '4h' is not 1d, 1h, 15m or 5m" in sweep.status_text() and not _jobs(sweep)


def test_a_missing_timeframe_value_refuses(sweep: Sweep) -> None:
    result = sweep.launch("--tf")
    assert result.returncode == 3 and "--tf needs a timeframe" in result.stdout
    assert not _jobs(sweep)


def test_a_timeframe_in_the_job_args_refuses(sweep: Sweep) -> None:
    result = sweep.launch("record", str(sweep.worktree), RUN_ID, "--tf", "5m", SCOPE_NOW="1d")
    assert result.returncode == 3
    assert "use the launcher's --tf" in sweep.status_text() and not _jobs(sweep)


def test_a_synthetic_mode_refuses_a_timeframe(sweep: Sweep) -> None:
    result = sweep.launch("--tf", "1d", "battery", str(sweep.worktree), "-", "out.json")
    assert result.returncode == 3
    assert "--tf applies to dry-run and record only" in sweep.status_text() and not _jobs(sweep)


def test_a_failed_job_keeps_its_exit_code_and_releases_nothing(sweep: Sweep) -> None:
    assert sweep.launch("dry-run", str(sweep.worktree), RUN_ID, JOB_RC="5").returncode == 5
    assert not [c for c in sweep.calls() if "--release" in c]


def test_timers_not_held_by_the_stage_refuse_and_are_not_quiesced(sweep: Sweep) -> None:
    result = sweep.launch("dry-run", str(sweep.worktree), RUN_ID, STUB_ENABLED="enabled")
    assert result.returncode == 3
    assert "is not disabled: quiesce first" in sweep.status_text()
    assert not _jobs(sweep) and not [c for c in sweep.calls() if "--quiesce" in c]


def test_a_record_is_judged_on_the_hold_not_on_the_ic_measure_step(sweep: Sweep) -> None:
    """A completed ic_measure step does not by itself mean released timers; the hold itself is judged
    (a release breaks it: the hold-continuity tests below refuse on the timers' journal entries)."""
    result = sweep.launch("record", str(sweep.worktree), RUN_ID, ICM_STATUS="completed")
    assert result.returncode == 0, sweep.status_text()
    assert _jobs(sweep)


def test_the_stepm_check_needs_no_hold_and_no_run(sweep: Sweep) -> None:
    result = sweep.launch(
        "stepm-check",
        str(sweep.worktree),
        "-",
        "out.json",
        "--seed-base",
        "7",
        STUB_ENABLED="enabled",
    )
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert "scripts/research/stepm_sweep_scale_check.py out.json --seed-base 7" in job


def test_the_battery_needs_no_hold_and_runs_at_the_apr_worker_count(sweep: Sweep) -> None:
    result = sweep.launch(
        "battery",
        str(sweep.worktree),
        "-",
        "out.json",
        "--workers",
        "16",
        STUB_ENABLED="enabled",
        WORKERS_NOW="4",
    )
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert job.startswith(str(sweep.worktree) + " ")
    # the APR count is appended last, so argparse takes it over the caller's 16
    assert "scripts/research/stepm_null_battery.py out.json --workers 16 --workers 4 blas=" in job
    assert not [c for c in sweep.calls() if "--quiesce" in c or "--release" in c]
    assert "workers 4" in sweep.status_text()


def test_the_e17_battery_runs_pinned_to_one_blas_thread_at_its_own_worker_count(
    sweep: Sweep,
) -> None:
    result = sweep.launch(
        "e17-battery",
        str(sweep.worktree),
        "-",
        "out.json",
        "--cell-dir",
        "cells",
        "--battery",
        MULTI,
        "--battery-head",
        "abc123",
        "--workers",
        "16",
        STUB_ENABLED="enabled",
        WORKERS_NOW="9",
        E17_WORKERS_NOW="8",
        OPENBLAS_NUM_THREADS="24",
    )
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert (
        f"scripts/research/e17_null_battery.py out.json --cell-dir cells --battery {MULTI} --workers 16 --workers 8"
        in job
    )
    assert job.endswith("blas=1,1,1")  # the launcher pins the parent, whatever the caller exported
    assert not [c for c in sweep.calls() if "--quiesce" in c or "--release" in c]
    (check,) = [c for c in sweep.calls() if "book_launch_check" in c]
    assert check == f"{sweep.worktree} -m scripts.ops.book_launch_check battery-head abc123"
    assert "battery head abc123" in sweep.status_text()


@pytest.mark.parametrize("value", ["0", "40", "x"])
def test_an_e17_battery_worker_count_outside_its_bounds_refuses(sweep: Sweep, value: str) -> None:
    result = sweep.launch(
        "e17-battery",
        str(sweep.worktree),
        "-",
        "out.json",
        "--battery",
        MULTI,
        "--battery-head",
        "abc123",
        E17_WORKERS_NOW=value,
    )
    assert result.returncode == 3
    assert "infra.e17_battery.workers" in sweep.status_text()


def test_a_battery_worker_count_outside_its_bounds_refuses(sweep: Sweep) -> None:
    result = sweep.launch("battery", str(sweep.worktree), "-", "out.json", WORKERS_NOW="40")
    assert result.returncode == 3
    assert "is not an integer from 1 to 24" in sweep.status_text() and not _jobs(sweep)


def test_a_recorder_mode_without_a_run_id_refuses(sweep: Sweep) -> None:
    assert sweep.launch("dry-run", str(sweep.worktree), "-").returncode == 3
    assert not _jobs(sweep)


def test_a_dirty_or_unpublished_worktree_refuses(sweep: Sweep) -> None:
    (sweep.worktree / "f").write_text("changed")
    assert sweep.launch("dry-run", str(sweep.worktree), RUN_ID).returncode == 3
    assert "uncommitted tracked changes" in sweep.status_text()
    _git(sweep.worktree, "commit", "-qam", "local")
    assert sweep.launch("dry-run", str(sweep.worktree), RUN_ID).returncode == 3
    assert "not an ancestor of origin/main" in sweep.status_text()
    assert not _jobs(sweep)


def test_another_heavy_job_refuses(sweep: Sweep) -> None:
    assert sweep.launch("dry-run", str(sweep.worktree), RUN_ID, STUB_HEAVY="1").returncode == 3
    assert "another heavy job is live" in sweep.status_text() and not _jobs(sweep)


@pytest.mark.parametrize(
    ("mode", "key"),
    [
        ("dry-run", "infra.run_guarded.mem_floor_gib.ic_sweep_recorder"),
        ("record", "infra.run_guarded.mem_floor_gib.ic_sweep_recorder"),
        ("stepm-check", "infra.run_guarded.mem_floor_gib.ic_sweep"),
        ("battery", "infra.run_guarded.mem_floor_gib.ic_sweep"),
        ("e17-battery", "infra.run_guarded.mem_floor_gib.e17_battery"),
        ("member-masks", "infra.run_guarded.mem_floor_gib.member_masks"),
        ("s0-grid", "infra.run_guarded.mem_floor_gib.s0_grid"),
        ("power-study", "infra.run_guarded.mem_floor_gib.book_run"),
        ("book-smoke", "infra.run_guarded.mem_floor_gib.book_run"),
        ("book-run", "infra.run_guarded.mem_floor_gib.book_run"),
        ("segment-replay", "infra.run_guarded.mem_floor_gib.book_run"),
    ],
)
def test_each_mode_names_its_floor_key(mode: str, key: str) -> None:
    result = _bash(f"floor_key_for_mode {_q(mode)}")
    assert result.returncode == 0 and result.stdout.strip() == key


def test_an_unknown_mode_has_no_floor_key() -> None:
    assert _bash("floor_key_for_mode sweep").returncode == 1


@pytest.mark.parametrize("mode", ["dry-run", "record"])
def test_the_recorder_modes_read_the_recorder_floor(sweep: Sweep, mode: str) -> None:
    # The recorder builds the IC measure's panels (32.4 GiB peak): its own key gates it, the StepM key does not.
    args = ["--declared-n-looks", "2"] if mode == "record" else []
    assert (
        sweep.launch(
            mode, str(sweep.worktree), RUN_ID, *args, RECORDER_FLOOR_NOW="40", NLOOKS_NOW="2"
        ).returncode
        == 3
    )
    assert "need 40 GiB" in sweep.status_text() and not _jobs(sweep)
    passed = sweep.launch(mode, str(sweep.worktree), RUN_ID, *args, FLOOR_NOW="40", NLOOKS_NOW="2")
    assert passed.returncode == 0, sweep.status_text()


@pytest.mark.parametrize("mode", ["stepm-check", "battery"])
def test_the_stepm_modes_read_the_sweep_floor(sweep: Sweep, mode: str) -> None:
    job = ["out.json", "--seed-base", "7"] if mode == "stepm-check" else ["out.json"]
    assert sweep.launch(mode, str(sweep.worktree), "-", *job, FLOOR_NOW="40").returncode == 3
    assert "need 40 GiB" in sweep.status_text() and not _jobs(sweep)
    passed = sweep.launch(mode, str(sweep.worktree), "-", *job, RECORDER_FLOOR_NOW="40")
    assert passed.returncode == 0, sweep.status_text()


def test_a_check_reports_every_refusal_and_runs_nothing(sweep: Sweep) -> None:
    result = sweep.launch(
        "--check",
        "dry-run",
        str(sweep.worktree),
        RUN_ID,
        STUB_ENABLED="enabled",
        RECORDER_FLOOR_NOW="",
    )
    assert result.returncode != 0
    assert "is not disabled" in result.stdout and "is not an integer from 8 to 512" in result.stdout
    assert not _jobs(sweep)


@pytest.mark.parametrize("mode", ["dry-run", "record"])
def test_a_hold_that_lapsed_after_the_pin_gate_refuses_the_recorder(
    sweep: Sweep, mode: str
) -> None:
    """Todo 713: timers released and re-held since the pin gate pass the quiesced-now check, not this one."""
    event = "2026-11-30T23:05:09+00:00 host systemd[1]: Started a.timer"
    result = sweep.launch(mode, str(sweep.worktree), RUN_ID, STUB_UNIT_EVENTS=event)
    assert result.returncode == 3
    assert "journal entries for the blocking units" in sweep.status_text() and not _jobs(sweep)
    check = sweep.launch("--check", mode, str(sweep.worktree), RUN_ID, STUB_UNIT_EVENTS=event)
    assert check.returncode != 0 and "REFUSED: hold continuity: 1 journal entries" in check.stdout


def test_the_recorder_needs_no_capture_and_no_fresh_verdicts(sweep: Sweep) -> None:
    result = sweep.launch(
        "dry-run", str(sweep.worktree), RUN_ID, CAPTURE_RC="1", VERDICT_ROW="30 12857 12857"
    )
    assert result.returncode == 0, sweep.status_text()
    assert not [c for c in sweep.calls() if "ops_capture_delivered" in c]


def test_the_stored_batches_judge_names_both_keys() -> None:
    assert _bash(f"sweep_key_judge {_q('abc', 'abc')}").returncode == 0
    for run, wt, message in (
        ("", "abc", "records no code_key"),
        ("abc", "", "cannot compute rebuild_code_key"),
        ("a" * 64, "b" * 64, "not written under the code that reads them"),
    ):
        result = _bash(f"sweep_key_judge {_q(run, wt)}")
        assert result.returncode == 1 and message in result.stdout


def test_the_nlooks_judge_compares_the_declaration_with_the_derivation() -> None:
    assert _bash(f"sweep_nlooks_judge {_q('1808', '1808')}").returncode == 0
    for declared, derived, message in (
        ("1624", "1808", "declared n_looks 1624 != 1808"),
        ("x", "1808", "is not an integer"),
        ("1808", "", "cannot derive n_looks"),
    ):
        result = _bash(f"sweep_nlooks_judge {_q(declared, derived)}")
        assert result.returncode == 1 and message in result.stdout


def test_a_job_argument_value_is_read_after_its_flag() -> None:
    body = "job_arg_value --horizons --tf 1d --horizons 1,5 --declared-n-looks 554"
    assert _bash(body).stdout.strip() == "1,5"
    assert _bash("job_arg_value --features --tf 1d").stdout.strip() == ""
    assert _bash("job_arg_value --horizons --horizons=1,5 --tf 1d").stdout.strip() == "1,5"
    assert _bash("job_arg_value --horizons --horizons 1 --horizons 5").stdout.strip() == "5"


def test_a_recorder_on_batches_written_under_other_code_refuses_before_reading(
    sweep: Sweep,
) -> None:
    result = sweep.launch("record", str(sweep.worktree), RUN_ID, WT_KEY_NOW="key-2")
    assert result.returncode == 3, sweep.status_text()
    assert "not written under the code that reads them" in sweep.status_text()
    assert not _jobs(sweep)


def test_a_dry_run_on_batches_written_under_other_code_also_refuses(sweep: Sweep) -> None:
    result = sweep.launch("dry-run", str(sweep.worktree), RUN_ID, RUN_KEY_NOW="key-2")
    assert result.returncode == 3 and "stored batches" in sweep.status_text()
    assert not _jobs(sweep)


def test_a_declared_nlooks_that_differs_from_the_derivation_refuses_before_the_smoke(
    sweep: Sweep,
) -> None:
    result = sweep.launch(
        "record", str(sweep.worktree), RUN_ID, "--declared-n-looks", "1624", NLOOKS_NOW="1808"
    )
    assert result.returncode == 3, sweep.status_text()
    assert "declared n_looks 1624 != 1808" in sweep.status_text()
    assert not _jobs(sweep)


def test_a_declared_nlooks_equal_to_the_derivation_passes_the_tool_the_same_horizons(
    sweep: Sweep,
) -> None:
    result = sweep.launch(
        "record",
        str(sweep.worktree),
        RUN_ID,
        "--horizons",
        "1,5",
        "--declared-n-looks",
        "1808",
        NLOOKS_NOW="1808",
    )
    assert result.returncode == 0, sweep.status_text()
    tool = [c for c in sweep.calls() if "sweep_nlooks.py" in c]
    assert tool and "--tf 1d --json --horizons 1 5" in tool[0]
    assert len(_jobs(sweep)) == 1


def test_a_missing_declaration_skips_the_nlooks_precheck(sweep: Sweep) -> None:
    for args in ((), ("--features", "rsi_14")):
        result = sweep.launch("dry-run", str(sweep.worktree), RUN_ID, *args, NLOOKS_NOW="1808")
        assert result.returncode == 0, (args, sweep.status_text())
    assert not [c for c in sweep.calls() if "sweep_nlooks.py" in c]


def _record_subset(sweep: Sweep, declared: str, **env: str) -> subprocess.CompletedProcess[str]:
    args = ("--features", "rsi_14,adx_14", "--declared-n-looks", declared)
    return sweep.launch("record", str(sweep.worktree), RUN_ID, *args, **env)


def test_a_feature_subset_is_judged_on_the_subset_count_at_the_worktree_head(sweep: Sweep) -> None:
    result = _record_subset(sweep, "336")
    assert result.returncode == 0, sweep.status_text()
    tool = [c for c in sweep.calls() if "sweep_nlooks.py" in c]
    head = subprocess.check_output(
        ["git", "-C", str(sweep.worktree), "rev-parse", "HEAD"], text=True
    )
    assert (
        tool
        and f"--features rsi_14,adx_14 --resume-commit {head.strip()} --resume-run {RUN_ID}"
        in tool[0]
    )
    assert len(_jobs(sweep)) == 1


@pytest.mark.parametrize(
    ("declared", "env", "message"),
    [
        ("334", {}, "declared n_looks 334 != 336"),
        ("332", {"NEW_NOW": "332"}, "4 of 336 cells already recorded outside this record"),
    ],
)
def test_a_wrong_feature_subset_declaration_refuses_before_the_measurement(
    sweep: Sweep, declared: str, env: dict[str, str], message: str
) -> None:
    result = _record_subset(sweep, declared, **env)
    assert result.returncode == 3, sweep.status_text()
    assert message in sweep.status_text()
    assert not _jobs(sweep)


def test_a_failing_key_probe_a_failing_tool_and_an_empty_run_key_refuse_never_pass(
    sweep: Sweep,
) -> None:
    cases = (
        ({"WT_KEY_FAILS": "1"}, "cannot compute rebuild_code_key"),
        ({"RUN_KEY_NOW": ""}, "records no code_key"),
        ({"NLOOKS_FAILS": "1"}, "cannot derive n_looks"),
    )
    for env, message in cases:
        result = sweep.launch(
            "record", str(sweep.worktree), RUN_ID, "--declared-n-looks", "1808", **env
        )
        assert result.returncode == 3, (env, sweep.status_text())
        assert message in sweep.status_text(), env
    assert not _jobs(sweep)


# --- plan 2 T13: the battery head, the T17 heavy jobs, the book smoke and the counted book run ------------


def _stage_of(job: str) -> str:
    return job.split(" stage=")[1].split()[0]


def test_an_e17_battery_whose_head_check_refuses_never_starts(sweep: Sweep) -> None:
    result = sweep.launch(
        "e17-battery",
        str(sweep.worktree),
        "-",
        "out.json",
        "--battery",
        MULTI,
        "--battery-head",
        "abc123",
        CHECK_RC="1",
        CHECK_OUT="battery_code_key at HEAD aaa is not the key at the battery head bbb",
    )
    assert result.returncode == 3 and not _jobs(sweep)
    assert "battery head: battery_code_key at HEAD aaa is not the key" in sweep.status_text()


def test_an_undecided_head_check_refuses(sweep: Sweep) -> None:
    args = (
        "e17-battery",
        str(sweep.worktree),
        "-",
        "out.json",
        "--battery",
        MULTI,
        "--battery-head",
        "abc123",
    )
    assert sweep.launch(*args, CHECK_RC="2", CHECK_OUT="could not decide").returncode == 3
    assert "could not decide" in sweep.status_text() and not _jobs(sweep)


@pytest.mark.parametrize(
    ("mode", "module", "stage", "floor"),
    [
        ("member-masks", "scripts.ops.extract_member_masks", "member_masks", 28),
        ("s0-grid", "scripts.ops.build_s0_grid", "s0_grid", 16),
        ("power-study", "scripts.research.combined_features_power_study", "power_study", 24),
    ],
)
def test_the_t17_heavy_jobs_run_guarded_with_the_label_their_read_requires(
    sweep: Sweep, mode: str, module: str, stage: str, floor: int
) -> None:
    """The extractor and the grid producer refuse their database read unless GUARDED_STAGE is exactly their
    label (require_heavy_slot); they run in the batch worktree before it lands, so it need not be published.
    """
    _git(sweep.worktree, "commit", "-q", "--allow-empty", "-m", "batch, not on origin/main")
    result = sweep.launch(mode, str(sweep.worktree), "-", "--out", "o", STUB_ENABLED="enabled")
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert job.startswith(f"{sweep.worktree} -m {module} --out o stage=")
    assert _stage_of(job) == stage
    record = json.loads(Path(sweep.env["GUARDED_RUN_EXITS"]).read_text())
    assert record["stage"] == stage
    # the stub answers each mode's own key (migration 662) with a value no other key returns
    assert f"floor {floor} GiB" in sweep.status_text()


@pytest.mark.parametrize(
    "mode", ["member-masks", "s0-grid", "book-smoke", "book-run", "segment-replay"]
)
def test_the_plan2_modes_refuse_a_dirty_worktree(sweep: Sweep, mode: str, tmp_path: Path) -> None:
    (sweep.worktree / "f").write_text("changed")
    extra = (
        ["spec.yaml", str(tmp_path)] if mode in ("book-smoke", "book-run", "segment-replay") else []
    )
    extra += ["--run-id", "abc"] if mode == "segment-replay" else []
    assert sweep.launch(mode, str(sweep.worktree), "-", *extra).returncode == 3
    assert "uncommitted tracked changes" in sweep.status_text() and not _jobs(sweep)


@pytest.mark.parametrize(
    "mode",
    [
        "member-masks",
        "s0-grid",
        "book-smoke",
        "book-run",
        "segment-replay",
        "e17-battery",
        "stepm-check",
        "battery",
    ],
)
def test_the_runless_modes_take_no_run_id(sweep: Sweep, mode: str) -> None:
    result = sweep.launch(mode, str(sweep.worktree), RUN_ID)
    assert result.returncode == 3 and "takes - for its run id" in result.stdout
    assert not _jobs(sweep)


def test_the_book_smoke_runs_synthetic_on_one_worker_pinned_to_one_blas_thread(
    sweep: Sweep, tmp_path: Path
) -> None:
    panel = tmp_path / "panel"
    panel.mkdir()
    result = sweep.launch(
        "book-smoke",
        str(sweep.worktree),
        "-",
        "research/specs/book.yaml",
        str(panel),
        "--power-replicates",
        "2",
        "--mode",
        "real",
        "--workers",
        "8",
        OPENBLAS_NUM_THREADS="24",
    )
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    # the caller's --mode real and --workers 8 come before the launcher's, so argparse takes the launcher's
    assert job.startswith(
        f"{sweep.worktree} scripts/research/run_spec.py --power-replicates 2 --mode real --workers 8 "
        f"--spec research/specs/book.yaml --mode synthetic --book-smoke --panel {panel} "
        "--workers 1 stage=book_smoke "
    )
    assert job.endswith("blas=1,1,1")
    assert not [c for c in sweep.calls() if "book_launch_check" in c]  # synthetic: no bind to check


def test_the_book_smoke_reads_the_book_run_floor(sweep: Sweep, tmp_path: Path) -> None:
    args = ("book-smoke", str(sweep.worktree), "-", "spec.yaml", str(tmp_path))
    assert sweep.launch(*args, BOOK_FLOOR_NOW="40").returncode == 3
    assert "need 40 GiB" in sweep.status_text() and not _jobs(sweep)
    assert sweep.launch(*args, FLOOR_NOW="40", E17_FLOOR_NOW="40").returncode == 0


def test_the_book_run_appends_its_apr_workers_floor_and_store_pinned_to_one_blas_thread(
    sweep: Sweep, tmp_path: Path
) -> None:
    store = tmp_path / "store"
    store.mkdir()
    _git(sweep.worktree, "commit", "-q", "--allow-empty", "-m", "the bind commit, off origin/main")
    result = sweep.launch(
        "book-run",
        str(sweep.worktree),
        "-",
        "research/specs/book.yaml",
        str(store),
        "--mode",
        "synthetic",
        "--workers",
        "16",
        "--mem-floor-gib",
        "1",
        RUNNER_WORKERS_NOW="7",  # the shared key, never the book run's (review B7)
        BOOK_WORKERS_NOW="3",
        BOOK_FLOOR_NOW="24",
        MKL_NUM_THREADS="8",
    )
    assert result.returncode == 0, sweep.status_text()
    (check,) = [c for c in sweep.calls() if "book_launch_check" in c]
    assert check == (
        f"{sweep.worktree} -m scripts.ops.book_launch_check book-run research/specs/book.yaml"
    )
    (job,) = _jobs(sweep)
    assert job.startswith(
        f"{sweep.worktree} scripts/research/run_spec.py --mode synthetic --workers 16 --mem-floor-gib 1 "
        f"--spec research/specs/book.yaml --mode real --workers 3 --member-store-dir {store} "
        "--mem-floor-gib 24 stage=book_run "
    )
    assert job.endswith("blas=1,1,1")
    assert (
        "workers 3" in sweep.status_text()
        and "book research/specs/book.yaml" in sweep.status_text()
    )


def test_the_segment_replay_runs_the_replay_script_under_the_book_run_floor_and_pins(
    sweep: Sweep, tmp_path: Path
) -> None:
    work = tmp_path / "work"
    work.mkdir()
    _git(sweep.worktree, "commit", "-q", "--allow-empty", "-m", "the replay commit")
    args = ("segment-replay", str(sweep.worktree), "-", "research/specs/book.yaml", str(work))
    assert sweep.launch(*args, "--run-id", "abc").returncode == 3  # no replay script there
    script = sweep.worktree / "scripts/research/replay_segment_table.py"
    script.parent.mkdir(parents=True, exist_ok=True)
    script.write_text("")
    _git(sweep.worktree, "add", "-A")
    _git(sweep.worktree, "commit", "-q", "-m", "replay files")
    assert sweep.launch(*args).returncode == 3  # no --run-id
    result = sweep.launch(*args, "--run-id", "abc", BOOK_FLOOR_NOW="24", MKL_NUM_THREADS="8")
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert job.startswith(
        f"{sweep.worktree} scripts/research/replay_segment_table.py --run-id abc "
        f"--spec research/specs/book.yaml --work-dir {work} stage=segment_replay "
    )
    assert job.endswith("blas=1,1,1")
    assert not [c for c in sweep.calls() if "book_launch_check" in c]
    assert sweep.launch(*args, "--work-dir", "/x").returncode == 3


@pytest.mark.parametrize(
    "refusal",
    [
        "HEAD's parents ['abc'] are not the certificate's commit def alone",
        "the bind commit changes more than the certificate and pass records: ['src/x.py']",
        "the working fingerprint is not the certificate's code",
        "family combined_features: no recorded E17 battery pass",
        "book b: power.signal_share 0.123 is the smoke-only value (R16)",
        "book b: power.signal_share 0.3 is not T18's 0.25",
    ],
)
def test_a_book_run_the_check_refuses_never_starts(
    sweep: Sweep, tmp_path: Path, refusal: str
) -> None:
    result = sweep.launch(
        "book-run",
        str(sweep.worktree),
        "-",
        "s.yaml",
        str(tmp_path),
        CHECK_RC="1",
        CHECK_OUT=refusal,
    )
    assert result.returncode == 3 and not _jobs(sweep)
    assert f"book run: {refusal}" in sweep.status_text()


@pytest.mark.parametrize(
    ("free_kb", "floor_kb", "message"),
    [
        ("209715200", "209715200", ""),
        ("209715199", "209715200", "only 200.00 GiB free under the store, need 200 GiB\n"),
        ("", "8388608", "only 0.00 GiB free under the store, need 8 GiB\n"),
    ],
)
def test_the_disk_floor_judge(free_kb: str, floor_kb: str, message: str) -> None:
    result = _bash(f"disk_floor_judge {_q(free_kb)} {floor_kb}")
    assert (result.returncode == 0, result.stdout) == (not message, message)


def test_a_book_run_below_its_disk_floor_never_starts(sweep: Sweep, tmp_path: Path) -> None:
    args = ("book-run", str(sweep.worktree), "-", "s.yaml", str(tmp_path))
    assert sweep.launch(*args, DF_AVAIL_KB="104857600").returncode == 3  # 100 GiB free
    assert "disk: only 100.00 GiB free under the store, need 200 GiB" in sweep.status_text()
    assert not _jobs(sweep)
    assert sweep.launch(*args, DF_AVAIL_KB="209715200").returncode == 0  # exactly the floor


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("7", "infra.run_guarded.disk_floor_gib.book_run is not an integer from 8 to 512 in APR"),
        ("", "infra.run_guarded.disk_floor_gib.book_run is not an integer from 8 to 512 in APR"),
    ],
)
def test_a_book_run_with_an_unusable_disk_floor_never_starts(
    sweep: Sweep, tmp_path: Path, value: str, message: str
) -> None:
    args = ("book-run", str(sweep.worktree), "-", "s.yaml", str(tmp_path))
    assert sweep.launch(*args, DISK_FLOOR_NOW=value).returncode == 3
    assert message in sweep.status_text() and not _jobs(sweep)


def test_the_book_smoke_reads_no_disk_floor(sweep: Sweep, tmp_path: Path) -> None:
    args = ("book-smoke", str(sweep.worktree), "-", "spec.yaml", str(tmp_path))
    assert sweep.launch(*args, DF_AVAIL_KB="0").returncode == 0


def test_a_book_run_without_its_store_refuses(sweep: Sweep, tmp_path: Path) -> None:
    assert sweep.launch("book-run", str(sweep.worktree), "-", "s.yaml").returncode == 3
    assert "book-run needs <book_spec> and <store_dir>" in sweep.status_text()
    missing = tmp_path / "none"
    assert (
        sweep.launch("book-run", str(sweep.worktree), "-", "s.yaml", str(missing)).returncode == 3
    )
    assert f"no store directory '{missing}'" in sweep.status_text() and not _jobs(sweep)


@pytest.mark.parametrize("value", ["0", "40", "x"])
def test_a_book_run_worker_count_outside_its_bounds_refuses(
    sweep: Sweep, tmp_path: Path, value: str
) -> None:
    args = ("book-run", str(sweep.worktree), "-", "s.yaml", str(tmp_path))
    assert sweep.launch(*args, BOOK_WORKERS_NOW=value).returncode == 3
    assert "infra.research_runner.workers.book_run" in sweep.status_text() and not _jobs(sweep)


def test_a_book_run_floor_outside_its_bounds_refuses(sweep: Sweep, tmp_path: Path) -> None:
    args = ("book-run", str(sweep.worktree), "-", "s.yaml", str(tmp_path))
    assert sweep.launch(*args, BOOK_FLOOR_NOW="4").returncode == 3
    assert "mem_floor_gib.book_run is not an integer from 8 to 512" in sweep.status_text()
    assert not _jobs(sweep)


def test_a_book_run_check_reports_every_refusal_and_runs_nothing(
    sweep: Sweep, tmp_path: Path
) -> None:
    result = sweep.launch(
        "--check",
        "book-run",
        str(sweep.worktree),
        "-",
        "s.yaml",
        str(tmp_path / "none"),
        CHECK_RC="1",
        CHECK_OUT="the working fingerprint is not the certificate's code",
        BOOK_WORKERS_NOW="0",
    )
    assert result.returncode != 0 and not _jobs(sweep)
    assert "REFUSED: no store directory" in result.stdout
    assert "REFUSED: book run: the working fingerprint" in result.stdout
    assert "REFUSED: infra.research_runner.workers.book_run '0'" in result.stdout


@pytest.mark.parametrize(
    ("mode", "stage"),
    [
        ("dry-run", "ic_sweep_dry_run"),
        ("e17-battery", "ic_sweep_e17_battery"),
        ("member-masks", extract_member_masks.GUARDED_STAGE),  # the label its read requires
        ("s0-grid", build_s0_grid.GUARDED_STAGE),
        ("power-study", combined_features_power_study.GUARDED_STAGE),
        ("book-smoke", "book_smoke"),
        ("book-run", book_launch_check.GUARDED_STAGE),  # run_spec refuses a counted run without it
    ],
)
def test_each_mode_names_its_stage_label(mode: str, stage: str) -> None:
    result = _bash(f"stage_for_mode {_q(mode)}")
    assert result.returncode == 0 and result.stdout.strip() == stage


@pytest.mark.parametrize(
    "head_args",
    [
        (),
        ("--battery-head",),
        ("--battery-head", ""),
        ("--battery-head", "a", "--battery-head", "b"),
    ],
)
def test_a_battery_head_absent_empty_or_repeated_refuses(
    sweep: Sweep, head_args: tuple[str, ...]
) -> None:
    result = sweep.launch(
        "e17-battery", str(sweep.worktree), "-", "out.json", "--battery", MULTI, *head_args
    )
    assert result.returncode == 3 and not _jobs(sweep)
    assert "e17-battery needs --battery-head <sha> once" in sweep.status_text()


@pytest.mark.parametrize("mode", ["book-smoke", "book-run"])
@pytest.mark.parametrize(
    "arg",
    ["--spec", "--spec=other.yaml", "--dsn", "--dsn=postgresql://x", "--panel", "--snapshot"],
)
def test_a_book_mode_refuses_a_callers_spec_database_or_panel(
    sweep: Sweep, tmp_path: Path, mode: str, arg: str
) -> None:
    """The judged spec is the one that runs: a caller's --spec, --dsn, --panel or --snapshot
    never reaches run_spec (a given snapshot is outside the pre-ledger shape bound, review B3)."""
    result = sweep.launch(mode, str(sweep.worktree), "-", "s.yaml", str(tmp_path), arg, "x")
    assert result.returncode == 3 and not _jobs(sweep)
    assert f"{mode}: the caller may not pass {arg.split('=')[0]}" in sweep.status_text()


@pytest.mark.parametrize(
    "args", [(), ("--battery", "src.intelligence.research.null_battery_seasonality")]
)
def test_another_battery_runs_guarded_without_a_head(sweep: Sweep, args: tuple[str, ...]) -> None:
    result = sweep.launch("e17-battery", str(sweep.worktree), "-", "out.json", *args)
    assert result.returncode == 0, sweep.status_text()
    (job,) = _jobs(sweep)
    assert job.endswith("blas=1,1,1")
    assert not [c for c in sweep.calls() if "book_launch_check" in c]


@pytest.mark.parametrize(
    ("args", "why"),
    [
        (("--battery-head", "abc123"), "--battery-head applies to the combined battery only"),
        (("--batt", MULTI), "spell --battery in full"),
        ((f"--b={MULTI}",), "spell --battery in full"),
        (("--battery", "x", "--battery", MULTI), "e17-battery needs --battery-head <sha> once"),
    ],
)
def test_the_head_rule_cannot_be_sidestepped(sweep: Sweep, args, why: str) -> None:
    result = sweep.launch("e17-battery", str(sweep.worktree), "-", "out.json", *args)
    assert result.returncode == 3 and not _jobs(sweep)
    assert why in sweep.status_text()


def test_the_launchers_combined_battery_name_is_the_checkers() -> None:
    assert f"COMBINED_BATTERY={MULTI}" in SCRIPT.read_text()
    assert book_launch_check.BATTERY_MODULE == MULTI


def _battery(sweep: Sweep, *lead: str, **env: str) -> subprocess.CompletedProcess[str]:
    return sweep.launch(*lead, "battery", str(sweep.worktree), "-", "r.json", "--sims", "10", **env)


def _refused_record(sweep: Sweep) -> dict[str, str]:
    record = sweep.worktree / "r.json"
    record.write_text("old")
    record.with_suffix(".partial.jsonl").write_text("old cells")
    return {"REUSE_OUT": f"{record}\nbattery ran on different StepM code\nbattery fwer differs"}


def test_an_accepted_record_is_reused_and_no_battery_starts(sweep: Sweep) -> None:
    record = sweep.worktree / "r.json"
    record.write_text("{}")
    # a cold host would refuse a job (no memory, no memtester record): a reuse starts none
    (sweep.repo.parent / "meminfo").write_text("MemAvailable:   1024 kB\n")
    result = _battery(sweep, REUSE_RC="0", REUSE_OUT=f"{record}\nselect_books accepts it")
    assert result.returncode == 0, sweep.status_text()
    assert not _jobs(sweep) and record.read_text() == "{}"
    text = sweep.status_text()
    assert f"battery reuse: record {record} sha256 44136fa355b3678a" in text
    assert "select_books accepts it" in text and "reused, no job started" in text
    judge = [c for c in sweep.calls() if "battery_reuse" in c]
    assert judge == [f"{sweep.worktree} battery_reuse PYTHONPATH={sweep.worktree}"]


def test_a_refused_record_is_logged_moved_aside_and_the_battery_runs(sweep: Sweep) -> None:
    env = _refused_record(sweep)
    result = _battery(sweep, **env)
    assert result.returncode == 0, sweep.status_text()
    assert len(_jobs(sweep)) == 1
    assert "battery ran on different StepM code; battery fwer differs" in sweep.status_text()
    (aside,) = sweep.worktree.glob("r.refused.*.json")
    assert aside.read_text() == "old" and not (sweep.worktree / "r.json").exists()
    (cells,) = sweep.worktree.glob("r.partial.refused.*.jsonl")
    assert cells.read_text() == "old cells"


@pytest.mark.parametrize(
    ("rc", "message"),
    [
        ("11", "failed on this code and APR"),
        ("1", "battery reuse judge exit 1"),
    ],
)
def test_a_failed_record_or_a_judge_error_refuses_and_keeps_the_record(
    sweep: Sweep, rc: str, message: str
) -> None:
    env = _refused_record(sweep)
    result = _battery(sweep, REUSE_RC=rc, **env)
    assert result.returncode == 3 and message in sweep.status_text()
    assert not _jobs(sweep) and (sweep.worktree / "r.json").read_text() == "old"


@pytest.mark.parametrize(("rc", "word"), [("0", "(would reuse)"), ("10", "battery would run")])
def test_check_reports_the_reuse_verdict_and_moves_nothing(
    sweep: Sweep, rc: str, word: str
) -> None:
    env = _refused_record(sweep)
    result = _battery(sweep, "--check", REUSE_RC=rc, **env)
    assert result.returncode == 0, result.stdout
    assert word in result.stdout
    assert not _jobs(sweep) and (sweep.worktree / "r.json").read_text() == "old"

"""The guarded launchers' untested branches, against stub psql, systemctl, pgrep, journalctl, cat and python.

`host_gate` (every refusal and the pass), `verdict_preflight` (stale count, capture not delivered, query
failure), `hold_continuity_gate` (todo 713: the pass and each unproven hold) and `corpus_pilot.sh` (the
`--resume` commit check, the run's hold kept on every pilot exit (todo 718), and the failure paths before
the pilot step that must release a hold the launch took). The scripts are copied into a
temporary repo so their status file, scratch directory and worktrees are private; nothing real is read.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts" / "ops"
RUN_ID = "11111111-2222-3333-4444-555555555555"
BLOCK2_COMMIT = "48a65742d44e5357b181a042d495c4d38a6d946f"  # the pin of a block 2 comparison line
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}

_STUBS = {
    # the user scope: run the command after `--` in place, with the --setenv pairs exported; no command is a probe
    "systemd-run": """#!/bin/sh
[ "${SYSTEMD_RUN_RC:-0}" = 0 ] || exit "$SYSTEMD_RUN_RC"
[ -z "${STUB_SCOPE_RECORD:-}" ] || { echo "systemd-run $*" >> "$STUB_LOG"; exit 0; }
while [ $# -gt 0 ] && [ "$1" != "--" ]; do
  case "$1" in --setenv=*) export "${1#--setenv=}";; esac
  shift
done
[ $# -gt 0 ] || exit 0
shift
exec "$@"
""",
    "python": """#!/bin/sh
echo "$*" >> "$STUB_LOG"
case "$*" in
  *db_contention*) [ -n "${STUB_DB_CONTENTION:-}" ] || exit 0
                   printf '%s\n' "$STUB_DB_CONTENTION" "pid 4242 (bg, 192.0.2.11:5100) active 7200s: SELECT l.symbol"
                   exit "${STUB_DB_CONTENTION_RC:-1}";;
  *--check*) echo "corpus_rerun check output"; exit "${CHECK_RC:-0}";;
  *--quiesce*) exit "${QUIESCE_RC:-0}";;
  *--release*) exit "${RELEASE_RC:-0}";;
  *--new-run*) [ "${NEWRUN_RC:-0}" = 0 ] || { echo "new-run failed"; exit "$NEWRUN_RC"; }
               echo "${NEWRUN_OUT-created run $STUB_RUN_ID}"; exit 0;;
  *"--through pilot"*) sleep 0.6; exit "${PILOT_RC:-0}";;
  *ops_capture_delivered*) if [ "${CAPTURE_RC:-0}" = 0 ]; then echo "capture delivered"; else
                             echo "wait for the nightly capture: 2026-11-25 missing"; exit "$CAPTURE_RC"; fi; exit 0;;
  *rebuild_code_key*) echo "key read in $PWD" >> "$STUB_LOG"; echo "${STUB_KEY:-0f593f92f8b4aaaa}"; exit 0;;
esac
exec /usr/bin/python3 "$@"
""",
    "psql": """#!/bin/sh
case "$*" in
  *pin_gate_completed*) [ -z "${PIN_QUERY_FAIL:-}" ] || exit 1; echo "${PIN_DONE-1}";;
  *"step = 'pin_gate'"*) echo "psql $*" | tr '\n' ' ' >> "$STUB_LOG"; echo >> "$STUB_LOG"; [ -z "${HOLD_FAIL:-}" ] || exit 1
                         echo "${HOLD_ROW-1796016285 0 0}";;
  *jsonb_array_elements_text*) printf '%s\n' ${PINNED_TIMERS-a.timer b.timer};;
  *blocking_timers*) echo '["a.timer","b.timer"]';;
  *feature_factory.workers*) echo "${WORKERS_NOW:-8}|1|32";;
  *feature_block_columns*) echo "${WIDTH_NOW:-16}";;
  *mem_floor_gib.pilot*) echo "${PILOT_FLOOR_NOW:-40}";;
  *"select code_commit"*) echo "$RECORDED_COMMIT";;
  *bar_integrity*) [ "${PSQL_VERDICT_FAIL:-0}" = 1 ] && exit 1; echo "${VERDICT_ROW-30 0 100}";;
esac
""",
    "systemctl": """#!/bin/sh
[ "$1" = is-enabled ] && { echo "${STUB_ENABLED-disabled}"; exit 0; }
case "$1 $3" in
  "show LoadState") echo loaded;;
  "show Triggers") echo "${5%.timer}.service";;
  "is-active "*) echo inactive;;
esac
""",
    "pgrep": """#!/bin/sh
case "$1" in
  -x) [ "${STUB_MEMTESTER:-0}" = 1 ];;
  *) [ "${STUB_HEAVY:-0}" = 1 ];;
esac
""",
    "journalctl": """#!/bin/sh
[ -n "$STUB_NO_JOURNAL" ] && exit 0
case "$*" in
  *--until*) [ -z "${STUB_JOURNAL_FAIL:-}" ] || exit 1
             echo "${STUB_JOURNAL_BEFORE-1796016000.000000 host systemd[1]: an entry before the pin gate}"; exit 0;;
  *" -u "*) echo "$*" >> "$STUB_LOG"; [ -z "${STUB_UNIT_READ_FAIL:-}" ] || { echo "journal unreadable"; exit 1; }
            [ -z "${STUB_UNIT_EVENTS:-}" ] || echo "$STUB_UNIT_EVENTS"; exit 0;;
esac
echo "${STUB_JOURNAL:-kernel: all quiet}"
""",
    "cat": """#!/bin/sh
if [ "$1" = /proc/sys/kernel/tainted ]; then echo "${STUB_TAINTED:-0}"; exit 0; fi
exec /bin/cat "$@"
""",
}


def _git(path: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(path), *args],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, **GIT_ENV},
    )
    return done.stdout.strip()


def _commit(path: Path) -> str:
    path.mkdir(parents=True, exist_ok=True)
    _git(path, "init", "-q", "-b", "main")
    (path / "f").write_text("x")
    _git(path, "add", "f")
    _git(path, "commit", "-q", "-m", "c")
    return _git(path, "rev-parse", "HEAD")


class Lab:
    """A private repo copy of the launcher scripts, stubs on PATH, a fake hwmon tree and meminfo."""

    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path
        self.repo = tmp_path / "repo"
        ops = self.repo / "scripts" / "ops"
        ops.mkdir(parents=True)
        for name in (
            "guarded_run_common.sh",
            "corpus_pilot.sh",
            "ic_measure_launch.sh",
            "family10_launch.sh",
            "family10_block2_rerun.sh",
        ):
            shutil.copy(SCRIPTS / name, ops / name)
        (self.repo / "tools").mkdir()
        shutil.copy(SCRIPTS.parents[1] / "tools" / "run_resource.sh", self.repo / "tools")
        (self.repo / ".venv" / "bin").mkdir(parents=True)
        self.stubs = tmp_path / "bin"
        self.stubs.mkdir()
        for name, text in _STUBS.items():
            target = (
                self.repo / ".venv" / "bin" / "python" if name == "python" else self.stubs / name
            )
            target.write_text(text)
            target.chmod(0o755)
        for index in (0, 1):
            sensor = tmp_path / "hw" / f"hwmon{index}"
            sensor.mkdir(parents=True)
            (sensor / "name").write_text("spd5118\n")
            (sensor / "temp1_input").write_text("40000\n")
        (tmp_path / "meminfo").write_text("MemAvailable:   67108864 kB\n")
        self.scratch = self.repo / "logs" / "guarded_run"
        self.scratch.mkdir(parents=True)
        (self.scratch / "memtester_clean").write_text("ok\n")
        self.status = self.repo / "logs" / "family10_run_status.txt"
        self.status.write_text(f"block2 compare: IDENTICAL [] commit={BLOCK2_COMMIT}\n")
        scope = tmp_path / "cg" / "scope"  # the fake cgroup the stubbed user scope "creates"
        scope.mkdir(parents=True)
        (scope / "memory.peak").write_text("1048576\n")
        (scope / "memory.events").write_text("oom_kill 0\n")
        (scope / "cgroup.procs").write_text("")
        (tmp_path / "textfile").mkdir()
        self.log = tmp_path / "stub.log"
        self.log.write_text("")
        self.env = {
            "PATH": f"{self.stubs}:/usr/bin:/bin",
            "STUB_LOG": str(self.log),
            "STUB_RUN_ID": RUN_ID,
            "DIMM_HWMON_ROOT": str(tmp_path / "hw"),
            "MEMINFO": str(tmp_path / "meminfo"),
            "CGROUP_ROOT": str(tmp_path / "cg"),
            "RUN_RESOURCE_CGROUP": "/scope",
            "TEXTFILE_DIR": str(tmp_path / "textfile"),
            "NOW_H": "12",
            "POLL_S": "0.1",
            "GUARDED_RUN_EXITS": str(
                tmp_path / "harness" / "run_exits.jsonl"
            ),  # never a real checkout's
            **GIT_ENV,
        }

    def run(self, body: str = "", script: str = "", **env: str) -> subprocess.CompletedProcess[str]:
        command = (
            ["bash", str(self.repo / "scripts" / "ops" / script)]
            if script
            else ["bash", "-c", f'source "{self.repo}/scripts/ops/guarded_run_common.sh"; {body}']
        )
        return subprocess.run(
            command,
            env={**self.env, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def status_text(self) -> str:
        return self.status.read_text()

    def calls(self) -> list[str]:
        return self.log.read_text().splitlines()


@pytest.fixture
def lab(tmp_path: Path) -> Lab:
    return Lab(tmp_path)


# ---------------------------------------------------------------------------------------------
# host_gate
# ---------------------------------------------------------------------------------------------


def test_host_gate_passes_on_a_healthy_host(lab: Lab) -> None:
    result = lab.run("host_gate; echo PASS")
    assert result.returncode == 0, lab.status_text()
    assert "PASS" in result.stdout


def test_host_gate_refuses_without_the_memtester_record(lab: Lab) -> None:
    (lab.scratch / "memtester_clean").unlink()
    assert lab.run("host_gate").returncode == 3
    assert "no memtester_clean file" in lab.status_text()


def test_host_gate_refuses_while_memtester_runs(lab: Lab) -> None:
    assert lab.run("host_gate", STUB_MEMTESTER="1").returncode == 3
    assert "memtester still running" in lab.status_text()


def test_host_gate_refuses_while_another_heavy_job_is_live(lab: Lab) -> None:
    assert lab.run("host_gate", STUB_HEAVY="1").returncode == 3
    assert "another heavy job is live" in lab.status_text()


def test_host_gate_refuses_a_long_foreign_database_backend(lab: Lab) -> None:
    result = lab.run("host_gate", STUB_DB_CONTENTION="1 client backends active over 600s")
    assert result.returncode == 3
    status = lab.status_text()
    assert "ABORT database contention (todo 706, exit 1)" in status
    assert "pid 4242 (bg, 192.0.2.11:5100) active 7200s: SELECT l.symbol" in status


def test_host_gate_refuses_when_the_database_probe_cannot_judge(lab: Lab) -> None:
    result = lab.run(
        "host_gate", STUB_DB_CONTENTION="db_contention cannot judge", STUB_DB_CONTENTION_RC="2"
    )
    assert result.returncode == 3
    assert "database contention (todo 706, exit 2)" in lab.status_text()


def test_host_gate_refuses_a_tainted_kernel(lab: Lab) -> None:
    assert lab.run("host_gate", STUB_TAINTED="4096").returncode == 3
    assert "kernel tainted: 4096" in lab.status_text()


@pytest.mark.parametrize(
    "signature",
    [
        "segfault at 0",
        # one page away from sp; in sp's page but a read (error 4) or a write to a present page (error 7);
        # and no error code at all: none is an overflow
        "bash[1]: segfault at 7fff055b5e40 ip 00005d02bbb56bdf sp 00007fff055b6e40 error 6 in bash",
        "bash[1]: segfault at 7fff055b5e40 ip 00005d02bbb56bdf sp 00007fff055b5e48 error 4 in bash",
        "bash[1]: segfault at 7fff055b5e40 ip 00005d02bbb56bdf sp 00007fff055b5e48 error 7 in bash",
        "bash[1]: segfault at 7fff055b5e40 ip 00005d02bbb56bdf sp 00007fff055b5e48",
        "BUG: Bad page state",
        "Bad swap file entry",
        "general protection fault",
    ],
)
def test_host_gate_refuses_a_kernel_memory_fault_signature(lab: Lab, signature: str) -> None:
    assert lab.run("host_gate", STUB_JOURNAL=f"kernel: {signature}").returncode == 3
    assert "memory-fault signatures" in lab.status_text()


STACK_OVERFLOW = "bash[2953915]: segfault at 7fff055b5e40 ip 00005d02bbb56bdf sp 00007fff055b5e40 error 6 in bash"
# 2026-11-28 18:15Z: the write lands 0x60 above sp, in the same unmapped page
STACK_OVERFLOW_IN_PAGE = "bash[3685381]: segfault at 7ffd7bdef910 ip 000058e8dbddb4aa sp 00007ffd7bdef8b0 error 6 in bash"


# a push from sp lands just below it, still in sp's page
STACK_OVERFLOW_BELOW_SP = (
    "bash[1]: segfault at 7ffd7bdef8a8 ip 000058e8dbddb4aa sp 00007ffd7bdef8b0 error 6 in bash"
)


@pytest.mark.parametrize(
    "overflow", [STACK_OVERFLOW, STACK_OVERFLOW_IN_PAGE, STACK_OVERFLOW_BELOW_SP]
)
def test_host_gate_discloses_and_ignores_a_stack_overflow_segfault(lab: Lab, overflow: str) -> None:
    assert (
        lab.run("host_gate; echo PASS", STUB_JOURNAL=f"kernel: {overflow}").returncode == 0
    ), lab.status_text()
    assert f"ignored stack-overflow segfault: kernel: {overflow}" in lab.status_text()


def test_host_gate_refuses_a_stack_overflow_beside_a_real_fault(lab: Lab) -> None:
    journal = f"kernel: {STACK_OVERFLOW}\nkernel: bash[1]: segfault at 10 ip 0000 sp 7fff0000 error 4 in bash"
    assert lab.run("host_gate", STUB_JOURNAL=journal).returncode == 3
    assert "memory-fault signatures" in lab.status_text()


def test_host_gate_refuses_an_unreadable_kernel_log(lab: Lab) -> None:
    assert lab.run("host_gate", STUB_NO_JOURNAL="1").returncode == 3
    assert "kernel log unreadable" in lab.status_text()


def test_host_gate_refuses_with_one_dimm_sensor(lab: Lab) -> None:
    (lab.root / "hw" / "hwmon1" / "temp1_input").unlink()
    assert lab.run("host_gate").returncode == 3
    assert "expected 2 spd5118 sensors, found 1" in lab.status_text()


def test_host_gate_refuses_a_warm_dimm(lab: Lab) -> None:
    (lab.root / "hw" / "hwmon0" / "temp1_input").write_text("76000\n")
    assert lab.run("host_gate").returncode == 3
    assert "DIMM at 76C, gate 75C" in lab.status_text()


def test_host_gate_accepts_a_dimm_at_the_gate(lab: Lab) -> None:
    (lab.root / "hw" / "hwmon0" / "temp1_input").write_text("75000\n")
    assert lab.run("host_gate; echo PASS").returncode == 0


def test_host_gate_refuses_low_memory(lab: Lab) -> None:
    (lab.root / "meminfo").write_text("MemAvailable:   1048576 kB\n")
    assert lab.run("host_gate").returncode == 3
    assert "GiB available" in lab.status_text()


# ---------------------------------------------------------------------------------------------
# verdict_preflight
# ---------------------------------------------------------------------------------------------


def test_verdict_preflight_passes_when_no_verdict_is_stale(lab: Lab) -> None:
    result = lab.run("verdict_preflight; echo PASS")
    assert result.returncode == 0, lab.status_text()


def test_verdict_preflight_refuses_stale_member_verdicts(lab: Lab) -> None:
    assert lab.run("verdict_preflight", VERDICT_ROW="30 91 12857").returncode == 3
    text = lab.status_text()
    assert "91 of 12857 member 1d verdicts are older than 30 h" in text
    assert "ops_member_verdicts_1d.py --apply" in text


def test_verdict_preflight_refuses_before_the_capture_is_delivered(lab: Lab) -> None:
    assert lab.run("verdict_preflight", CAPTURE_RC="1").returncode == 3
    assert "wait for the nightly capture" in lab.status_text()
    assert not any(
        "bar_integrity" in c for c in lab.calls()
    )  # refused first, before any verdict read


def test_verdict_preflight_refuses_when_the_query_fails(lab: Lab) -> None:
    assert lab.run("verdict_preflight", PSQL_VERDICT_FAIL="1").returncode == 3
    assert "verdict preflight query failed" in lab.status_text()


def test_verdict_preflight_refuses_when_the_query_reads_nothing(lab: Lab) -> None:
    assert lab.run("verdict_preflight", VERDICT_ROW="").returncode == 3
    assert "verdict preflight read nothing" in lab.status_text()


# ---------------------------------------------------------------------------------------------
# corpus_pilot.sh
# ---------------------------------------------------------------------------------------------


def _pilot(lab: Lab, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["bash", str(lab.repo / "scripts" / "ops" / "corpus_pilot.sh"), *args],
        env={**lab.env, **env},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def _calls_with(lab: Lab, needle: str) -> list[str]:
    return [c for c in lab.calls() if needle in c]


def _run_worktree(lab: Lab) -> str:
    """The run's worktree, a git repo whose HEAD is returned."""
    return _commit(lab.root / f"repo-corpus-run-{RUN_ID}")


def test_resume_refuses_when_the_worktree_head_is_not_the_recorded_commit(lab: Lab) -> None:
    _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT="deadbeef" * 5)
    assert result.returncode == 3
    assert "is not the run's recorded code_commit" in lab.status_text()
    assert not _calls_with(lab, "--through pilot")


def test_resume_keeps_the_run_hold_after_a_clean_pilot(lab: Lab) -> None:
    # Todo 718: the hold belongs to the run from its pin gate on; a release here would lapse it and
    # every later step (stage, sweep, IC measure) would refuse the run.
    head = _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, PILOT_RC="0")
    assert result.returncode == 0, lab.status_text()
    assert _calls_with(lab, f"--run-id {RUN_ID} --through pilot")
    assert not _calls_with(lab, "--release")
    assert f"timers held by run {RUN_ID} (pilot exit=0)" in lab.status_text()


def test_resume_holds_the_timers_when_the_pilot_fails(lab: Lab) -> None:
    head = _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, PILOT_RC="1")
    assert result.returncode == 1
    assert not _calls_with(lab, "--release")
    assert f"timers held by run {RUN_ID} (pilot exit=1)" in lab.status_text()


def test_resume_quiesces_before_the_pilot(lab: Lab) -> None:
    # A gate refusal may have released the timers; the resumed pin gate needs them quiet.
    head = _run_worktree(lab)
    _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, PILOT_RC="0")
    steps = [
        c.split("corpus_rerun ")[-1].split()[0] for c in lab.calls() if "services.corpus_rerun" in c
    ]
    assert steps == ["--quiesce", "--run-id"]


def test_resume_after_a_released_gate_refusal_releases_its_own_hold_on_a_second_refusal(
    lab: Lab,
) -> None:
    head = _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, PILOT_RC="1", PIN_DONE="0")
    assert result.returncode == 1
    assert len(_calls_with(lab, "--release")) == 1
    assert f"run {RUN_ID} has no completed pin gate" in lab.status_text()


def test_resume_inside_the_runs_own_hold_never_releases_it(lab: Lab) -> None:
    # A resume after a held failure finds the run's quiesce record: the hold predates the launch.
    head = _run_worktree(lab)
    _prior_hold(lab)
    _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, PILOT_RC="1", PIN_DONE="0")
    assert not _calls_with(lab, "--release")
    assert "timers held: the hold predates this launch" in lab.status_text()


def test_resume_refuses_without_a_worktree(lab: Lab) -> None:
    result = _pilot(lab, "--resume", RUN_ID)
    assert result.returncode == 3
    assert "no worktree" in lab.status_text()


def test_resume_refuses_a_run_id_that_is_not_a_uuid(lab: Lab) -> None:
    (lab.root / "repo-corpus-run-not-a-uuid").mkdir()
    result = _pilot(lab, "--resume", "not-a-uuid")
    assert result.returncode == 3
    assert "is not a uuid" in lab.status_text()


def test_resume_refuses_a_run_the_database_does_not_know(lab: Lab) -> None:
    _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT="")
    assert result.returncode == 3
    assert "no corpus_run row" in lab.status_text()


def _new_run_lab(lab: Lab) -> None:
    """A repo with an origin to fast-forward from, and the worktree the new run will use."""
    origin = lab.root / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    _commit(lab.repo)
    _git(lab.repo, "remote", "add", "origin", str(origin))
    _git(lab.repo, "push", "-q", "-u", "origin", "main")
    _run_worktree(lab)


def _new_run(lab: Lab, **env: str) -> subprocess.CompletedProcess[str]:
    _new_run_lab(lab)
    return _pilot(lab, "0f593f92f8b4", **env)


def test_new_run_walks_quiesce_new_run_pilot_and_keeps_the_hold(lab: Lab) -> None:
    result = _new_run(lab, PILOT_RC="0")
    assert result.returncode == 0, lab.status_text()
    steps = [
        c.split("corpus_rerun ")[-1].split()[0] for c in lab.calls() if "services.corpus_rerun" in c
    ]
    assert steps == ["--quiesce", "--new-run", "--run-id"]


def _prior_hold(lab: Lab) -> None:
    """An earlier window's hold: the quiesce record already exists when the launcher starts."""
    (lab.repo / "logs" / "corpus_rerun_quiesce.json").write_text('{"timers": {}}')


def test_a_hold_that_predates_the_launch_stays_held_after_a_clean_pilot(lab: Lab) -> None:
    # A successor run inside the window an earlier run holds (2026-11-30): releasing would fire
    # every missed Persistent timer at once between its pilot and its stage.
    _prior_hold(lab)
    result = _new_run(lab, PILOT_RC="0")
    assert result.returncode == 0, lab.status_text()
    steps = [
        c.split("corpus_rerun ")[-1].split()[0] for c in lab.calls() if "services.corpus_rerun" in c
    ]
    assert steps == ["--quiesce", "--new-run", "--run-id"]
    assert f"timers held by run {RUN_ID} (pilot exit=0)" in lab.status_text()


def test_a_hold_that_predates_the_launch_survives_a_failure_before_the_run(lab: Lab) -> None:
    _prior_hold(lab)
    result = _new_run(lab, NEWRUN_RC="1")
    assert result.returncode == 3
    assert not _calls_with(lab, "--release")
    assert "timers held: the hold predates this launch" in lab.status_text()


def test_a_fresh_hold_stays_held_after_a_clean_pilot(lab: Lab) -> None:
    # Todo 718: the hold this launch took becomes the run's at its pin gate. Released here (the
    # pre-718 behaviour), the stage could still launch after a re-quiesce, but hold_continuity_gate
    # finds the release in the journal and the sweep and the IC measure refuse: start a new run.
    result = _new_run(lab, PILOT_RC="0")
    assert result.returncode == 0, lab.status_text()
    assert not _calls_with(lab, "--release")
    assert f"timers held by run {RUN_ID} (pilot exit=0)" in lab.status_text()
    assert "timers released" not in lab.status_text()


def test_a_failed_release_is_logged_as_failed(lab: Lab) -> None:
    result = _new_run(lab, NEWRUN_RC="1", RELEASE_RC="1")
    assert result.returncode == 3
    assert "timer release FAILED" in lab.status_text()
    assert "timers released" not in lab.status_text()


def test_a_failed_quiesce_releases_and_stops(lab: Lab) -> None:
    result = _new_run(lab, QUIESCE_RC="1")
    assert result.returncode == 3
    assert "quiesce failed" in lab.status_text()
    assert _calls_with(lab, "--release")
    assert not _calls_with(lab, "--new-run")


def test_a_failed_new_run_releases_the_timers(lab: Lab) -> None:
    result = _new_run(lab, NEWRUN_RC="1")
    assert result.returncode == 3
    assert "new-run failed" in lab.status_text()
    assert len(_calls_with(lab, "--release")) == 1


def test_a_new_run_without_a_run_id_releases_the_timers(lab: Lab) -> None:
    result = _new_run(lab, NEWRUN_OUT="created, but no id printed")
    assert result.returncode == 3
    assert "no run id in the new-run output" in lab.status_text()
    assert len(_calls_with(lab, "--release")) == 1


def test_a_missing_run_worktree_releases_the_timers(lab: Lab) -> None:
    _new_run_lab(lab)
    shutil.rmtree(lab.root / f"repo-corpus-run-{RUN_ID}")
    result = _pilot(lab, "0f593f92f8b4")
    assert result.returncode == 3
    assert "cd worktree" in lab.status_text()
    assert len(_calls_with(lab, "--release")) == 1


def test_a_failed_pilot_after_the_run_exists_holds_the_timers(lab: Lab) -> None:
    _new_run(lab, PILOT_RC="1")
    assert not _calls_with(lab, "--release")
    assert f"timers held by run {RUN_ID} (pilot exit=1)" in lab.status_text()


def test_a_gate_refusal_before_the_pin_gate_releases_the_launchs_own_hold(lab: Lab) -> None:
    # A data or pin gate refusal opens no hold window; holding would keep the nightly off while the
    # fix (fresh capture, fresh verdicts) needs it.
    result = _new_run(lab, PILOT_RC="1", PIN_DONE="0")
    assert result.returncode == 1
    assert len(_calls_with(lab, "--release")) == 1
    assert f"run {RUN_ID} has no completed pin gate" in lab.status_text()


def test_a_gate_refusal_keeps_an_earlier_runs_hold(lab: Lab) -> None:
    _prior_hold(lab)
    _new_run(lab, PILOT_RC="1", PIN_DONE="0")
    assert not _calls_with(lab, "--release")
    assert "timers held: the hold predates this launch" in lab.status_text()


def test_an_unreadable_pin_gate_status_holds(lab: Lab) -> None:
    _new_run(lab, PILOT_RC="1", PIN_QUERY_FAIL="1")
    assert not _calls_with(lab, "--release")
    assert f"cannot read run {RUN_ID}'s pin gate status; holding" in lab.status_text()
    assert f"timers held by run {RUN_ID} (pilot exit=1)" in lab.status_text()


def test_the_resume_hint_appears_only_after_a_failed_pilot(lab: Lab) -> None:
    _new_run(lab, PILOT_RC="0")
    assert "--resume" not in lab.status_text().split("timers held by run")[1]


def test_a_failed_pilot_makes_the_launcher_exit_nonzero(lab: Lab) -> None:
    assert _new_run(lab, PILOT_RC="1").returncode == 1


def test_a_rebuild_key_that_does_not_match_the_plan_refuses_before_any_quiesce(lab: Lab) -> None:
    result = _new_run(lab, STUB_KEY="aaaaaaaaaaaa")
    assert result.returncode == 3
    assert "does not start with 0f593f92f8b4" in lab.status_text()
    assert not _calls_with(lab, "--quiesce")


def test_a_commit_sha_that_is_not_head_reads_the_key_from_its_own_checkout(lab: Lab) -> None:
    _new_run_lab(lab)
    (lab.repo / "g").write_text("y")
    _git(lab.repo, "add", "g")
    _git(lab.repo, "commit", "-q", "-m", "second")
    older = _git(lab.repo, "rev-parse", "HEAD~1")
    result = _pilot(lab, "0f593f92f8b4", older, PILOT_RC="0")
    assert result.returncode == 0, lab.status_text()
    reads = _calls_with(lab, "key read in ")
    assert len(reads) == 1 and "-keychk." in reads[0]
    assert not list(lab.root.glob("repo-keychk.*")), "the throwaway worktree is removed"


def test_a_commit_sha_that_cannot_be_checked_out_refuses_before_any_quiesce(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "0f593f92f8b4", "deadbeef" * 5)
    assert result.returncode == 3
    assert "cannot check out" in lab.status_text()
    assert not _calls_with(lab, "--quiesce")


def test_the_pilot_refuses_without_the_block2_comparison(lab: Lab) -> None:
    lab.status.write_text("nothing\n")
    result = _pilot(lab, "0f593f92f8b4")
    assert result.returncode == 3
    assert "no IDENTICAL or ACCEPTED block 2 comparison for commit 48a65742d" in lab.status_text()


def test_the_pilot_refuses_a_worker_count_outside_the_schema_bounds(lab: Lab) -> None:
    result = _pilot(lab, "0f593f92f8b4", WORKERS_NOW="40")
    assert result.returncode == 3
    assert "APR infra.feature_factory.workers = 40 is outside [1, 32]" in lab.status_text()


def test_the_pilot_takes_any_worker_count_inside_the_schema_bounds(lab: Lab) -> None:
    result = _pilot(lab, "--check", WORKERS_NOW="4")
    assert "infra.feature_factory.workers" not in result.stdout, result.stdout


def test_the_pilot_refuses_inside_the_nightly_window(lab: Lab) -> None:
    result = _pilot(lab, "0f593f92f8b4", NOW_H="03")
    assert result.returncode == 3
    assert "inside the nightly window" in lab.status_text()
    assert not _calls_with(lab, "--quiesce")


def test_the_pilot_refuses_a_wrong_ic_block_width_before_any_quiesce(lab: Lab) -> None:
    result = _pilot(lab, "0f593f92f8b4", WIDTH_NOW="32")
    assert result.returncode == 3
    assert "alpha.ic.feature_block_columns is 32, expected 16" in lab.status_text()
    assert not _calls_with(lab, "--quiesce")


def test_a_resume_also_refuses_a_wrong_ic_block_width(lab: Lab) -> None:
    head = _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, WIDTH_NOW="32")
    assert result.returncode == 3
    assert not _calls_with(lab, "--through pilot")


# ---------------------------------------------------------------------------------------------
# corpus_pilot.sh --check: every refusal at once, nothing written
# ---------------------------------------------------------------------------------------------


def _writes(lab: Lab) -> list[str]:
    """What a check must not do: a timer change, a run, a pilot, a status line."""
    return [c for c in lab.calls() if any(w in c for w in ("--quiesce", "--release", "--through"))]


def test_check_reports_every_refusal_at_once_and_exits_nonzero(lab: Lab) -> None:
    before = lab.status_text()
    result = _pilot(
        lab, "--check", WORKERS_NOW="40", WIDTH_NOW="32", STUB_TAINTED="4096", STUB_HEAVY="1"
    )
    assert result.returncode == 1
    for refusal in (
        "APR infra.feature_factory.workers = 40 is outside [1, 32]",
        "alpha.ic.feature_block_columns is 32, expected 16",
        "kernel tainted: 4096",
        "another heavy job is live",
    ):
        assert f"REFUSED: {refusal}" in result.stdout, result.stdout
    assert lab.status_text() == before and not _writes(lab)


def test_check_of_a_healthy_launch_exits_zero_and_writes_nothing(lab: Lab) -> None:
    _new_run_lab(lab)
    before = lab.status_text()
    result = _pilot(lab, "--check")
    assert result.returncode == 0, result.stdout
    assert "REFUSED" not in result.stdout and "corpus_rerun check output" in result.stdout
    assert _calls_with(lab, "--new-run --check --data-gate-scope 1d")
    assert lab.status_text() == before and not _writes(lab)


def _runner_args(lab: Lab, needle: str) -> list[str]:
    """What the runner was called with, after `-m services.corpus_rerun`."""
    return [c.split("services.corpus_rerun ", 1)[1] for c in _calls_with(lab, needle)]


HORIZON = "2026-12-01"


def test_a_1d_launch_and_check_call_the_runner_with_the_same_arguments_as_ever(lab: Lab) -> None:
    _new_run_lab(lab)
    assert _pilot(lab, "--check").returncode == 0
    assert _runner_args(lab, "--new-run") == ["--new-run --check --data-gate-scope 1d"]
    lab.log.write_text("")
    head = _git(lab.repo, "rev-parse", "HEAD")
    assert _pilot(lab, "0f593f92f8b4", PILOT_RC="0").returncode == 0, lab.status_text()
    assert _runner_args(lab, "--new-run") == [f"--new-run --data-gate-scope 1d --commit {head}"]


@pytest.mark.parametrize(
    "options",
    [["--scope", "all", "--horizon", HORIZON], ["--horizon", HORIZON, "--scope", "all"]],
)
def test_scope_all_and_its_horizon_reach_the_new_run_check_and_the_new_run(
    lab: Lab, options: list[str]
) -> None:
    _new_run_lab(lab)
    check = _pilot(lab, "--check", *options)
    assert check.returncode == 0, check.stdout
    assert _runner_args(lab, "--new-run") == [
        f"--new-run --check --data-gate-scope all --horizon {HORIZON}"
    ]
    lab.log.write_text("")
    head = _git(lab.repo, "rev-parse", "HEAD")
    # the launch re-executes itself into a user scope: both options survive the re-exec
    result = _pilot(lab, *options, "0f593f92f8b4", PILOT_RC="0")
    assert result.returncode == 0, lab.status_text()
    assert _runner_args(lab, "--new-run") == [
        f"--new-run --data-gate-scope all --horizon {HORIZON} --commit {head}"
    ]


def test_a_1d_launch_passes_a_given_horizon_through(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--horizon", HORIZON, "0f593f92f8b4", PILOT_RC="0")
    assert result.returncode == 0, lab.status_text()
    assert _calls_with(lab, f"--new-run --data-gate-scope 1d --horizon {HORIZON} --commit")


def test_scope_all_without_a_horizon_refuses_before_the_quiesce(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--scope", "all", "0f593f92f8b4")
    assert result.returncode == 3
    assert "--scope all needs --horizon" in lab.status_text()
    assert not _calls_with(lab, "--quiesce") and not _calls_with(lab, "--new-run")


def test_check_of_scope_all_without_a_horizon_says_so(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--check", "--scope", "all")
    assert result.returncode == 1
    assert "REFUSED: --scope all needs --horizon" in result.stdout


def test_an_inherited_horizon_variable_does_not_satisfy_the_requirement(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--scope", "all", "0f593f92f8b4", DATA_HORIZON=HORIZON)
    assert result.returncode == 3
    assert "--scope all needs --horizon" in lab.status_text()
    assert not _calls_with(lab, "--new-run")


@pytest.mark.parametrize(
    "args", [["--horizon"], ["--horizon", "soon"], ["--horizon", "2026-13-01"]]
)
def test_a_bad_horizon_refuses_before_anything_runs(lab: Lab, args: list[str]) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, *args)
    assert result.returncode == 3 and "--horizon needs a date" in result.stderr
    assert not _calls_with(lab, "services.corpus_rerun")


def test_horizon_with_resume_refuses(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--horizon", HORIZON, "--resume", RUN_ID)
    assert result.returncode == 3
    assert "keeps the horizon it recorded" in lab.status_text()
    assert not _calls_with(lab, "--run-id")


@pytest.mark.parametrize("args", [["--scope", "5m", "0f593f92f8b4"], ["--scope"]])
def test_a_bad_scope_refuses_before_anything_runs(lab: Lab, args: list[str]) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, *args)
    assert result.returncode == 3 and "--scope" in result.stderr
    assert not _calls_with(lab, "services.corpus_rerun")


def test_an_inherited_scope_variable_is_ignored_the_argument_is_the_interface(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--check", DATA_GATE_SCOPE="all")
    assert result.returncode == 0, result.stdout
    assert _calls_with(lab, "--new-run --check --data-gate-scope 1d")


def test_scope_with_resume_refuses(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--scope", "all", "--resume", RUN_ID)
    assert result.returncode == 3
    assert "keeps the scope it recorded" in lab.status_text()
    assert not _calls_with(lab, "--run-id")


def test_check_of_a_new_run_refuses_a_checkout_behind_origin(lab: Lab) -> None:
    _new_run_lab(lab)
    clone = lab.root / "clone"
    subprocess.run(
        ["git", "clone", "-q", str(lab.root / "origin.git"), str(clone)], check=True, env=os.environ
    )
    (clone / "f").write_text("y")
    _git(clone, "commit", "-q", "-am", "moved")
    _git(clone, "push", "-q", "origin", "main")
    result = _pilot(lab, "--check")
    assert result.returncode == 1
    assert "is not origin/main" in result.stdout and "pull, then check" in result.stdout
    assert _git(lab.repo, "rev-parse", "HEAD") != _git(clone, "rev-parse", "HEAD")  # no pull


def test_check_of_a_new_run_refuses_a_dirty_checkout(lab: Lab) -> None:
    _new_run_lab(lab)
    (lab.repo / "f").write_text("edited")
    result = _pilot(lab, "--check")
    assert result.returncode == 1 and "uncommitted tracked edits" in result.stdout


def test_check_adds_the_runner_refusals_to_the_gate_refusals(lab: Lab) -> None:
    result = _pilot(lab, "--check", CHECK_RC="1", WORKERS_NOW="40")
    assert result.returncode == 1
    assert "REFUSED: APR infra.feature_factory.workers = 40 is outside [1, 32]" in result.stdout
    assert "REFUSED: services.corpus_rerun --new-run --check refused (above)" in result.stdout


def test_check_of_a_run_runs_the_runner_check_in_the_runs_worktree(lab: Lab) -> None:
    _run_worktree(lab)
    result = _pilot(lab, "--check", "--resume", RUN_ID)
    assert result.returncode == 0, result.stdout
    assert _calls_with(lab, f"--run-id {RUN_ID} --check") and not _writes(lab)


def test_check_of_a_run_without_a_worktree_is_refused(lab: Lab) -> None:
    result = _pilot(lab, "--check", "--resume", RUN_ID)
    assert result.returncode == 1 and "REFUSED: no worktree" in result.stdout


def test_collect_mode_keeps_running_the_later_gates_after_a_failed_first_one(lab: Lab) -> None:
    (lab.scratch / "memtester_clean").unlink()  # the first host gate refuses
    result = lab.run("host_gate; refusals_report", COLLECT_REFUSALS="1", STUB_TAINTED="4096")
    assert result.returncode == 1
    assert "REFUSED: no memtester_clean file" in result.stdout
    assert "REFUSED: kernel tainted: 4096" in result.stdout  # a later gate still ran


def test_a_failed_verdict_query_in_collect_mode_gives_one_clean_refusal(lab: Lab) -> None:
    result = lab.run(
        "verdict_preflight; refusals_report", COLLECT_REFUSALS="1", PSQL_VERDICT_FAIL="1"
    )
    assert result.stdout.count("REFUSED:") == 1 and "integer expression" not in result.stderr
    assert "verdict preflight query failed" in result.stdout


def test_a_check_creates_no_scratch_directory(lab: Lab) -> None:
    shutil.rmtree(lab.scratch)
    lab.run("true", COLLECT_REFUSALS="1")
    assert not lab.scratch.exists()


def test_an_inherited_collect_mode_does_not_turn_a_launch_refusal_into_a_no_op(lab: Lab) -> None:
    result = _new_run(lab, COLLECT_REFUSALS="1", WORKERS_NOW="40")
    assert result.returncode == 3
    assert "APR infra.feature_factory.workers = 40 is outside [1, 32]" in lab.status_text()
    assert not _calls_with(lab, "--new-run")


# ---------------------------------------------------------------------------------------------
# run_resource (todo 681 part B): every launcher re-executes itself in a user scope
# ---------------------------------------------------------------------------------------------


def _scope_calls(lab: Lab) -> list[str]:
    return [c for c in lab.calls() if c.startswith("systemd-run") and "RUN_RESOURCE_REEXEC=1" in c]


@pytest.mark.parametrize(
    ("script", "args"),
    [
        ("corpus_pilot.sh", ["abc"]),
        ("ic_measure_launch.sh", [RUN_ID, "abc"]),
        ("family10_launch.sh", []),
        ("family10_block2_rerun.sh", []),
    ],
)
def test_every_launcher_re_executes_itself_in_a_user_scope(
    lab: Lab, script: str, args: list[str]
) -> None:
    result = subprocess.run(
        ["bash", str(lab.repo / "scripts" / "ops" / script), *args],
        env={**lab.env, "STUB_SCOPE_RECORD": "1"},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    calls = _scope_calls(lab)
    assert calls, result.stderr
    assert len(calls) == 1
    assert f"-- bash {lab.repo}/scripts/ops/{script}" in calls[0]
    assert calls[0].endswith(" ".join(args))


def test_ic_measure_preflight_only_makes_no_reexec_scope(lab: Lab) -> None:
    subprocess.run(
        ["bash", str(lab.repo / "scripts" / "ops" / "ic_measure_launch.sh"), RUN_ID, "abc"],
        env={**lab.env, "STUB_SCOPE_RECORD": "1", "PREFLIGHT_ONLY": "1"},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert not _scope_calls(lab)


def test_family10_preflight_only_makes_no_reexec_scope(lab: Lab) -> None:
    lab.run(script="family10_launch.sh", STUB_SCOPE_RECORD="1", PREFLIGHT_ONLY="1")
    assert not _scope_calls(lab)


@pytest.mark.parametrize(
    ("script", "args"),
    [
        ("corpus_pilot.sh", ["abc"]),
        ("ic_measure_launch.sh", [RUN_ID, "abc"]),
        ("family10_launch.sh", []),
        ("family10_block2_rerun.sh", []),
    ],
)
def test_a_launcher_refuses_with_exit_3_when_no_user_scope_can_start(
    lab: Lab, script: str, args: list[str]
) -> None:
    result = subprocess.run(
        ["bash", str(lab.repo / "scripts" / "ops" / script), *args],
        env={**lab.env, "SYSTEMD_RUN_RC": "1"},
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 3
    assert "systemd-run --user failed" in lab.status_text()


def test_a_run_id_with_unsafe_characters_never_reaches_the_labels(lab: Lab) -> None:
    body = (
        'STATUS="$STATUS"; RUN=\'a b"c\'; GUARDED_STAGE=s; RUN_RESOURCE_SCOPED=1; '
        f'run_guarded "{lab.root}/o" true; echo rc=$?'
    )
    result = lab.run(body)
    assert "rc=0" in result.stdout
    assert "WARN" not in lab.status_text()
    info = next((lab.root / "textfile").glob("*.prom")).read_text()
    assert re.search(r'run_id="\d{8}T\d{6}Z"', info) and "a b" not in info  # the start stamp


@pytest.mark.parametrize(
    ("script", "assignments"), [("corpus_pilot.sh", 2), ("ic_measure_launch.sh", 1)]
)
def test_a_launcher_with_a_validated_run_id_labels_the_run_with_it(
    script: str, assignments: int
) -> None:
    text = (SCRIPTS / script).read_text()
    assert text.count("GUARDED_RUN_ID=$RUN") == assignments


def test_check_refuses_when_no_user_scope_can_start(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--check", SYSTEMD_RUN_RC="1")
    assert result.returncode == 1
    assert "REFUSED: no user scope with memory accounting" in result.stdout


def test_check_of_a_healthy_launch_probes_the_scope_and_writes_nothing(lab: Lab) -> None:
    _new_run_lab(lab)
    result = _pilot(lab, "--check")
    assert result.returncode == 0, result.stdout
    assert not list((lab.root / "textfile").iterdir())


@pytest.mark.parametrize(("floor", "passes"), [("24", True), ("40", False), ("4", False)])
def test_the_pilot_memory_floor_is_its_apr_key(lab: Lab, floor: str, passes: bool) -> None:
    _new_run_lab(lab)
    (lab.root / "meminfo").write_text(f"MemAvailable:   {30 * 1024 * 1024} kB\n")  # 30 GiB
    result = _pilot(lab, "--check", PILOT_FLOOR_NOW=floor)
    assert (result.returncode == 0) is passes, result.stdout
    if floor == "4":  # below the schema bound of 8: refused, never a gate switched off
        assert "mem_floor_gib.pilot is not an integer from 8 to 512" in result.stdout


# ---------------------------------------------------------------------------------------------
# block2_gate: a comparison line passes only for this pin (todo 681 review, integrity gap)
# ---------------------------------------------------------------------------------------------

OTHER_COMMIT = "c0832b091" + "0" * 31


def _gate(lab: Lab, *lines: str) -> subprocess.CompletedProcess[str]:
    lab.status.write_text("".join(f"{line}\n" for line in lines))
    return lab.run("block2_gate; echo gate_rc=$?")


@pytest.mark.parametrize(
    ("lines", "passes"),
    [
        ((f"block2 compare: IDENTICAL [] commit={BLOCK2_COMMIT}",), True),
        ((f"block2 compare: ACCEPTED commit={BLOCK2_COMMIT} (ledger 2026-11-24g)",), True),
        ((f"block2 compare: IDENTICAL [] commit={OTHER_COMMIT}",), False),  # another pin's evidence
        (("block2 compare: IDENTICAL []",), False),  # an old line without a pin
        (("block2 compare: ACCEPTED (lead ruling, ledger 2026-11-24g)",), False),
        (("no comparison yet",), False),
        (
            (
                f"block2 compare: IDENTICAL [] commit={BLOCK2_COMMIT}",
                f"block2 compare: DIFFERENT ['report'] commit={BLOCK2_COMMIT}",
            ),
            False,  # a later DIFFERENT withdraws the pass
        ),
        (
            (
                f"block2 compare: DIFFERENT ['report'] commit={BLOCK2_COMMIT}",
                f"block2 compare: ACCEPTED commit={BLOCK2_COMMIT} (ledger 2026-11-24g)",
            ),
            True,
        ),
        (
            (
                f"block2 compare: IDENTICAL [] commit={BLOCK2_COMMIT}",
                f"block2 compare: DIFFERENT [] commit={OTHER_COMMIT}",
            ),
            True,  # another pin's line does not withdraw this pin's pass
        ),
        (
            (
                f"2026-11-27T10:00:00Z block2 compare: ACCEPTED commit={BLOCK2_COMMIT} (ledger 2026-11-24g)",
            ),
            True,  # log() and a hand-appended line carry a timestamp
        ),
        (
            (
                f"block2 compare: ACCEPTED commit={BLOCK2_COMMIT} (ledger 2026-11-24g)",
                f"block2 compare: DIFFERENT ['report'] commit={BLOCK2_COMMIT}",
            ),
            False,  # a new rerun that differs needs its own ruling
        ),
        (
            (f"note: block2 compare: IDENTICAL [] commit={BLOCK2_COMMIT}",),
            False,  # the line must start the line, after an optional timestamp
        ),
    ],
)
def test_the_block2_gate_matches_the_pin(lab: Lab, lines: tuple[str, ...], passes: bool) -> None:
    result = _gate(lab, *lines)
    if passes:
        assert "gate_rc=0" in result.stdout, lab.status_text()
    else:
        assert result.returncode == 3 or "gate_rc=" not in result.stdout
        assert (
            "no IDENTICAL or ACCEPTED block 2 comparison for commit 48a65742d" in lab.status_text()
        )


def test_the_rerun_writer_and_the_gate_agree_on_the_line(lab: Lab, tmp_path: Path) -> None:
    recorded, rerun = tmp_path / "recorded.json", tmp_path / "rerun.json"
    recorded.write_text('{"a": 1, "seconds": 5}')
    rerun.write_text('{"a": 1, "seconds": 9}')
    writer = SCRIPTS / "block2_compare.py"
    out = subprocess.run(
        [sys.executable, str(writer), str(recorded), str(rerun), BLOCK2_COMMIT],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert out == f"block2 compare: IDENTICAL [] commit={BLOCK2_COMMIT}"
    assert "gate_rc=0" in _gate(lab, out).stdout
    rerun.write_text('{"a": 2}')
    differing = subprocess.run(
        [sys.executable, str(writer), str(recorded), str(rerun), BLOCK2_COMMIT],
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()
    assert differing == f"block2 compare: DIFFERENT ['a'] commit={BLOCK2_COMMIT}"
    assert _gate(lab, differing).returncode == 3


def test_the_block2_rerun_calls_the_writer_with_its_pin() -> None:
    text = (SCRIPTS / "family10_block2_rerun.sh").read_text()
    assert "COMMIT=$BLOCK2_COMMIT" in text
    assert '"$REPO/scripts/ops/block2_compare.py" "$RECORDED" "$OUT" "$COMMIT"' in text


# ---------------------------------------------------------------------------------------------
# run_preflight (todo 720)
# ---------------------------------------------------------------------------------------------


def test_run_preflight_after_the_pin_gate_judges_the_hold_not_the_capture(lab: Lab) -> None:
    # After a session close the nightly cannot deliver inside the hold: the capture check would refuse.
    result = lab.run(
        f"run_preflight {RUN_ID}; echo PASS", CAPTURE_RC="1", VERDICT_ROW="30 91 12857"
    )
    assert result.returncode == 0, lab.status_text()
    assert "hold continuity ok: run" in lab.status_text()
    assert not [c for c in lab.calls() if "ops_capture_delivered" in c]


def test_run_preflight_after_the_pin_gate_refuses_a_lapsed_hold(lab: Lab) -> None:
    result = lab.run(f"run_preflight {RUN_ID}; echo PASS", HOLD_ROW="1796016285 1 0")
    assert result.returncode == 3
    assert "start a new run" in lab.status_text()


def test_run_preflight_before_the_pin_gate_keeps_the_capture_check(lab: Lab) -> None:
    result = lab.run(f"run_preflight {RUN_ID}; echo PASS", PIN_DONE="0", CAPTURE_RC="1")
    assert result.returncode == 3
    assert "wait for the nightly capture" in lab.status_text()
    assert not [c for c in lab.calls() if "step = 'pin_gate'" in c]  # no hold is judged yet


def test_run_preflight_before_the_pin_gate_passes_on_fresh_verdicts(lab: Lab) -> None:
    assert lab.run(f"run_preflight {RUN_ID}; echo PASS", PIN_DONE="0").returncode == 0


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"PIN_QUERY_FAIL": "1"}, "cannot be read"),
        ({"PIN_DONE": ""}, "is '', not 0 or 1"),
        ({"PIN_DONE": "2"}, "is '2', not 0 or 1"),
    ],
)
def test_run_preflight_refuses_an_unreadable_pin_gate_status(
    lab: Lab, env: dict[str, str], message: str
) -> None:
    result = lab.run(f"run_preflight {RUN_ID}; echo PASS", **env)
    assert result.returncode == 3 and message in lab.status_text()
    assert "PASS" not in result.stdout


def test_run_preflight_refuses_a_run_id_that_is_not_a_uuid(lab: Lab) -> None:
    assert lab.run("run_preflight \"x' or 'a'='a\"; echo PASS").returncode == 3
    assert "is not a uuid" in lab.status_text()
    assert not [c for c in lab.calls() if "pin_gate" in c]


def test_a_resume_after_the_pin_gate_passes_after_a_session_close(lab: Lab) -> None:
    head = _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, PILOT_RC="0", CAPTURE_RC="1")
    assert result.returncode == 0, lab.status_text()
    assert _calls_with(lab, f"--run-id {RUN_ID} --through pilot")


def test_a_resume_before_the_pin_gate_still_runs_the_capture_check(lab: Lab) -> None:
    head = _run_worktree(lab)
    result = _pilot(lab, "--resume", RUN_ID, RECORDED_COMMIT=head, PIN_DONE="0", CAPTURE_RC="1")
    assert result.returncode == 3
    assert "wait for the nightly capture" in lab.status_text()
    assert not _calls_with(lab, "--through pilot")


def test_a_new_pilot_always_runs_the_capture_check(lab: Lab) -> None:
    # No run exists yet: there is no pin gate to ask about.
    result = _new_run(lab, CAPTURE_RC="1")
    assert result.returncode == 3 and "wait for the nightly capture" in lab.status_text()


# ---------------------------------------------------------------------------------------------
# hold_continuity_gate (todo 713)
# ---------------------------------------------------------------------------------------------


def test_hold_continuity_passes_when_the_hold_is_unbroken_since_the_pin_gate(lab: Lab) -> None:
    result = lab.run(f"hold_continuity_gate {RUN_ID}; echo PASS")
    assert result.returncode == 0, lab.status_text()
    assert "PASS" in result.stdout
    assert (
        "hold continuity ok: run" in lab.status_text() and "2 blocking timers" in lab.status_text()
    )
    (read,) = [c for c in lab.calls() if " -u " in c]
    assert "--since @1796016285" in read  # judged from the pin gate, never from the wall clock
    assert read.startswith("--system ")
    (query,) = [c for c in lab.calls() if "step = 'pin_gate'" in c]
    # the window opens when the pin gate starts checking; a batch open across it or a canonical load counts
    assert "extract(epoch FROM s.started_at)" in query
    assert "b.started_at >= s.started_at OR b.finished_at >= s.started_at" in query
    assert "l.loaded_at >= s.started_at AND l.destination <> 'raw'" in query
    for unit in ("a.timer", "a.service", "b.timer", "b.service"):
        assert f"-u {unit}" in read


@pytest.mark.parametrize(
    ("env", "message"),
    [
        ({"HOLD_ROW": ""}, "has no completed pin_gate step"),
        ({"HOLD_ROW": "1796016285"}, "has no completed pin_gate step"),
        ({"HOLD_FAIL": "1"}, "the pin_gate query failed"),
        ({"HOLD_ROW": "1796016285 0"}, "has no completed pin_gate step"),
        (
            {"HOLD_ROW": "1796016285 2 0"},
            "2 bar_derivation_batch rows and 0 canonical ohlcv_load rows since the pin gate",
        ),
        ({"HOLD_ROW": "1796016285 0 3"}, "0 bar_derivation_batch rows and 3 canonical ohlcv_load"),
        ({"PINNED_TIMERS": ""}, "pinned no blocking timers"),
        ({"PINNED_TIMERS": "a.timer"}, "the blocking timers in APR differ from the ones run"),
        (
            {"STUB_UNIT_EVENTS": "2026-11-30T23:05:09+00:00 host systemd[1]: Started a.timer"},
            "1 journal entries for the blocking units, first: 2026-11-30T23:05:09",
        ),
        ({"STUB_JOURNAL_BEFORE": ""}, "the system journal holds nothing before the pin gate"),
        ({"STUB_JOURNAL_FAIL": "1"}, "the system journal holds nothing before the pin gate"),
        ({"STUB_UNIT_READ_FAIL": "1"}, "the journal cannot be read: journal unreadable"),
        ({"STUB_ENABLED": "enabled"}, "a.timer is not disabled: quiesce first"),
    ],
)
def test_hold_continuity_refuses_every_unproven_hold(
    lab: Lab, env: dict[str, str], message: str
) -> None:
    result = lab.run(f"hold_continuity_gate {RUN_ID}; echo PASS", **env)
    assert result.returncode == 3
    assert "PASS" not in result.stdout
    assert message in lab.status_text()


def test_hold_continuity_in_collect_mode_reports_and_returns(lab: Lab) -> None:
    result = lab.run(
        f"hold_continuity_gate {RUN_ID} || echo RETURNED; refusals_report",
        COLLECT_REFUSALS="1",
        HOLD_ROW="1796016285 1 0",
    )
    assert "RETURNED" in result.stdout
    assert "REFUSED: hold continuity: 1 bar_derivation_batch rows" in result.stdout


def test_hold_continuity_refuses_a_run_id_that_is_not_a_uuid(lab: Lab) -> None:
    assert lab.run("hold_continuity_gate \"x' or 'a'='a\"; echo PASS").returncode == 3
    assert "is not a uuid" in lab.status_text()
    assert not [c for c in lab.calls() if "pin_gate" in c]


def test_hold_continuity_in_collect_mode_returns_on_a_timer_refusal(lab: Lab) -> None:
    result = lab.run(
        f"hold_continuity_gate {RUN_ID} || echo RETURNED; refusals_report",
        COLLECT_REFUSALS="1",
        STUB_ENABLED="enabled",
    )
    assert "RETURNED" in result.stdout and "hold continuity ok" not in result.stdout
    assert "REFUSED: a.timer is not disabled" in result.stdout

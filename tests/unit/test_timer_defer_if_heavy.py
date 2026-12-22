"""The audit timer's ExecCondition guard (scripts/ops/timer_defer_if_heavy.sh, lead e2 2026-12-05).

The D7 audit ran 3 to 5 h twice and held a chain's tier load idle. The guard skips the run while a heavy job is
live, fails closed when it cannot judge, and the unit and timer carry it and its retries."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
GUARD = REPO / "scripts" / "ops" / "timer_defer_if_heavy.sh"
UNITS = REPO / "production" / "systemd"
SERVICE = (UNITS / "indicagent-bar-reconciliation-audit.service").read_text()
TIMER = (UNITS / "indicagent-bar-reconciliation-audit.timer").read_text()


@pytest.fixture
def host(tmp_path: Path):
    """A fake checkout: the real common library and proc tool, a one-pattern heavy_jobs.txt, no real jobs."""
    root = tmp_path / "repo"
    (root / "scripts" / "ops").mkdir(parents=True)
    (root / "tools").mkdir()
    (root / "logs").mkdir()
    os.symlink(
        REPO / "scripts" / "ops" / "guarded_run_common.sh",
        root / "scripts" / "ops" / "guarded_run_common.sh",
    )
    os.symlink(REPO / "tools" / "proc.py", root / "tools" / "proc.py")
    marker = "fakeheavy" + uuid.uuid4().hex[:12]
    (root / "scripts" / "ops" / "heavy_jobs.txt").write_text(f"{marker}   # fixture\n")
    (root / "heavy_marker").write_text(marker)
    # a contention probe that answers clear; tests overwrite it to exercise the fallback
    (root / "scripts" / "ops" / "db_contention.py").write_text("raise SystemExit(0)\n")
    return root


def run_guard(root: Path, *extra: str, slot: Path | None = None) -> tuple[int, str]:
    log = root / "logs" / "timer_defer.log"
    env = {
        **os.environ,
        "DEFER_REPO": str(root),
        "DEFER_LOG": str(log),
        "DEFER_PY": sys.executable,
        "DEFER_SLOT_FILE": str(slot or root / "logs" / "absent.state"),
    }
    proc = subprocess.run(
        ["bash", str(GUARD), "audit.service", *extra], env=env, capture_output=True, text=True
    )
    return proc.returncode, log.read_text() if log.exists() else ""


def test_idle_host_starts_the_unit(host: Path) -> None:
    assert run_guard(host) == (0, "")


def test_heavy_job_live_defers_and_logs_one_line(host: Path) -> None:
    job = subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(60)", (host / "heavy_marker").read_text()]
    )
    try:
        time.sleep(0.3)
        rc, log = run_guard(host)
    finally:
        job.kill()
        job.wait()
    assert rc == 1
    assert (
        len(log.splitlines()) == 1 and f"DEFER audit.service heavy job live: pids {job.pid}" in log
    )


def test_unreadable_registry_fails_closed(host: Path) -> None:
    (host / "scripts" / "ops" / "heavy_jobs.txt").unlink()
    rc, log = run_guard(
        host
    )  # every interpreter counts as heavy; the test runner's own python is one
    assert rc == 1 and "DEFER audit.service" in log


def test_missing_common_library_fails_closed(host: Path) -> None:
    (host / "scripts" / "ops" / "guarded_run_common.sh").unlink()
    rc, log = run_guard(host)
    assert rc == 1 and "unjudged" in log


def test_a_run_that_ended_today_makes_the_retries_silent_no_ops(host: Path) -> None:
    stamp = host / "logs" / "audit_stamp"
    today = datetime.now(UTC).strftime("%F") + "\n"
    for kind in ("ok", "failed"):
        (host / "logs" / f"audit_stamp.{kind}").write_text(today)
        assert run_guard(host, str(stamp)) == (1, "")
        (host / "logs" / f"audit_stamp.{kind}").write_text("2000-01-01\n")
    assert run_guard(host, str(stamp))[0] == 0
    # a start records its own date (a run that crosses midnight stamps the day it started)
    assert (host / "logs" / "audit_stamp.started").read_text() == today


def test_proc_tool_crash_is_unjudged_not_idle(host: Path) -> None:
    (host / "tools" / "proc.py").unlink()
    (host / "tools" / "proc.py").write_text(
        "raise SystemExit('boom')\n"
    )  # exit 1 without the no-match line
    rc, log = run_guard(host)
    assert rc == 1 and "unjudged: proc.py find exit 1" in log


def test_fresh_busy_slot_file_defers_and_a_stale_one_does_not(host: Path) -> None:
    slot = host / "logs" / "heavy_slot.state"
    slot.write_text(f"{int(time.time())} busy=1 db_contention exit 1\n")
    rc, log = run_guard(host, slot=slot)
    assert rc == 1 and "heavy_slot.state busy: db_contention exit 1" in log
    slot.write_text(f"{int(time.time()) - 3600} busy=1 stale\n")
    assert run_guard(host, slot=slot)[0] == 0  # stale: the contention probe answers clear
    slot.write_text(f"{int(time.time())} busy=0 idle\n")
    assert run_guard(host, slot=slot)[0] == 0


def test_stale_slot_file_falls_back_to_the_contention_probe(host: Path) -> None:
    (host / "scripts" / "ops" / "db_contention.py").write_text("raise SystemExit(1)\n")
    rc, log = run_guard(host)  # no slot file at all
    assert rc == 1 and "slot file stale or missing and db_contention exit 1" in log


def test_audit_unit_carries_the_guard_and_the_retries() -> None:
    assert "ExecCondition=/home/bg/dev/indicagent/scripts/ops/timer_defer_if_heavy.sh" in SERVICE
    assert (
        "ExecStartPost=/usr/bin/cp /home/bg/dev/indicagent/logs/lead/audit_stamp.started" in SERVICE
    )
    assert (
        "ExecStopPost=" in SERVICE and "exec-condition" in SERVICE
    )  # a skipped run is not a failed run
    assert (
        "OnCalendar=*-*-* 06:00:00 UTC" in TIMER
        and "OnCalendar=*-*-* 10,14,18,22:00:00 UTC" in TIMER
    )
    assert "Persistent=true" in TIMER


def test_no_other_unit_carries_the_guard() -> None:
    """Never the Alpaca nightly (04:40Z capture) and never a derivation: they must run."""
    carriers = [p.name for p in UNITS.glob("*.service") if "timer_defer_if_heavy" in p.read_text()]
    assert carriers == ["indicagent-bar-reconciliation-audit.service"]


@pytest.mark.skipif(
    shutil.which("shellcheck") is None, reason="shellcheck not installed on this host"
)
def test_guard_passes_shellcheck() -> None:
    assert subprocess.run(["shellcheck", str(GUARD)], capture_output=True).returncode == 0


def test_guard_passes_skip_launchers_to_proc() -> None:
    """The guard must skip waiting launchers (todo 822); without it two armed launchers defer on each other."""
    text = GUARD.read_text()
    assert "--skip-launchers" in text

"""production/standby/pg_base_backup.sh --if-wal-over: when an off-cycle base is taken, deferred
or forced (lead e2 2026-12-04). The script runs for real against a fixture backup root; WAL
segments are sparse files (their apparent size is what the bound reads), the heavy-slot state is a
local file (SLOT_FILE), and pg_basebackup, pg_waldump and systemctl are stubs on PATH, so a run that decides to
take a base stops at the stub with its marker exit code before anything is written or deleted.
"""

from __future__ import annotations

import io
import os
import re
import shutil
import subprocess
import tarfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "production/standby/pg_base_backup.sh"
START = "0000000200002162000000A5"
GB = 1024**3
STUB_EXIT = 97

pytestmark = pytest.mark.skipif(
    not (shutil.which("zstd") and shutil.which("flock")), reason="needs zstd and flock"
)


def _segment(start: str, offset: int) -> str:
    log, seg = int(start[8:16], 16), int(start[16:], 16) + offset
    log, seg = log + seg // 256, seg % 256
    return f"{start[:8]}{log:08X}{seg:08X}"


def _root(tmp_path: Path, since_gb: int, base_age_h: int = 1) -> Path:
    root = tmp_path / "backup"
    stamp = (datetime.now(UTC) - timedelta(hours=base_age_h)).strftime("%Y%m%dT%H%M%SZ")
    base = root / "base" / stamp
    base.mkdir(parents=True)
    label = f"START WAL LOCATION: 2162/A5000028 (file {START})\n".encode()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as tar:
        info = tarfile.TarInfo("backup_label")
        info.size = len(label)
        tar.addfile(info, io.BytesIO(label))
    subprocess.run(
        ["zstd", "-q", "-o", str(base / "base.tar.zst")], input=raw.getvalue(), check=True
    )
    (base / "pg_wal.tar").write_bytes(b"")
    wal = root / "wal"
    wal.mkdir()
    # one older segment (before the base) and the WAL since it, in 16 GB sparse files
    (wal / f"{_segment(START, -1)}.gz").write_bytes(b"x")
    for i in range(max(1, -(-since_gb * GB // (16 * GB)))):
        with open(wal / f"{_segment(START, i)}.gz", "wb") as f:
            f.truncate(min(16 * GB, since_gb * GB - i * 16 * GB) or 1)
    return root


def _run(
    tmp_path: Path, root: Path, slot: str, mode: str = "--if-wal-over", free: str = "500G"
) -> subprocess.CompletedProcess:
    stubs = tmp_path / "bin"
    stubs.mkdir(exist_ok=True)
    (stubs / "systemctl").write_text("#!/bin/sh\nexit 0\n")
    (stubs / "pg_waldump").write_text("#!/bin/sh\nexit 0\n")  # CI has neither it nor the image
    (stubs / "pg_basebackup").write_text(f"#!/bin/sh\necho STUB_BASEBACKUP\nexit {STUB_EXIT}\n")
    (stubs / "df").write_text(f"#!/bin/sh\necho Avail\necho ' {free}'\n")
    for stub in stubs.iterdir():
        stub.chmod(0o755)
    slot_file = tmp_path / "heavy_slot.state"
    slot_file.write_text(slot + "\n")
    env = {
        **os.environ,
        "PATH": f"{stubs}:{os.environ['PATH']}",
        "BACKUP_ROOT": str(root),
        "PG_HOST": "192.0.2.1",
        "SLOT_FILE": str(slot_file),
    }
    env.pop("KEEP_BASE_BACKUPS", None)
    for name in ("BASE_MIN_FREE_GB", "BASE_LOW_FREE_GB"):
        env.pop(name, None)
    return subprocess.run(["bash", str(SCRIPT), mode], env=env, capture_output=True, text=True)


def _now() -> int:
    return int(time.time())


def test_under_the_bound_with_a_fresh_base_nothing_is_taken(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 10), f"{_now()} busy=0 idle")
    assert out.returncode == 0, out.stderr
    assert "no base needed" in out.stdout and "STUB_BASEBACKUP" not in out.stdout


def test_over_the_bound_with_the_slot_free_takes_the_base(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 120), f"{_now()} busy=0 idle")
    assert out.returncode == STUB_EXIT
    assert "heavy slot free: taking the base" in out.stdout and "STUB_BASEBACKUP" in out.stdout


def test_over_the_bound_with_a_heavy_job_defers(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 120), f"{_now()} busy=1 heavy job: 2094468")
    assert out.returncode == 0, out.stderr
    assert "DEFERRED: heavy slot busy (heavy job: 2094468)" in out.stdout
    assert "STUB_BASEBACKUP" not in out.stdout


def test_over_the_ceiling_overrides_a_busy_slot(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 210), f"{_now()} busy=1 heavy job: 2094468")
    assert out.returncode == STUB_EXIT
    assert "over the 200 GB ceiling: taking the base" in out.stdout
    assert "STUB_BASEBACKUP" in out.stdout


def test_a_stale_slot_state_counts_as_busy(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 120), f"{_now() - 3600} busy=0 idle")
    assert out.returncode == 0, out.stderr
    # the age is judged a moment after the state was written: any whole number of seconds from 3600
    assert re.search(r"DEFERRED: heavy slot busy \(slot state 36\d\d s old\)", out.stdout)


def test_a_week_old_base_is_due_when_the_slot_frees(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 10, base_age_h=170), f"{_now()} busy=0 idle")
    assert out.returncode == STUB_EXIT
    assert "the newest base is 170 h old (due at 168 h)" in out.stdout


def test_an_overdue_base_overrides_a_busy_slot(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 10, base_age_h=181), f"{_now()} busy=1 heavy job: 1")
    assert out.returncode == STUB_EXIT
    assert "force at 180 h): taking the base" in out.stdout


@pytest.mark.parametrize("mode", ["run", "--if-wal-over"])
@pytest.mark.parametrize("free", ["99G", ""])
def test_under_the_free_floor_the_base_is_skipped_loudly(tmp_path, mode, free):
    """A failed unit, not a quiet exit 0, with the numbers; an unreadable df is never read as room."""
    root = _root(tmp_path, 120)
    before = sorted(p.name for p in (root / "base").iterdir())
    out = _run(tmp_path, root, f"{_now()} busy=0 idle", mode, free)
    assert out.returncode == 1
    assert f"SKIPPED: '{free.rstrip('G')}' GB free" in out.stderr and "needs 100 GB" in out.stderr
    assert "STUB_BASEBACKUP" not in out.stdout
    assert sorted(p.name for p in (root / "base").iterdir()) == before


def test_under_the_free_floor_a_busy_slot_does_not_hide_the_skip(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 120), f"{_now()} busy=1 heavy job: 1", free="90G")
    assert out.returncode == 1 and "SKIPPED" in out.stderr


def test_the_floor_follows_the_newest_base(tmp_path):
    """The next base is as big as the last one: 120 GB on disk needs 130 GB, whatever the minimum."""
    root = _root(tmp_path, 10)
    with open(next((root / "base").iterdir()) / "pg_wal.tar", "wb") as f:
        f.truncate(120 * GB)
    out = _run(tmp_path, root, f"{_now()} busy=0 idle", "run", "125G")
    assert out.returncode == 1 and "needs 131 GB" in out.stderr


def test_an_unreadable_base_size_is_an_error_not_a_small_floor(tmp_path):
    root = _root(tmp_path, 10)
    stubs = tmp_path / "bin"
    stubs.mkdir()
    (stubs / "du").write_text("#!/bin/sh\necho '91G x'\nexit 1\n")
    out = _run(tmp_path, root, f"{_now()} busy=0 idle", "run")
    assert out.returncode == 1 and "cannot read the size" in out.stderr


def test_low_space_takes_a_base_early_and_over_a_busy_slot(tmp_path):
    """A load that holds the slot must not carry the disk under the floor, where no base fits."""
    out = _run(tmp_path, _root(tmp_path, 50), f"{_now()} busy=1 heavy job: 1", free="179G")
    assert out.returncode == STUB_EXIT, out.stderr
    assert "179 GB free is under 180 GB" in out.stdout


@pytest.mark.parametrize(("since_gb", "free"), [(50, "180G"), (30, "179G")])
def test_no_early_base_with_room_or_little_to_prune(tmp_path, since_gb, free):
    out = _run(tmp_path, _root(tmp_path, since_gb), f"{_now()} busy=0 idle", free=free)
    assert out.returncode == 0 and "no base needed" in out.stdout


def test_at_the_free_floor_the_base_is_taken(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 10), f"{_now()} busy=0 idle", "run", "100G")
    assert out.returncode == STUB_EXIT


def test_no_base_needed_is_quiet_whatever_the_free_space(tmp_path):
    out = _run(tmp_path, _root(tmp_path, 10), f"{_now()} busy=0 idle", free="5G")
    assert out.returncode == 0, out.stderr


def test_one_base_is_kept_by_default(tmp_path):
    root = _root(tmp_path, 10)
    newest = next((root / "base").iterdir())
    shutil.copytree(newest, root / "base" / "20200101T000000Z")
    out = _run(tmp_path, root, f"{_now()} busy=0 idle", "--dry-run")
    assert out.returncode == 0, out.stderr
    assert "drop  20200101T000000Z" in out.stdout and f"keep  {newest.name}" in out.stdout

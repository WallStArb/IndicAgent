"""The one-heavy-job registry (todo 721): scripts/ops/heavy_jobs.txt is the only list, HEAVY_JOB_RE is built
from it, and every job a guarded launcher runs is on it.

Drift class: the process-name list was a hand-kept regex, and a replay that was not on it let a guarded
launch pass host_gate beside it (supersede beside the 702 D7 replay, 2026-11-30 23:13Z)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
_OPS = _ROOT / "scripts" / "ops"
_REGISTRY = _OPS / "heavy_jobs.txt"
# a command a guarded launcher starts: the line holds run_guarded or fills the JOB array, then "$PY" -m <module>
# or "$PY" <script.py>
_LAUNCHED = re.compile(
    r'(?:run_guarded\s|JOB=\().*?"\$PY"\s+(?:-m\s+(?P<module>[\w.]+)|(?P<script>[\w/.-]+\.py))'
)


def _fragments() -> list[str]:
    lines = [re.sub(r"\s*#.*", "", line) for line in _REGISTRY.read_text().splitlines()]
    return [line.strip() for line in lines if line.strip()]


def _heavy_re() -> re.Pattern[str]:
    return re.compile("python.*(" + "|".join(_fragments()) + ")")


def _launched_commands() -> list[tuple[str, str]]:
    found = []
    for path in sorted(_OPS.glob("*.sh")):
        for line in path.read_text().splitlines():
            match = _LAUNCHED.search(line)
            if match:
                target = match["module"] or match["script"]
                found.append((path.name, f"python {'-m ' if match['module'] else ''}{target}"))
    return found


def test_the_registry_has_a_reason_on_every_line_and_no_duplicates():
    raw = [
        line
        for line in _REGISTRY.read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert raw and all(
        "#" in line for line in raw
    ), "every registry line names its reason after a '#'"
    fragments = _fragments()
    assert len(fragments) == len(set(fragments))


def test_every_job_a_guarded_launcher_runs_is_on_the_registry():
    launched = _launched_commands()
    assert launched, "the scan found no launcher command: its pattern drifted"
    heavy = _heavy_re()
    missing = sorted({f"{script}: {cmd}" for script, cmd in launched if not heavy.search(cmd)})
    assert (
        not missing
    ), f"jobs run under run_guarded but not on scripts/ops/heavy_jobs.txt: {missing}"


@pytest.mark.parametrize(
    "command",
    [
        "python -m scripts.ops.bars.ops_d7_refactor_equivalence --runs 5 --reports 1d",
        "python scripts/ops/ops_corpus_supersede_run_rows.py dcb7caa4-b1d0-4736-be54-197c9e521dce --apply",
        "python -m services.bar_reconciliation_audit",
        "python services/bar_reconciliation_audit.py",  # how its timer unit and the runbook start it
    ],
)
def test_the_2026_11_30_gap_jobs_are_heavy(command):
    assert _heavy_re().search(command)


@pytest.mark.parametrize(
    "command",
    [
        "python -m scripts.research.scan_auction_gaps --names db --days 2026-12-03 --out logs/step1",
        "python -m scripts.research.scan_auction_gaps --names db --days all --out logs/step1",
    ],
)
def test_the_auction_hold_step_1_scan_is_heavy(command):
    assert _heavy_re().search(command)


def test_every_registry_entry_matches_a_file_in_the_repo():
    files = [
        str(path.relative_to(_ROOT))
        for root in ("scripts", "services", "src")
        for path in (_ROOT / root).rglob("*.py")
    ]
    shapes = [f.removesuffix(".py").replace("/", ".") for f in files] + files
    stale = [f for f in _fragments() if not any(re.search(f, shape) for shape in shapes)]
    assert (
        not stale
    ), f"registry entries that match no script or module (renamed or deleted?): {stale}"


def test_the_shell_builds_its_regex_from_the_registry():
    out = subprocess.run(
        ["bash", "-c", f'source "{_OPS}/guarded_run_common.sh"; printf "%s" "$HEAVY_JOB_RE"'],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert out == "python.*(" + "|".join(_fragments()) + ")"


def test_an_unreadable_registry_makes_every_python_process_heavy(tmp_path):
    repo = tmp_path / "repo"
    (repo / "scripts" / "ops").mkdir(parents=True)
    for name in ("guarded_run_common.sh",):
        (repo / "scripts" / "ops" / name).write_text((_OPS / name).read_text())
    result = subprocess.run(
        [
            "bash",
            "-c",
            f'source "{repo}/scripts/ops/guarded_run_common.sh"; printf "%s" "$HEAVY_JOB_RE"',
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.stdout == "python.*(.)"
    assert "heavy_jobs.txt unreadable" in result.stderr

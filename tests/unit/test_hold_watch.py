"""scripts/ops/hold_watch.sh: the periodic, read-only hold_continuity_gate watcher.

Runs the real script and the real gate from a private repo copy against the launch-path stubs (psql, systemctl, journalctl),
so nothing real is read or written. Each state is driven by the same stub switches the gate's own tests use.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

import pytest

from tests.unit.test_guarded_run_launch_paths import RUN_ID, SCRIPTS, Lab

RUN8 = RUN_ID[:8]
LAPSED_JOURNAL = "2026-11-30T23:05:09+00:00 host systemd[1]: Started a.timer"

# Wraps the launch-path psql stub: answers the watcher's own queries, hands every other query to the base stub.
_PSQL = """#!/bin/sh
case "$*" in
  *ic_measure_completed*)
    n=$(cat "$COUNT_FILE" 2>/dev/null || echo 0); echo $((n + 1)) > "$COUNT_FILE"
    [ "$n" -ge "${IC_DONE_AFTER:-999}" ] && echo 1 || echo 0;;
  *run_status*) echo "${RUN_STATUS-started}";;
  *evidence_batch*) echo "bar_derivation_batch 7 stage=1d started=2026-11-30T23:10:00Z 0";;
  *evidence_load*) echo "ohlcv_load 9 AAPL caller=hand at=2026-11-30T23:12:00Z 0";;
  *) exec "$BASE_PSQL" "$@";;
esac
"""


class Watch:
    def __init__(self, tmp_path: Path) -> None:
        self.lab = Lab(tmp_path)
        ops = self.lab.repo / "scripts" / "ops"
        shutil.copy(SCRIPTS / "hold_watch.sh", ops / "hold_watch.sh")
        psql = self.lab.stubs / "psql"
        base = self.lab.stubs / "psql_base"
        psql.rename(base)
        psql.write_text(_PSQL)
        psql.chmod(0o755)
        self.dir = tmp_path / "lead"
        self.record = tmp_path / "quiesce.json"
        self.record.write_text("{}")
        self.count = tmp_path / "count"
        self.lab.env.update(
            BASE_PSQL=str(base),
            COUNT_FILE=str(self.count),
            HOLD_WATCH_DIR=str(self.dir),
            QUIESCE_RECORD=str(self.record),
            HOLD_WATCH_INTERVAL_S="0.05",
        )

    def run(self, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["bash", str(self.lab.repo / "scripts" / "ops" / "hold_watch.sh"), *args],
            env={**self.lab.env, **env},
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def log_lines(self) -> list[str]:
        path = self.dir / f"hold-watch-{RUN8}.log"
        return path.read_text().splitlines() if path.exists() else []


@pytest.fixture
def watch(tmp_path: Path) -> Watch:
    return Watch(tmp_path)


def test_dry_pass_on_an_unbroken_hold_writes_nothing(watch: Watch) -> None:
    result = watch.run("--dry", RUN_ID)
    assert result.returncode == 0, result.stderr
    assert re.search(rf"Z hold-watch {RUN8}: OK held since the pin gate", result.stdout)
    assert not watch.dir.exists()
    assert not (watch.lab.repo / "logs" / "lead").exists()
    assert watch.lab.status.read_text().count("\n") == 1  # the launchers' status file is untouched


@pytest.mark.parametrize(
    ("env", "evidence"),
    [
        ({"HOLD_ROW": "1796016285 2 0"}, "bar_derivation_batch 7 stage=1d"),
        ({"HOLD_ROW": "1796016285 0 3"}, "ohlcv_load 9 AAPL caller=hand"),
        (
            {"HOLD_ROW": "1796016285 1 1"},
            "bar_derivation_batch 7 stage=1d started=2026-11-30T23:10:00Z; ohlcv_load 9",
        ),
        (
            {"STUB_UNIT_EVENTS": LAPSED_JOURNAL},
            "see the refusal",
        ),  # the journal entry is in the reason itself
    ],
)
def test_dry_pass_names_each_lapse_with_its_first_evidence_row(
    watch: Watch, env: dict[str, str], evidence: str
) -> None:
    result = watch.run("--dry", RUN_ID, **env)
    assert result.returncode == 1, result.stdout
    assert f"hold-watch {RUN8}: LAPSED " in result.stdout
    assert f"| evidence: {evidence}" in result.stdout
    assert not watch.dir.exists()


def test_an_unreadable_systemctl_state_is_at_risk_never_a_marker(watch: Watch) -> None:
    result = watch.run(RUN_ID, IC_DONE_AFTER="1", STUB_ENABLED="enabled")
    assert result.returncode == 0
    assert f"hold-watch {RUN8}: AT_RISK a.timer is not disabled" in result.stdout
    assert not (watch.dir / f"HOLD_LAPSED-{RUN8}").exists()
    dry = watch.run("--dry", RUN_ID, STUB_ENABLED="enabled")
    assert dry.returncode == 1 and "AT_RISK" in dry.stdout


def test_a_release_before_the_ic_measure_ends_is_a_lapse_with_a_marker(watch: Watch) -> None:
    watch.record.unlink()  # a release deletes the record last, after starting the timers
    result = watch.run(RUN_ID, IC_DONE_AFTER="1", STUB_UNIT_EVENTS=LAPSED_JOURNAL)
    assert result.returncode == 0
    assert f"hold-watch {RUN8}: LAPSED hold continuity" in result.stdout
    assert (watch.dir / f"HOLD_LAPSED-{RUN8}").exists()
    assert watch.log_lines()[-1].split(f"{RUN8}: ")[1].startswith("ENDED")


def test_a_journal_lapse_carries_its_first_entry(watch: Watch) -> None:
    result = watch.run("--dry", RUN_ID, STUB_UNIT_EVENTS=LAPSED_JOURNAL)
    assert "first: 2026-11-30T23:05:09+00:00 host systemd[1]: Started a.timer" in result.stdout


@pytest.mark.parametrize(
    ("env", "state"),
    [
        ({"HOLD_ROW": ""}, "WAITING"),
        ({"HOLD_FAIL": "1"}, "UNREADABLE"),
        ({"STUB_JOURNAL_BEFORE": ""}, "UNREADABLE"),
        ({"STUB_UNIT_READ_FAIL": "1"}, "UNREADABLE"),
    ],
)
def test_dry_pass_not_judgeable_exits_2_and_is_never_a_lapse(
    watch: Watch, env: dict[str, str], state: str
) -> None:
    result = watch.run("--dry", RUN_ID, **env)
    assert result.returncode == 2, result.stdout
    assert f"hold-watch {RUN8}: {state} " in result.stdout
    assert "LAPSED" not in result.stdout


def test_dry_pass_ends_when_the_ic_measure_completed(watch: Watch) -> None:
    result = watch.run("--dry", RUN_ID, IC_DONE_AFTER="0", HOLD_ROW="1796016285 5 0")
    assert result.returncode == 0
    assert f"hold-watch {RUN8}: ENDED the run's ic_measure has completed" in result.stdout


def test_dry_pass_ends_when_the_timers_were_released(watch: Watch) -> None:
    watch.record.unlink()  # the gate still finds nothing wrong: an end, not a lapse
    result = watch.run("--dry", RUN_ID)
    assert result.returncode == 0
    assert "ENDED no quiesce record" in result.stdout


@pytest.mark.parametrize("bad", ["", "not-a-uuid", "x' or 'a'='a"])
def test_a_run_id_that_is_not_a_uuid_is_refused_before_any_query(watch: Watch, bad: str) -> None:
    result = watch.run("--dry", bad)
    assert result.returncode == 2
    assert not [c for c in watch.lab.calls() if "pin_gate" in c]


def test_the_loop_logs_each_pass_marks_the_first_lapse_once_and_exits_on_its_own(
    watch: Watch,
) -> None:
    result = watch.run(RUN_ID, IC_DONE_AFTER="3", HOLD_ROW="1796016285 1 0")
    assert result.returncode == 0, result.stderr
    states = [line.split(f"hold-watch {RUN8}: ")[1].split(" ")[0] for line in watch.log_lines()]
    assert states == ["LAPSED", "LAPSED", "LAPSED", "ENDED"]
    marker = watch.dir / f"HOLD_LAPSED-{RUN8}"
    assert (
        marker.read_text() == watch.log_lines()[0] + "\n"
    )  # written at the first lapse, not rewritten
    assert result.stdout.splitlines() == watch.log_lines()


def test_an_unreadable_pass_leaves_no_marker(watch: Watch) -> None:
    result = watch.run(RUN_ID, IC_DONE_AFTER="2", HOLD_FAIL="1")
    assert result.returncode == 0
    assert {line.split(f"hold-watch {RUN8}: ")[1].split(" ")[0] for line in watch.log_lines()} == {
        "UNREADABLE",
        "ENDED",
    }
    assert not (watch.dir / f"HOLD_LAPSED-{RUN8}").exists()


def test_the_watcher_only_reads() -> None:
    text = (SCRIPTS / "hold_watch.sh").read_text()
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    assert not re.search(r"\b(INSERT|UPDATE|DELETE|TRUNCATE|ALTER|DROP)\b", code)
    assert not re.search(r"systemctl\s+(start|stop|restart|enable|disable|mask|kill)", code)
    assert not re.search(r"--(quiesce|release|new-run)|ConfigService|\.set\(", code)
    assert "COLLECT_REFUSALS=1" in code  # the gate never writes the launchers' status file


@pytest.mark.parametrize("status", ["failed", "completed"])
def test_the_watcher_ends_when_its_run_is_failed_or_completed(watch: Watch, status: str) -> None:
    result = watch.run(RUN_ID, RUN_STATUS=status, HOLD_ROW="1796016285 5 0")
    assert result.returncode == 0
    assert [line.split(f"{RUN8}: ")[1] for line in watch.log_lines()] == [
        f"ENDED the run is {status}"
    ]


def test_an_abandoned_run_ends_the_watcher_at_its_lifetime(watch: Watch) -> None:
    result = watch.run(
        RUN_ID, HOLD_WATCH_MAX_H="0"
    )  # the run stays started, the record stays, the hold is intact
    assert result.returncode == 0
    (line,) = watch.log_lines()
    assert f"hold-watch {RUN8}: ENDED the watcher reached its lifetime of 0 h" in line

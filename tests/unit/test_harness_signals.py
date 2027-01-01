"""Harness signals logger (tools/harness_signals.py, todo 685): sessions from the session records,
the summary and its coverage on planted JSONL, notes, the git facts, and that the timer's entry
point opens no database connection."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from tools import harness_signals as hs

T0 = datetime(2026, 11, 28, 0, 0, tzinfo=UTC)
REPO = Path(__file__).resolve().parents[2]
GIT_ENV = {
    "GIT_AUTHOR_NAME": "t",
    "GIT_AUTHOR_EMAIL": "t@example.com",
    "GIT_COMMITTER_NAME": "t",
    "GIT_COMMITTER_EMAIL": "t@example.com",
}


@pytest.fixture(autouse=True)
def _no_live_alertmanager(monkeypatch):
    """`--lead-idle` runs here never ask the host's Alertmanager."""
    monkeypatch.setattr(hs, "ALERTMANAGER_URL", "http://127.0.0.1:9")


def _record(pid: int, cwd: str, status: str, proc_start: str, **extra) -> dict:
    base = {
        "pid": pid,
        "cwd": cwd,
        "name": f"indicagent-{pid}",
        "status": status,
        "statusUpdatedAt": int(T0.timestamp() * 1000),
        "procStart": proc_start,
        "sessionId": "secret-id",
        "messagingSocketPath": "/run/x.sock",
    }
    return {**base, **extra}


def _write(directory: Path, name: str, record) -> None:
    (directory / f"{name}.json").write_text(json.dumps(record))


def test_sessions_of_this_project_with_gone_and_malformed_ones(tmp_path: Path) -> None:
    root, wt = Path("/home/bg/dev/indicagent"), Path("/home/bg/dev/indicagent-wt-x")
    _write(tmp_path, "1", _record(1, str(root), "idle", "100"))
    _write(tmp_path, "2", _record(2, str(wt / "sub"), "busy", "200"))
    _write(tmp_path, "3", _record(3, "/home/bg/dev/indicagentX", "busy", "300"))  # not a worktree
    _write(tmp_path, "4", _record(4, str(root), "idle", "400"))  # the pid now runs another process
    _write(tmp_path, "5", _record(5, str(root), "busy", "1", name=None))
    no_pid = {k: v for k, v in _record(6, str(root), "busy", "1").items() if k != "pid"}
    _write(tmp_path, "6", no_pid)
    _write(tmp_path, "7", _record(7, str(root), "busy", "1", statusUpdatedAt="soon"))
    _write(tmp_path, "8", [1, 2])
    (tmp_path / "9.json").write_text("{not json")
    starts = {1: "100", 2: "200", 4: "999", 7: "1"}
    found, unreadable = hs.sessions(tmp_path, [root, wt], starts.get)
    assert [(s["pid"], s["status"], s["alive"]) for s in found] == [
        (1, "idle", True),
        (2, "busy", True),
        (4, "idle", False),
        (7, "busy", True),
    ]
    assert found[0]["status_since"] == "2026-11-28T00:00:00Z" and found[3]["status_since"] is None
    assert unreadable == 4  # no name, no pid, a list, broken JSON: counted, never fatal
    assert all(set(s) == {"name", "pid", "status", "status_since", "alive"} for s in found)


def _snap(
    minute: int,
    statuses: dict[str, str],
    failed: list[str] | None = None,
    since: dict[str, datetime | None] | None = None,
) -> dict:
    """A snapshot at `minute`. A session's status began an hour before T0, so it is past every idle
    threshold, unless `since` gives its start (None: a status of unknown age)."""
    starts = {n: T0 - timedelta(hours=1) for n in statuses} | (since or {})
    return {
        "kind": "snapshot",
        "ts": hs._iso(T0 + timedelta(minutes=minute)),
        "sessions": [
            {
                "name": n,
                "pid": 1,
                "status": s,
                "status_since": None if starts[n] is None else hs._iso(starts[n]),
                "alive": s != "gone",
            }
            for n, s in statuses.items()
        ],
        "sessions_unreadable": 0,
        "claims": {"open": 0, "stale": 0},
        "origin_main": {
            "sha": f"sha{minute}",
            "ci": "fail" if failed else "pass",
            "failed_checks": failed or [],
        },
    }


def test_the_summary_pairs_idle_with_outcome_and_states_its_coverage(tmp_path: Path) -> None:
    log = tmp_path / "signals.jsonl"
    records = [
        _snap(-5, {"a": "busy"}),  # before the window: only its part inside counts
        _snap(5, {"a": "idle", "b": "busy"}),
        _snap(15, {"a": "idle", "b": "busy"}, failed=["Unit Tests"]),
        _snap(25, {"a": "busy", "b": "gone"}),
        _snap(35, {"a": "busy"}),
        _snap(135, {"a": "idle"}),  # 100 minutes after the last: the timer was off
        _snap(145, {"a": "idle"}),
        hs.note(T0 + timedelta(minutes=6), "owner_intervention", "poked a"),
        hs.note(T0 + timedelta(minutes=7), "review_test_gap", "no test of x"),
    ]
    for record in records:
        hs.append(log, record)
    with log.open("a") as handle:
        handle.write('{"kind": "snapsh')  # a torn last write
    read, torn = hs.read_log(log)
    assert torn == 1 and len(read) == len(records)
    commits = [T0 + timedelta(minutes=m) for m in (15, 25)] + [T0 - timedelta(days=9)]
    closed = [
        {
            "todo": "1-a.md",
            "closed_at": T0 + timedelta(minutes=25),
            "filed": date(2026, 11, 25),
            "priority": "P1",
        },
        {
            "todo": "2-b.md",
            "closed_at": T0 + timedelta(minutes=25),
            "filed": None,
            "priority": "P3",
        },
    ]
    now = T0 + timedelta(days=1)
    out = hs.summarize(read, commits, closed, now, days=1)
    # covered: 0-5 (the earlier snapshot's part), 5-35, 35-55 (held, the next is 100 minutes on)
    # and 135-165 (the last snapshot holds for two cadences): 85 of 1,440 minutes
    assert out["coverage"]["covered_share"] == round(85 / 1440, 3)
    assert out["coverage"]["last_snapshot_age_minutes"] == 1440 - 145
    # a: busy 0-5, idle 5-25, busy 25-55, idle 135-165; b: busy 5-25, then gone
    assert out["activity"]["idle_minutes_by_session"] == {"a": 50.0, "b": 0.0}
    assert out["activity"]["minutes_by_status"] == {"busy": 55.0, "idle": 50.0}
    assert out["activity"]["idle_minutes_per_covered_hour"] == round(50 / (85 / 60), 2)
    assert out["outcome"]["landings"] == 2 and out["outcome"]["todos_closed"] == 2
    assert out["outcome"]["p0_p1_closed"] == 1
    assert out["outcome"]["filed_to_closed_days_median"] == 3
    assert out["ci_red_commits"] == ["sha15"]
    assert out["notes"] == {"owner_intervention": 1, "review_test_gap": 1}


def test_a_dead_timer_reads_as_low_coverage_not_as_no_idle_time() -> None:
    """Two snapshots on day 1 of a 14-day window, then nothing: before the review of todo 685
    this read as a little idle time and no missing data."""
    records = [_snap(0, {"a": "idle"}), _snap(10, {"a": "idle"})]
    out = hs.summarize(records, [], [], T0 + timedelta(days=14), days=14)
    assert out["coverage"]["covered_share"] == round(30 / (14 * 1440), 3)
    assert out["coverage"]["last_snapshot_age_minutes"] == 14 * 1440 - 10
    empty = hs.summarize([], [], [], T0, days=7)
    assert empty["coverage"]["covered_share"] == 0
    assert empty["coverage"]["last_snapshot_age_minutes"] is None
    assert empty["activity"]["idle_minutes_per_covered_hour"] is None
    # one snapshot a second ago (the first reading after install): no rate from a second of data
    first = hs.summarize([_snap(0, {"a": "idle"})], [], [], T0 + timedelta(seconds=1), days=1)
    assert first["activity"]["idle_minutes_per_covered_hour"] is None


def test_a_long_outage_between_few_snapshots_credits_nothing() -> None:
    """Gaps of 10 and 600 minutes: a median-based limit would have counted the outage."""
    records = [_snap(0, {"a": "idle"}), _snap(10, {"a": "idle"}), _snap(610, {"a": "idle"})]
    out = hs.summarize(records, [], [], T0 + timedelta(minutes=620), days=1)
    assert out["activity"]["idle_minutes_by_session"] == {"a": 40.0}  # 0-10, 10-30, 610-620


def test_the_cadence_is_the_timer_units() -> None:
    timer = hs.TIMER_UNIT.read_text()
    minutes = int(re.search(r"^OnCalendar=\*:0/(\d+)$", timer, re.M).group(1))
    assert timedelta(minutes=minutes) == hs.CADENCE


def test_a_summary_needs_a_day() -> None:
    with pytest.raises(ValueError, match="at least one day"):
        hs.summarize([], [], [], T0, days=0)
    with pytest.raises(SystemExit):
        hs.main(["--summary", "0"])


def test_a_note_class_comes_from_the_sop_list() -> None:
    assert hs.note(T0, "review_rule_breach", "x")["class"] == "review_rule_breach"
    with pytest.raises(ValueError, match="not one of"):
        hs.note(T0, "vibes", "x")


def _git(path: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(path), *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV},
    ).stdout.strip()


def _repo_with_origin(tmp_path: Path) -> Path:
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", str(origin))
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-q", "-b", "main")
    (repo / "f").write_text("x")
    _git(repo, "add", "f")
    _git(repo, "commit", "-qm", "c")
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "push", "-q", "origin", "main")
    _git(repo, "fetch", "-q", "origin")
    return repo


def test_ci_reds_are_finished_checks_that_did_not_pass_or_stand_aside(
    tmp_path: Path, monkeypatch
) -> None:
    repo = _repo_with_origin(tmp_path)

    def runs(_repo, _sha):
        conclusions = [
            ("a", "success"),
            ("b", "cancelled"),
            ("c", "timed_out"),
            ("d", "failure"),
            ("e", "skipped"),
        ]
        return [{"name": n, "status": "completed", "conclusion": c} for n, c in conclusions]

    local = hs.origin_main(repo, runs)
    assert local["ci"] == "error" and local["fetch_ok"] is True  # a local remote is not GitHub
    monkeypatch.setattr(hs.ci_status, "repo_of", lambda url: "o/r")
    out = hs.origin_main(repo, runs)
    assert out["failed_checks"] == ["c", "d"] and out["ci"] == "fail"
    # a final verdict for the same sha is reused: no second read of the API
    again = hs.origin_main(repo, lambda *_: pytest.fail("read the API again"), {"origin_main": out})
    assert again["failed_checks"] == ["c", "d"]


def test_git_facts_read_a_closed_todo_as_its_closing_commit_wrote_it(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    pending = repo / ".planning" / "todos" / "pending"
    pending.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    todo = pending / "7-x.md"
    todo.write_text("---\nstatus: pending\npriority: P1\nfiled: 2026-11-20\n---\n\n# x\n")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "file 7")
    done = repo / ".planning" / "todos" / "completed"
    done.mkdir()
    _git(repo, "mv", str(todo), str(done / "7-x.md"))
    _git(repo, "commit", "-qm", "close 7")
    _git(repo, "rm", "-q", str(done / "7-x.md"))  # condensed away later
    _git(repo, "commit", "-qm", "delete 7")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    commits, closed = hs.git_facts(repo, datetime.now(UTC) - timedelta(days=1))
    assert len(commits) == 3
    assert [(c["todo"], c["filed"], c["priority"]) for c in closed] == [
        ("7-x.md", date(2026, 11, 20), "P1")
    ]


def test_git_facts_count_a_deleted_todo_as_closed_and_a_deferred_one_as_open(
    tmp_path: Path,
) -> None:
    repo = tmp_path / "repo"
    pending = repo / ".planning" / "todos" / "pending"
    pending.mkdir(parents=True)
    _git(repo, "init", "-q", "-b", "main")
    for number in (8, 9):
        (pending / f"{number}-x.md").write_text(
            f"---\nstatus: pending\npriority: P2\nfiled: 2026-11-2{number - 8}\n---\n\n# {number}\n"
        )
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "file 8 and 9")
    (repo / ".planning" / "todos" / "deferred").mkdir()
    _git(repo, "mv", str(pending / "9-x.md"), str(pending.parent / "deferred" / "9-x.md"))
    _git(repo, "rm", "-q", str(pending / "8-x.md"))
    _git(repo, "commit", "-qm", "close 8, defer 9")
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _commits, closed = hs.git_facts(repo, datetime.now(UTC) - timedelta(days=1))
    assert [(c["todo"], c["filed"], c["priority"]) for c in closed] == [
        ("8-x.md", date(2026, 11, 20), "P2")
    ]


def test_the_timer_entry_point_loads_no_database_driver(tmp_path: Path) -> None:
    """The snapshot job as the timer runs it (logging, OTel, the snapshot), in a fresh process
    where every driver's connect entry point refuses (psycopg goes through libpq, below Python's
    sockets) and Python sockets refuse Postgres (TCP 5432 or its unix socket): the job still
    completes."""
    repo = _repo_with_origin(tmp_path)
    sessions = tmp_path / "sessions"
    sessions.mkdir()
    _write(sessions, "1", _record(os.getpid(), str(repo), "busy", "x"))
    log = tmp_path / "signals.jsonl"
    code = f"""
import sys
from datetime import UTC, datetime
from pathlib import Path
sys.path.insert(0, {str(REPO)!r})
import socket
_connect = socket.socket.connect
def _refuse_postgres(self, address):
    target = address if isinstance(address, str) else address[1]
    if target == 5432 or ".s.PGSQL" in str(target):
        raise SystemExit("the harness logger connected to Postgres")
    return _connect(self, address)
socket.socket.connect = _refuse_postgres
def _refuse(*a, **k):
    raise SystemExit("the harness logger opened a database connection")
import asyncpg, psycopg
psycopg.connect = psycopg.Connection.connect = psycopg.AsyncConnection.connect = _refuse
asyncpg.connect = asyncpg.create_pool = _refuse
from tools import harness_signals as hs
hs.REPO_ROOT = Path({str(repo)!r})
hs.snapshot_job(Path({str(log)!r}), datetime.now(UTC), Path({str(sessions)!r}))
"""
    done = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={**os.environ, **GIT_ENV, "OTEL_SDK_DISABLED": "true"},
        timeout=120,
        cwd=tmp_path,
    )
    assert done.returncode == 0, done.stderr[-2000:]
    (line,) = log.read_text().splitlines()
    record = json.loads(line)
    assert record["sessions"][0]["status"] == "busy" and record["origin_main"]["ci"] == "error"
    assert "lead_idle" in record and record["lead_idle"] is None  # one busy session: not idle
    assert "starved" in record and record["starved"] is None


def _idle_session(
    name: str,
    idle_minutes: float | None,
    status: str = "idle",
    alive: bool = True,
    pid: int = 1,
):
    since = None if idle_minutes is None else hs._iso(T0 - timedelta(minutes=idle_minutes))
    return {"name": name, "pid": pid, "status": status, "status_since": since, "alive": alive}


@pytest.mark.parametrize(
    ("sessions", "claimable", "fires"),
    [
        ([_idle_session("a", 25), _idle_session("b", 21)], 1, True),
        ([_idle_session("a", 25), _idle_session("b", 19)], 1, False),  # one over 20 minutes
        ([_idle_session("a", 25), _idle_session("b", 30, status="busy")], 1, False),
        ([_idle_session("a", 25), _idle_session("b", 30, alive=False)], 1, False),  # gone
        ([_idle_session("a", 25), _idle_session("b", None)], 1, False),  # idle since unknown
        ([_idle_session("a", 25), _idle_session("b", 30)], 0, False),  # nothing to claim
    ],
)
def test_lead_idle_is_two_sessions_idle_over_twenty_minutes_with_a_claimable_todo(
    sessions, claimable, fires
) -> None:
    state = hs.lead_idle(sessions, claimable, T0)
    assert (state is not None) is fires
    if fires:
        assert state == {"idle_sessions": ["a", "b"], "claimable": claimable}


@pytest.mark.parametrize(
    ("sessions", "claimable", "lead_idle_fires", "starved_fires"),
    [
        ([_idle_session("a", 25), _idle_session("b", 30)], 1, True, False),
        ([_idle_session("a", 25), _idle_session("b", 30)], 0, False, True),
        ([_idle_session("a", 25), _idle_session("b", 5)], 0, False, False),  # one long-idle only
        ([_idle_session("a", 25), _idle_session("b", None)], 0, False, False),  # unknown age
    ],
)
def test_starved_is_the_lead_idle_test_with_no_claimable_todo(
    sessions, claimable, lead_idle_fires, starved_fires
) -> None:
    assert (hs.lead_idle(sessions, claimable, T0) is not None) is lead_idle_fires
    state = hs.starved(sessions, claimable, T0)
    assert (state is not None) is starved_fires
    if starved_fires:
        assert state == {"idle_sessions": ["a", "b"], "claimable": 0}


def test_claimable_todos_are_pending_unclaimed_and_marked_claimable(tmp_path: Path) -> None:
    pending = tmp_path / "pending"
    pending.mkdir()
    (tmp_path / "completed").mkdir()
    head = "---\nstatus: pending\nclaimable: true\n"
    (pending / "1-free.md").write_text(head + "---\n\n# free\n")
    (pending / "2-taken.md").write_text(
        head + "claimed_by: indicagent-aa\nclaimed_at: 2026-11-28T00:00:00+00:00\n---\n\n# t\n"
    )
    (pending / "3-held.md").write_text("---\nstatus: pending\nclaimable: false\n---\n\n# h\n")
    (pending / "4-none.md").write_text("# no frontmatter\n")
    (tmp_path / "completed" / "5-done.md").write_text(head + "---\n\n# done\n")
    assert hs.claimable_count(tmp_path, T0) == 1


def test_fixes_sha_commits_count_only_a_body_line_that_starts_with_the_marker() -> None:
    messages = [
        (T0, "ci_status: poll every 60 s\n\nfixes 1a2b3c4d5 which sent no token"),
        (T0, "todo 9: two repairs\n\nFixes abcdef0.\nfixes deadbeefcafe1234"),  # one commit
        (T0, "todo 9 review fixes 1a2b3c4d5: a mid-sentence cite names a review round"),
        (T0, "todo 9\n\nthe change fixes 1a2b3c4d5 in prose"),
        (T0, "todo 10 landed\n\nprefixes are not fixes"),
        (T0, "todo 713 review: gate decode"),  # a review subject is not a repair marker
        (T0 - timedelta(days=9), "old\n\nfixes 1a2b3c4d5"),  # outside the window
    ]
    start, end = T0 - timedelta(days=1), T0 + timedelta(days=1)
    assert hs.fixes_sha_commits(messages, start, end) == 2


def test_the_summary_counts_lead_idle_snapshots_and_fixes_per_commit() -> None:
    idle = {"idle_sessions": ["a", "b"], "claimable": 2}
    records = [{**_snap(0, {"a": "idle"}), "lead_idle": idle}, _snap(10, {"a": "idle"})]
    commits = [T0 + timedelta(minutes=m) for m in (1, 2, 3, 4)]
    messages = [(commits[0], "review fix: x"), (commits[1], "y\n\nfixes 1a2b3c4d5")]
    out = hs.summarize(records, commits, [], T0 + timedelta(days=1), days=1, messages=messages)
    assert out["activity"]["lead_idle_snapshots"] == 1
    assert out["activity"]["starved_snapshots"] == 0
    assert out["outcome"]["fixes_sha_commits"] == 1  # "review fix: x" is not a repair marker
    assert out["outcome"]["fixes_sha_per_commit"] == 0.25
    bare = hs.summarize(records, [], [], T0 + timedelta(days=1), days=1)
    assert bare["outcome"]["fixes_sha_per_commit"] is None


def test_a_firing_whose_built_check_failed_stays_out_of_the_headline() -> None:
    idle = {"idle_sessions": ["a", "b"], "claimable": 2}
    records = [
        {**_snap(0, {"a": "idle"}), "lead_idle": idle},
        {**_snap(10, {"a": "idle"}), "lead_idle": idle, "built_check_error": "no origin/main"},
        {**_snap(20, {"a": "idle"}), "starved": idle, "built_check_error": "no origin/main"},
    ]
    out = hs.summarize(records, [], [], T0 + timedelta(days=1), days=1)
    assert out["activity"]["lead_idle_snapshots"] == 1
    assert out["activity"]["starved_snapshots"] == 0
    assert out["activity"]["idle_signal_snapshots_unverified"] == 2


# retro 2026-12-04 (lead e2 ruling): a long `shell` is idle, a waiter never hides it but is named;
# built or event-gated todos are not claimable.


@pytest.mark.parametrize(
    ("b", "fires"),
    [
        (_idle_session("b", 46, status="shell"), True),  # over 45 min of shell
        (_idle_session("b", 44, status="shell"), False),  # under 45 min of shell
        (_idle_session("b", 46, status="busy"), False),
        (_idle_session("b", None, status="shell"), False),  # age unknown
        (_idle_session("b", 90, status="shell", alive=False), False),  # gone
    ],
)
def test_a_long_shell_is_idle(b, fires) -> None:
    sessions = [_idle_session("a", 25), b]
    assert (hs.lead_idle(sessions, 1, T0) is not None) is fires
    assert (hs.starved(sessions, 0, T0) is not None) is fires


def test_a_waiter_does_not_hide_an_idle_session_and_the_alert_names_it() -> None:
    sessions = [_idle_session("a", 25), _idle_session("b", 46, status="shell")]
    waiting = {"b": ["the 1d record"], "c": ["a busy session's waiter"]}
    assert hs.lead_idle(sessions, 1, T0, waiting) == {
        "idle_sessions": ["a", "b"],
        "claimable": 1,
        "waiting_on": {"b": ["the 1d record"]},
    }
    assert hs.starved(sessions, 0, T0, waiting)["waiting_on"] == {"b": ["the 1d record"]}
    assert "waiting_on" not in hs.lead_idle(sessions, 1, T0)


def _pending(tmp_path: Path, name: str, extra: str = "") -> None:
    (tmp_path / "pending").mkdir(exist_ok=True)
    (tmp_path / "pending" / name).write_text(
        f"---\nstatus: pending\nclaimable: true\n{extra}---\n\n# x\n"
    )


def test_built_and_event_gated_todos_are_not_claimable(tmp_path: Path) -> None:
    _pending(tmp_path, "701-free.md")
    _pending(tmp_path, "702-built.md")
    _pending(tmp_path, "703-gated.md", "claimable_after: the intraday stage starts\n")
    asked: list[list[int]] = []

    def built(numbers: list[int]) -> set[int]:
        asked.append(numbers)
        return {702}

    assert hs.claimable_count(tmp_path, T0, built) == 1
    assert asked == [[701, 702]]  # the gated todo is never asked about
    assert hs.claimable_count(tmp_path, T0) == 2  # no built check: both free ones count
    assert hs.claimable_count(tmp_path, T0, lambda numbers: set()) == 2


def test_a_failed_built_check_overcounts_loudly(tmp_path: Path, monkeypatch) -> None:
    todos = tmp_path / ".planning" / "todos"
    todos.mkdir(parents=True)
    _pending(todos, "701-free.md")

    def broken(repo: Path):
        def check(numbers):
            raise RuntimeError("no origin/main")

        return check

    monkeypatch.setattr(hs, "built_numbers", broken)
    assert hs.claimable_now(tmp_path, T0) == (1, "no origin/main")


def test_a_waiter_counts_while_its_process_lives(tmp_path: Path) -> None:
    starts = {11: "100", 12: "200"}
    proc = starts.get
    hs.register_waiter(tmp_path, "indicagent-aa", 11, "the record", T0, proc)
    hs.register_waiter(tmp_path, "indicagent-bb", 12, "the repro", T0, proc)
    (tmp_path / "indicagent-cc.13.json").write_text("{not json")
    assert hs.waiting_sessions(tmp_path, proc) == {
        "indicagent-aa": ["the record"],
        "indicagent-bb": ["the repro"],
    }
    starts[12] = "999"  # pid 12 reused by another process: the waiter is gone
    del starts[11]  # pid 11 exited
    assert hs.waiting_sessions(tmp_path, proc) == {}
    assert hs.waiting_sessions(tmp_path / "missing", proc) == {}


def test_a_waiter_must_be_a_running_process_of_a_named_session(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="not running"):
        hs.register_waiter(tmp_path, "indicagent-aa", 11, "x", T0, lambda pid: None)
    with pytest.raises(ValueError, match="session name"):
        hs.register_waiter(tmp_path, "../etc", 11, "x", T0, lambda pid: "1")
    assert not list(tmp_path.glob("*.json"))


def test_a_new_waiter_prunes_its_sessions_dead_records(tmp_path: Path) -> None:
    starts = {11: "100", 12: "200", 13: "300"}
    hs.register_waiter(tmp_path, "indicagent-aa", 11, "one", T0, starts.get)
    hs.register_waiter(tmp_path, "indicagent-bb", 13, "other", T0, starts.get)
    del starts[11], starts[13]
    hs.register_waiter(tmp_path, "indicagent-aa", 12, "two", T0, starts.get)
    names = sorted(p.name for p in tmp_path.glob("*.json"))
    assert names == ["indicagent-aa.12.json", "indicagent-bb.13.json"]  # other sessions untouched


def test_an_unnumbered_pending_file_is_not_a_claimable_todo(tmp_path: Path) -> None:
    _pending(tmp_path, "notes.md")
    _pending(tmp_path, "701-free.md")
    assert hs.claimable_count(tmp_path, T0) == 1


def test_waiters_live_in_the_main_checkout_even_from_a_worktree(tmp_path: Path) -> None:
    repo = _repo_with_origin(tmp_path)
    tree = tmp_path / "wt"
    _git(repo, "worktree", "add", "--detach", str(tree))
    assert hs.main_checkout(tree).resolve() == repo.resolve()
    assert hs.main_checkout(repo).resolve() == repo.resolve()
    assert hs.main_checkout(tmp_path / "not-a-repo") == tmp_path / "not-a-repo"


def test_the_log_and_the_waiters_are_the_main_checkouts() -> None:
    root = hs.main_checkout(hs.REPO_ROOT)
    assert hs.LOG_PATH == root / "logs" / "harness" / "signals.jsonl"
    assert hs.WAITERS_DIR == root / "logs" / "harness" / "waiters"


def test_timer_defers_counts_skipped_runs_in_the_window(tmp_path: Path) -> None:
    log = tmp_path / "timer_defer.log"
    assert hs.timer_defers(log, T0) == {}  # a missing log is no skips
    log.write_text(
        "2026-11-27T10:00:00Z DEFER audit.service heavy job live: pids 1\n"
        "2026-11-27T22:00:00Z DEFER audit.service heavy job live: pids 1\n"
        "2026-11-26T10:00:00Z DEFER audit.service older than the window\n"
        "garbage line\n"
        "not-a-time DEFER audit.service bad stamp\n"
    )
    assert hs.timer_defers(log, T0) == {"audit.service": 2}


CHAIN_NOW = datetime(2026, 12, 5, 12, 0, tzinfo=UTC)


def _chain_tree(tmp_path: Path, status: list[str], loads: dict[str, str]) -> tuple[Path, Path]:
    root = tmp_path
    (root / "logs" / "lead" / "state").mkdir(parents=True, exist_ok=True)
    script = root / "logs" / "lead" / "chain-x.armed.20261205T030018Z.sh"
    script.write_text("#!/bin/bash\nST=logs/lead/state\n")
    out = root / "logs" / "lead" / "chain-x.out"
    out.write_text("\n".join(status) + "\n")
    for year, text in loads.items():
        (root / "logs" / "lead" / "state" / f"load_{year}.out").write_text(text)
    return script, out


def test_chain_state_refusals_older_than_thirty_minutes_are_stalled(tmp_path: Path) -> None:
    refused = [
        f"2026-12-05T{h:02d}:{m:02d}:00Z host gate refused: REFUSED: another heavy job is live"
        for h in (10, 11)
        for m in (0, 20, 40)
    ]
    script, out = _chain_tree(tmp_path, ["2026-12-05T06:49:42Z year 2025 done", *refused], {})
    state = hs.chain_state("x", script, out, CHAIN_NOW, tmp_path)
    assert (
        state["stalled"]
        and state["refused_minutes"] == 120.0
        and state["last_refusal_age_s"] == 1200
    )
    fresh = hs.chain_state("x", script, out, datetime(2026, 12, 5, 10, 10, tzinfo=UTC), tmp_path)
    assert not fresh["stalled"] and fresh["refused_minutes"] == 10.0


def test_chain_state_a_line_after_the_refusals_ends_the_run(tmp_path: Path) -> None:
    status = [
        "2026-12-05T10:00:00Z host gate refused: REFUSED: x",
        "2026-12-05T10:50:00Z year 2025: load",
    ]
    script, out = _chain_tree(tmp_path, status, {})
    assert hs.chain_state("x", script, out, CHAIN_NOW, tmp_path)["refused_minutes"] == 0.0


LOAD_2025 = "2025 spans: {'loaded': 1000, 'trimmed': 5}\n2025 5m: 250 files in 5000s | bars out 30000000 | x\n"


def test_chain_state_projects_the_year_from_the_last_completed_year(tmp_path: Path) -> None:
    status = ["2026-12-05T06:00:00Z year 2025 done", "2026-12-05T11:00:00Z year 2024: load"]
    script, out = _chain_tree(
        tmp_path, status, {"2025": LOAD_2025, "2024": "2024 spans: {'loaded': 500}\n"}
    )
    state = hs.chain_state("x", script, out, CHAIN_NOW, tmp_path)
    assert state["year"] == "2024" and state["rows_per_s"] == 6000
    assert state["projected_finish"] == "2026-12-05T11:41:40Z" and state["slow"] is False


def test_chain_state_flags_a_year_projected_or_running_past_twice_the_budget(
    tmp_path: Path,
) -> None:
    status = ["2026-12-05T06:00:00Z year 2025 done", "2026-12-05T11:00:00Z year 2024: load"]
    big = {
        "2025": LOAD_2025,
        "2024": "2024 spans: {'loaded': 4000}\n",
    }  # four times the spans: 20,000 s projected
    script, out = _chain_tree(tmp_path, status, big)
    assert hs.chain_state("x", script, out, CHAIN_NOW, tmp_path)["slow"] is True
    script2, out2 = _chain_tree(
        tmp_path,
        ["2026-12-05T06:00:00Z year 2025 done", "2026-12-05T04:00:00Z year 2024: load"],
        {"2025": LOAD_2025, "2024": "2024 spans: {'loaded': 500}\n"},
    )
    assert (
        hs.chain_state("x", script2, out2, CHAIN_NOW, tmp_path)["slow"] is True
    )  # eight hours in, past 2 x 7,200 s


def test_chain_state_a_finished_year_has_no_projection(tmp_path: Path) -> None:
    status = ["2026-12-05T10:00:00Z year 2025: load", "2026-12-05T11:00:00Z year 2025 done"]
    script, out = _chain_tree(tmp_path, status, {"2025": LOAD_2025})
    assert "projected_finish" not in hs.chain_state("x", script, out, CHAIN_NOW, tmp_path)


def test_armed_chains_find_live_bash_chain_scripts_only(tmp_path: Path) -> None:
    script, _ = _chain_tree(tmp_path, ["2026-12-05T11:59:00Z armed"], {})
    from tools import proc

    procs = {
        7: proc.Proc(7, 1, 7, 0, f"bash {script}"),
        8: proc.Proc(8, 1, 8, 0, f"tail -f {script}"),  # not bash: a reader of the script
        9: proc.Proc(9, 1, 9, 0, "bash logs/lead/other.sh"),
    }
    found = hs.armed_chains(tmp_path, CHAIN_NOW, procs)
    assert [(c["chain"], c["pid"], c["last_line_age_s"]) for c in found] == [("x", 7, 60)]


def test_dimm_max_c_needs_both_sensors_and_takes_the_hotter(tmp_path: Path) -> None:
    from tools.harness_signals import dimm_max_c

    def sensor(name: str, value: str) -> Path:
        d = tmp_path / name
        d.mkdir()
        (d / "name").write_text("spd5118")
        (d / "temp1_input").write_text(value)
        return d

    hwmon = tmp_path / "hwmon"
    hwmon.mkdir()
    sensor(hwmon / "hwmon1", "45200")  # a spd5118 reading 45.2C
    assert dimm_max_c(hwmon) is None  # one sensor: never reads cool
    sensor(hwmon / "hwmon2", "43850")
    assert dimm_max_c(hwmon) == 45
    (hwmon / "hwmon3").mkdir()
    (hwmon / "hwmon3" / "name").write_text("nvme")  # another chip is not a DIMM
    (hwmon / "hwmon3" / "temp1_input").write_text("90000")
    assert dimm_max_c(hwmon) == 45
    (hwmon / "hwmon1" / "temp1_input").write_text("not-a-number")
    assert dimm_max_c(hwmon) is None  # a bad read is dropped, leaving one sensor


def test_last_watchdog_event_reads_the_newest_and_its_age(tmp_path: Path) -> None:
    from datetime import UTC, datetime, timedelta

    from tools.harness_signals import last_watchdog_event

    log = tmp_path / "family10_dimm_temp.log"
    assert last_watchdog_event(log) is None
    now = datetime.now(UTC)
    old = (now - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ")
    recent = (now - timedelta(minutes=4)).strftime("%Y-%m-%dT%H:%M:%SZ")
    log.write_text(
        f"{old} pid=1 max_c=80 rss_mb=1 paused=0\n"
        f"{old} watchdog STOP at 80C\n"
        f"{recent} watchdog CONT at 74C\n"
    )
    event = last_watchdog_event(log)
    assert event == {"event": "cont", "at_c": 74, "age_s": None} or (
        event
        and event["event"] == "cont"
        and event["at_c"] == 74
        and event["age_s"] is not None
        and abs(event["age_s"] - 240) < 60
    )
    log.write_text(f"{now.strftime('%Y-%m-%dT%H:%M:%SZ')} ABORT watchdog killed pgid 9\n")
    assert last_watchdog_event(log)["event"] == "kill"
    log.write_text("2026-12-05T10:00:00Z pid=1 max_c=46 rss_mb=1 paused=0\n")
    assert last_watchdog_event(log) is None  # plain samples are not events


def test_snapshot_record_serialises_the_dimm_field(tmp_path: Path) -> None:
    """The snapshot's dict carries `dimm` and it survives the JSON write the timer does."""
    import json

    from tools import harness_signals as hs

    hwmon = tmp_path / "hwmon"
    hwmon.mkdir()
    for name, value in (("hwmon1", "51200"), ("hwmon2", "47500")):
        d = hwmon / name
        d.mkdir()
        (d / "name").write_text("spd5118")
        (d / "temp1_input").write_text(value)
    dlog = tmp_path / "dimm.log"
    dlog.write_text("2026-12-05T10:00:00Z watchdog STOP at 80C\n")
    record = {
        "kind": "snapshot",
        "dimm": hs.dimm_state(hwmon_root=hwmon, log=dlog),
    }
    assert record["dimm"]["max_c"] == 51
    assert record["dimm"]["last_watchdog_event"]["event"] == "stop"
    line = json.dumps(record, sort_keys=True) + "\n"
    assert json.loads(line)["dimm"]["last_watchdog_event"]["at_c"] == 80


# The live check of --lead-idle and the summary's idle minutes (retro 2026-12-20, shapes a and c)


def _spelled(minute: int, statuses: dict[str, str], since: datetime) -> dict:
    """A snapshot where every session's status began at `since`."""
    return _snap(minute, statuses, since={n: since for n in statuses})


def _live(sessions: Path, pid: int, name: str, status: str, age_minutes: int) -> None:
    """The record of a live process (its real pid and start time), `age_minutes` into `status`."""
    _write(
        sessions,
        pid,
        _record(
            pid,
            str(REPO),
            status,
            hs._proc_start(pid),
            name=name,
            statusUpdatedAt=int(
                (datetime.now(UTC) - timedelta(minutes=age_minutes)).timestamp() * 1000
            ),
        ),
    )


def test_ancestors_walk_up_to_init_and_stop_at_a_repeated_pid() -> None:
    assert hs.ancestors(10, {10: 20, 20: 30, 30: 10}.get) == [10, 20, 30]
    assert hs.ancestors(10, {10: 1}.get) == [10]
    assert hs.ancestors(10, {}.get) == [10]


def test_the_calling_session_is_the_nearest_ancestor_with_a_live_record(tmp_path: Path) -> None:
    _write(tmp_path, 200, _record(200, "/repo", "busy", "old-start", name="reused pid"))
    _write(tmp_path, 100, _record(100, "/repo", "busy", "s100", name="lead"))
    (tmp_path / "2.json").write_text("[1, 2]")  # a malformed ancestor record is skipped
    starts = {3: "s3", 200: "new-start", 100: "s100"}
    chain = {1: 2, 2: 3, 3: 200, 200: 100, 100: 1}
    assert hs.calling_session(tmp_path, 1, starts.get, chain.get) == 100
    assert hs.calling_session(tmp_path, 100, starts.get, chain.get) == 100  # its own record
    assert (
        hs.calling_session(tmp_path, 7, starts.get, chain.get) is None
    )  # no ancestor is a session


def test_the_live_check_fires_on_one_idle_worker_and_never_on_the_relay_or_the_caller() -> None:
    relay = _idle_session("/chief (Branch)", 90, status="shell", pid=5)
    lead = _idle_session("ok (Branch)", 30, pid=7)
    worker = _idle_session("indicagent-61", 25, pid=9)
    quiet = _idle_session("indicagent-62", 30, status="busy", pid=10)
    assert hs.worker_idle([relay, lead, worker, quiet], T0, {"indicagent-61": ["x"]}, 7) == {
        "workers": [worker],
        "waiting_on": {"indicagent-61": ["x"]},
    }
    assert hs.worker_idle([relay, lead, quiet], T0, None, 7) is None
    assert hs.worker_idle([relay, lead, worker], T0, None, 7) == {
        "workers": [worker],
        "waiting_on": {},
    }
    # a relay the caller names is never a worker, whatever its name
    assert hs.worker_idle([relay, lead, worker], T0, None, 7, ["indicagent-61"]) is None
    # a caller the walk could not find is not excluded: the signal may over-fire, never go quiet
    assert [s["name"] for s in hs.worker_idle([lead, quiet], T0, None, None)["workers"]] == [
        "ok (Branch)"
    ]


def test_the_live_check_lines_name_the_worker_its_age_and_what_it_waits_on() -> None:
    first = _idle_session("indicagent-61", 47, status="shell", pid=9)
    second = _idle_session("indicagent-62", 61, pid=10)
    state = hs.worker_idle([second, first], T0, {"indicagent-62": ["B1d sweep", "CI"]})
    assert hs.idle_worker_lines(state, T0) == [
        "IDLE WORKER indicagent-61: shell for 47 min; no recorded waiter",
        "IDLE WORKER indicagent-62: idle for 61 min; waits on B1d sweep; CI",
    ]


def test_the_snapshot_signals_still_count_every_session_and_need_two() -> None:
    """The snapshot path keeps its rule, so the summary's trend stays comparable: there the relay and
    the caller count, and one idle session never fires."""
    relay = _idle_session("/chief (Branch)", 30, pid=5)
    worker = _idle_session("indicagent-61", 30, pid=9)
    assert hs.lead_idle([relay, worker], 1, T0) == {
        "idle_sessions": ["/chief (Branch)", "indicagent-61"],
        "claimable": 1,
    }
    assert hs.starved([relay, worker], 0, T0) == {
        "idle_sessions": ["/chief (Branch)", "indicagent-61"],
        "claimable": 0,
    }
    assert hs.lead_idle([worker], 1, T0) is None
    assert hs.starved([worker], 0, T0) is None


def test_the_live_check_exit_code_is_the_worker_test_alone(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sessions, waiters = tmp_path / "sessions", tmp_path / "waiters"
    sessions.mkdir()
    worker, caller = os.getpid(), os.getppid()
    _live(sessions, 1, "/chief (Branch)", "shell", 120)  # pid 1 is alive on every host
    _live(sessions, caller, "ok (Branch)", "shell", 90)
    _live(sessions, worker, "indicagent-61", "shell", 30)
    monkeypatch.setattr(hs, "SESSIONS_DIR", sessions)
    monkeypatch.setattr(hs, "WAITERS_DIR", waiters)
    monkeypatch.setattr(hs, "claimable_now", lambda root, at: (0, None))
    monkeypatch.setattr(hs, "calling_session", lambda *a, **k: caller)
    assert hs.main(["--lead-idle"]) == 0  # the relay and the caller idle, no worker
    assert capsys.readouterr().out.splitlines()[0] == "idle workers: none"

    _live(sessions, worker, "indicagent-61", "shell", 50)
    hs.register_waiter(waiters, "indicagent-61", worker, "the 1d record", datetime.now(UTC))
    assert hs.main(["--lead-idle"]) == 1
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith(
        "IDLE WORKER indicagent-61: shell for 50 min; waits on the 1d record"
    )
    assert lines[1].startswith("lead_idle:") and lines[2].startswith("starved:")


def test_idle_minutes_count_a_shell_spell_after_forty_five_minutes_and_not_before() -> None:
    hour = T0 + timedelta(minutes=60)
    shell = [_spelled(m, {"w": "shell"}, T0) for m in range(0, 61, 10)]
    assert hs.idle_minutes(shell, T0, T0 + timedelta(minutes=45)) == {}
    assert hs.idle_minutes(shell, T0, T0 + timedelta(minutes=46)) == {"w": 1.0}
    assert hs.idle_minutes(shell, T0, hour) == {"w": 15.0}
    idle = [_spelled(m, {"w": "idle"}, T0) for m in range(0, 61, 10)]
    assert hs.idle_minutes(idle, T0, hour) == {"w": 40.0}  # `idle` grows old at 20 minutes
    busy = [_spelled(m, {"w": "busy"}, T0) for m in range(0, 61, 10)]
    assert hs.idle_minutes(busy, T0, hour) == {}
    unknown = [_snap(m, {"w": "idle"}, since={"w": None}) for m in range(0, 61, 10)]
    assert hs.idle_minutes(unknown, T0, hour) == {}


def test_a_spell_that_began_before_the_window_counts_from_its_own_start() -> None:
    snaps = [_spelled(m, {"w": "idle"}, T0 - timedelta(minutes=15)) for m in range(0, 31, 10)]
    assert hs.idle_minutes(snaps, T0, T0 + timedelta(minutes=30)) == {"w": 25.0}


def test_the_relays_idle_minutes_stay_in_the_list_and_leave_the_per_hour_rate() -> None:
    relay, worker = "/chief (Branch)", "indicagent-61"
    hour = T0 + timedelta(minutes=60)
    snaps = [_spelled(m, {relay: "idle", worker: "busy"}, T0) for m in range(0, 61, 10)]
    out = hs.summarize(snaps, [], [], hour, days=1)
    assert out["activity"]["idle_minutes_by_session"] == {relay: 40.0, worker: 0.0}
    assert out["activity"]["idle_minutes_per_covered_hour"] == 0.0
    snaps = [_spelled(m, {relay: "idle", worker: "idle"}, T0) for m in range(0, 61, 10)]
    out = hs.summarize(snaps, [], [], hour, days=1)
    assert out["activity"]["idle_minutes_by_session"] == {relay: 40.0, worker: 40.0}
    assert out["activity"]["idle_minutes_per_covered_hour"] == 40.0
    assert out["activity"]["minutes_by_status"] == {"idle": 120.0}


def test_the_live_check_takes_the_relays_name_because_a_name_derives_from_a_first_prompt(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sessions, waiters = tmp_path / "sessions", tmp_path / "waiters"
    sessions.mkdir()
    me, caller = os.getpid(), os.getppid()
    _live(sessions, 1, "indicagent-41", "idle", 120)  # the relay, under a derived name
    _live(sessions, caller, "ok (Branch)", "shell", 90)
    _live(sessions, me, "indicagent-61", "busy", 5)
    monkeypatch.setattr(hs, "SESSIONS_DIR", sessions)
    monkeypatch.setattr(hs, "WAITERS_DIR", waiters)
    monkeypatch.setattr(hs, "claimable_now", lambda root, at: (0, None))
    monkeypatch.setattr(hs, "calling_session", lambda *a, **k: caller)
    monkeypatch.setattr(hs, "RELAYS_FILE", tmp_path / "no-relays.txt")  # not in the file either
    assert hs.main(["--lead-idle"]) == 1  # unnamed, the relay reads as an idle worker
    first = capsys.readouterr().out.splitlines()[0]
    assert first.startswith("IDLE WORKER indicagent-41: idle for 120 min")
    assert hs.main(["--lead-idle", "--relay", "indicagent-41"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == "idle workers: none"


def test_relay_names_come_from_the_chiefs_file_and_skip_blank_and_comment_lines(
    tmp_path: Path,
) -> None:
    path = tmp_path / "relays.txt"
    assert hs.relay_names(path) == []  # no file yet: only a `/chief` name is a relay
    path.write_text(
        "indicagent-41\n\n# a comment, not a name\n/chief (Branch)\nindicagent-41\n  indicagent-77  \n"
    )
    assert hs.relay_names(path) == ["indicagent-41", "/chief (Branch)", "indicagent-77"]
    assert hs.is_relay("/chief (Branch)") and hs.is_relay("indicagent-41", ["indicagent-41"])
    assert not hs.is_relay("indicagent-61", ["indicagent-41"])


def test_the_summary_rate_leaves_out_a_relay_named_in_the_file() -> None:
    relay, worker = "indicagent-41", "indicagent-61"
    hour = T0 + timedelta(minutes=60)
    snaps = [_spelled(m, {relay: "idle", worker: "idle"}, T0) for m in range(0, 61, 10)]
    out = hs.summarize(snaps, [], [], hour, days=1)  # the file not read: both count as workers
    assert out["activity"]["idle_minutes_per_covered_hour"] == 80.0
    out = hs.summarize(snaps, [], [], hour, days=1, relays=[relay])
    assert out["activity"]["idle_minutes_per_covered_hour"] == 40.0
    assert out["activity"]["idle_minutes_by_session"] == {relay: 40.0, worker: 40.0}


def test_the_live_check_and_the_summary_read_the_relays_file_by_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    sessions, waiters = tmp_path / "sessions", tmp_path / "waiters"
    sessions.mkdir()
    relays = tmp_path / "relays.txt"
    relays.write_text("indicagent-41\n")
    monkeypatch.setattr(hs, "RELAYS_FILE", relays)
    me, caller = os.getpid(), os.getppid()
    _live(sessions, 1, "indicagent-41", "idle", 120)  # the relay, under a derived name
    _live(sessions, caller, "ok (Branch)", "shell", 90)
    _live(sessions, me, "indicagent-61", "busy", 5)
    monkeypatch.setattr(hs, "SESSIONS_DIR", sessions)
    monkeypatch.setattr(hs, "WAITERS_DIR", waiters)
    monkeypatch.setattr(hs, "claimable_now", lambda root, at: (0, None))
    monkeypatch.setattr(hs, "calling_session", lambda *a, **k: caller)
    assert hs.main(["--lead-idle"]) == 0  # no flag: the file names the relay
    assert capsys.readouterr().out.splitlines()[0] == "idle workers: none"
    seen = {}

    def fake_summarize(*args) -> dict:
        seen["relays"] = args[6]
        return {"coverage": {}}

    monkeypatch.setattr(hs, "summarize", fake_summarize)
    monkeypatch.setattr(hs, "read_log", lambda *a, **k: ([], 0))
    monkeypatch.setattr(hs, "git_facts", lambda *a, **k: ([], []))
    monkeypatch.setattr(hs, "commit_messages", lambda *a, **k: [])
    assert hs.main(["--summary", "1", "--log", str(tmp_path / "signals.jsonl")]) == 0
    capsys.readouterr()
    assert seen["relays"] == ["indicagent-41"]


def test_two_or_more_idle_counts_only_the_overlap():
    snap = {
        "ts": "2026-12-25T12:00:00Z",
        "claimable": 1,
        "sessions": [
            {"name": n, "alive": True, "status": "idle", "status_since": since}
            for n, since in (
                ("a", "2026-12-25T00:00:00Z"),
                ("b", "2026-12-25T00:00:00Z"),
                ("/chief", "2026-12-25T00:00:00Z"),
            )
        ],
    }
    start = hs._parse("2026-12-25T00:00:00Z")
    end = hs._parse("2026-12-26T00:00:00Z")
    assert hs.multi_idle_minutes([snap], start, end) == hs.HOLD.total_seconds() / 60
    assert hs.multi_idle_minutes([snap], start, end, at_least=3) == 0.0
    # nothing to take, or a count the built check could not confirm: not the lead's failure
    assert hs.multi_idle_minutes([snap | {"claimable": 0}], start, end) == 0.0
    assert hs.multi_idle_minutes([snap | {"built_check_error": "x"}], start, end) == 0.0


def _firing(name: str, severity: str = "warning", since: str = "2026-11-27T20:10:00.1Z", **labels):
    return {
        "labels": {"alertname": name, "severity": severity, **labels},
        "annotations": {"summary": f"{name} summary"},
        "startsAt": since,
    }


def test_every_firing_alert_is_its_own_line_but_the_ones_a_todo_tracks() -> None:
    """No receiver delivers an alert (2026-12-31), so the heartbeat is where one is read."""
    alerts = [
        _firing("DeadTupleRatioHigh", relname="chunk"),
        _firing("CompressionCoverageGap", table="t"),
        _firing("OneshotJobFailed", job_name="b"),
        _firing("OneshotJobFailed", job_name="a", since="2026-11-27T19:00:00Z"),
        _firing("BorrowCaptureMissed"),
        _firing("ServiceUpAbsent", "critical"),
    ]
    del alerts[4]["labels"]["severity"]
    assert hs.alert_lines(alerts) == [
        "ALERT critical ServiceUpAbsent since 2026-11-27T20:10Z: ServiceUpAbsent summary",
        "ALERT none BorrowCaptureMissed since 2026-11-27T20:10Z: BorrowCaptureMissed summary",
        "ALERT warning OneshotJobFailed since 2026-11-27T19:00Z: OneshotJobFailed summary",
        "ALERT warning OneshotJobFailed since 2026-11-27T20:10Z: OneshotJobFailed summary",
        "alerts: 4 of 6 firing listed",
    ]


def test_no_alert_that_matters_still_states_the_count() -> None:
    assert hs.alert_lines([_firing("DeadTupleRatioHigh")]) == ["alerts: 0 of 1 firing listed"]


def test_an_alertmanager_that_does_not_answer_is_named_never_read_as_quiet() -> None:
    (line,) = hs.firing_alert_lines("http://127.0.0.1:9")
    assert line.startswith("ALERTS UNREADABLE: http://127.0.0.1:9")


def test_a_cut_off_answer_is_unreadable_not_a_crash(monkeypatch) -> None:
    def cut(*_a, **_k):
        raise hs.HTTPException("IncompleteRead")

    monkeypatch.setattr(hs.urllib.request, "urlopen", cut)
    assert hs.firing_alert_lines()[0].startswith("ALERTS UNREADABLE")


def test_the_lead_idle_run_prints_the_alerts_and_its_exit_code_stays_the_idle_workers(
    monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.setattr(hs, "sessions", lambda *_a: ([], 0))
    monkeypatch.setattr(hs, "worktrees", lambda _root: [])
    monkeypatch.setattr(hs, "claimable_now", lambda *_a: (0, None))
    monkeypatch.setattr(hs, "WAITERS_DIR", tmp_path)
    monkeypatch.setattr(hs, "firing_alert_lines", lambda: ["ALERT critical X since t: y"])
    assert hs.main(["--lead-idle"]) == 0
    assert "ALERT critical X since t: y" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("text", "today", "expected"),
    [
        ("**Weekly triage due:** 2027-01-11.", date(2027, 1, 10), None),
        ("**Weekly triage due:** 2027-01-11.", date(2027, 1, 11), "TRIAGE DUE since 2027-01-11"),
        ("**Weekly triage due:** 2027-01-11.", date(2027, 1, 20), "TRIAGE DUE since 2027-01-11"),
        ("**Weekly triage due:** 2027-01-11.", date(2026, 12, 28), None),  # 14 days ahead
        # a date nobody can mean, or none, must not silence the line for good
        ("**Weekly triage due:** 2072-01-11.", date(2027, 1, 11), "TRIAGE DUE date unreadable"),
        ("**Weekly triage due:** 2027-02-31.", date(2027, 1, 11), "TRIAGE DUE date unreadable"),
        ("**Weekly triage due:** soon", date(2027, 1, 11), "TRIAGE DUE date unreadable"),
        ("", date(2027, 1, 11), "TRIAGE DUE date unreadable"),
    ],
)
def test_the_triage_line_fires_on_its_date_and_never_goes_quiet(
    tmp_path: Path, text: str, today: date, expected: str | None
) -> None:
    priorities = tmp_path / "PRIORITIES.md"
    priorities.write_text(f"# Todo Priorities\n\n{text}\n")
    lines = hs.triage_due_lines(priorities, today)
    assert len(lines) == (expected is not None)
    assert all(line.startswith(expected or "") for line in lines)


def test_a_missing_priorities_file_is_named(tmp_path: Path) -> None:
    (line,) = hs.triage_due_lines(tmp_path / "gone.md", date(2027, 1, 11))
    assert line.startswith("TRIAGE DUE date unreadable")


def test_the_tracked_priorities_file_carries_a_real_triage_date() -> None:
    """Read on the date it names, so the test never turns red as time passes."""
    (found,) = hs.TRIAGE_DUE.findall(
        hs.PRIORITIES_FILE.read_text()
    )  # one line, or one hides another
    due = date.fromisoformat(found)
    assert hs.triage_due_lines(hs.PRIORITIES_FILE, due)[0].startswith(f"TRIAGE DUE since {due}")


def test_a_due_triage_is_printed_once_and_leaves_the_exit_code_alone(
    monkeypatch, capsys, tmp_path: Path
) -> None:
    monkeypatch.setattr(hs, "sessions", lambda *_a: ([], 0))
    monkeypatch.setattr(hs, "worktrees", lambda _root: [])
    monkeypatch.setattr(hs, "claimable_now", lambda *_a: (0, None))
    monkeypatch.setattr(hs, "WAITERS_DIR", tmp_path)
    priorities = tmp_path / "PRIORITIES.md"
    priorities.write_text("**Weekly triage due:** 2026-01-05.\n")
    monkeypatch.setattr(hs, "PRIORITIES_FILE", priorities)
    assert hs.main(["--lead-idle"]) == 0
    assert capsys.readouterr().out.count("TRIAGE DUE") == 1

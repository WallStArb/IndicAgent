#!/usr/bin/env python3
"""Harness signals logger (todo 685; docs/foundation/harness-improvement-sop.md, step 1).

    .venv/bin/python tools/harness_signals.py                      # one snapshot (the timer runs this)
    .venv/bin/python tools/harness_signals.py --note owner_intervention "poked an idle session"
    .venv/bin/python tools/harness_signals.py --summary 7          # the retro's input, as JSON
    .venv/bin/python tools/harness_signals.py --lead-idle [--relay NAME]  # live: an idle worker; exit 1 if there is one
    .venv/bin/python tools/harness_signals.py --waiter indicagent-61 "$$" "B1d off-grid sweep"
                                                   # run INSIDE the waiter script, so $$ is the
                                                   # waiter (typed in a tool call, $$ is that
                                                   # call's shell and dies at once)

Appends one JSON line per run to logs/harness/signals.jsonl (append-only, git-ignored):
- a snapshot: every Claude Code session of this project (cwd in one of its git worktrees), from the
  records Claude Code keeps in ~/.claude/sessions/<pid>.json: name, status (`busy` working, `idle`
  waiting for input, `shell` running a shell command) and since when; gone when the process is no
  longer the recorded one. Malformed records are counted, never fatal. Then the open and stale
  todo claims (tools/todo_claims.py), and origin/main's sha with the CI checks that finished red
  (tools/ci_status.py; a cancelled check is a superseded push, not a red).
- a note: what no tool can see, written by the lead: an owner intervention or a review finding by
  class (NOTE_CLASSES, the SOP's signal list).

Each snapshot also carries `lead_idle` (null, or the idle sessions and the claimable count): 2 or
more live sessions idle while a claimable todo exists. `starved` is the same idle test with no
claimable todo (the queue is empty, which lead_idle cannot see). A session is idle when its status
is `idle` for over 20 minutes, or `shell` for over 45 minutes (retro 2026-12-04: a session whose
turn ended while background shells run reads `shell`, and the owner, not the signal, found those
sessions idle). Waiting on an event is idle (owner rule 2026-12-03: every worker holds a queue of
two or more items; lead e2 ruling 2026-12-04), so a waiter never hides a session. A waiter records
what its session waits for with `--waiter <session> <pid> <what>` (logs/harness/waiters/,
git-ignored; the record counts while that process lives, and a new record removes its session's dead
ones), and the signal names it, so the lead's next brief avoids that lane. A setsid'd chain the
session merely started is still the session's wait: the session reads `idle` and fires at 20
minutes. The built check reads local refs (the snapshot does not fetch), so a branch pushed since
the last fetch counts as claimable until a fetch: an over-fire, never a silent miss. A
todo is claimable when it is pending, marked `claimable: true`, unclaimed, has no `claimable_after:`
line (an event it waits for; the lead deletes the line when the event happens) and is not closed or
built ahead on an origin/wip branch (`todo_claims --built`); a signal that counted built or
event-gated todos fired 30 times on 2026-12-03 for work nobody could take. The summary counts those
snapshots and, from origin/main's commit messages, the `fixes <sha>` commits (and their share of
all commits in the window), so the idle and repair signals do not depend on a manual note.

`--lead-idle` is the lead's live check (retro 2026-12-20: the snapshot signals fired 99 times in a
day and both seniors sat idle for hours): one line an idle worker and exit 1 when there is one,
whatever the claimable count. A worker is a live session that is neither the owner's relay (a name
starting `/chief`, one in logs/harness/relays.txt, which the chief of staff appends at kickoff, or
one named by a repeatable `--relay <name>`: a session's name derives from its first prompt) nor the
calling lead's own session, found by walking the tool's parent pids to a live session record. The
snapshot signals keep their rule, so the summary's trend stays comparable; the summary counts as
relays the `/chief` names and the names in that file. It also prints the firing alerts, one line each but
for QUIET_ALERTS (no Alertmanager receiver delivers one, 2026-12-31). They never change the exit code, and an Alertmanager that does not answer is a line of its own.
From the date PRIORITIES.md names it prints one TRIAGE DUE line, which does not change the exit code either.

The summary pairs activity (minutes per status; idle minutes per session by the signal's rule, a
status past its idle threshold; idle minutes per covered hour over workers, a relay never counted)
with outcome (landings per day on origin/main, todos closed, P0 and P1 closed, filed-to-closed
days), CI red commits and notes, and states its coverage: the share of the window the snapshots
cover. A dead timer shows as low coverage and an old last snapshot, never as zero idle time.

Read-only on the system: no database connection, no run touched; it writes only its log, its own
service log and the refs `git fetch` updates. It stores names, statuses, counts and timestamps,
never transcript content.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import statistics
import subprocess
import sys
import urllib.request
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from datetime import UTC, date, datetime, timedelta
from http.client import HTTPException
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from tools import ci_status, todo_claims  # noqa: E402

SESSIONS_DIR = Path.home() / ".claude" / "sessions"
TIMER_UNIT = REPO_ROOT / "tools" / "systemd-user" / "indicagent-harness-signals.timer"
JOB = "harness-signals"
# The timer's cadence (OnCalendar=*:0/10 in TIMER_UNIT; a test binds the two). A snapshot's state
# holds for at most two cadences: a longer gap is the timer being off, and credits nothing.
CADENCE = timedelta(minutes=10)
HOLD = 2 * CADENCE
GIT_TIMEOUT_S = 60  # a hung fetch must not keep the oneshot active and stop the timer
# The SOP's signal list (one definition): what a lead's note may record.
NOTE_CLASSES = (
    "owner_intervention",
    "review_correctness",
    "review_rule_breach",
    "review_stale_doc",
    "review_test_gap",
)
IDLE = "idle"
SHELL = "shell"
# lead_idle (retro 2026-12-01, change 3; [initial_estimate], the owner poked the lead twice for
# this shape): at least this many sessions idle for longer than this while a claimable todo exists.
# Module constants on purpose: a harness tool, not APR-tunable pipeline behaviour.
LEAD_IDLE_SESSIONS = 2
LEAD_IDLE_AFTER = timedelta(minutes=20)
# retro 2026-12-04 [initial_estimate]: a foreground command is capped at 10 minutes, so 45 minutes in
# `shell` is background waiting, which is idle (a waiter does not change that). Replayed over
# 2026-12-03 and 12-04, 45 is the longest value that fires before the 23:50Z owner intervention
# (at 23:40Z; 60 fires after it).
SHELL_IDLE_AFTER = timedelta(minutes=45)
# One definition of the idle rule, for the snapshot signals, the live check and the summary: a status
# is idle once it has lasted this long.
IDLE_AFTER = {IDLE: LEAD_IDLE_AFTER, SHELL: SHELL_IDLE_AFTER}
# The owner's relay (a `/chief` session, lead-loop skill) is never given a lane, so it is never a
# worker: the live check and the summary's idle rate leave it out. A session's name derives from its
# first prompt, so the prefix cannot carry the rule alone: the chief of staff appends its session
# name to logs/harness/relays.txt at kickoff (the chief skill).
RELAY_PREFIX = "/chief"


def main_checkout(root: Path) -> Path:
    """The main checkout of `root`'s repository (the parent of git's common dir), so a session
    working in a worktree writes and reads the same waiter records as the timer. `root` itself
    when git cannot say."""
    try:
        common = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--path-format=absolute", "--git-common-dir"],
            check=True,
            capture_output=True,
            text=True,
            timeout=GIT_TIMEOUT_S,
        ).stdout.strip()
    except (subprocess.SubprocessError, OSError):
        return root
    return Path(common).parent if common.endswith("/.git") else root


# One git call at import, for both paths: notes and waiters written from a worktree land where the
# timer's snapshots and --summary read (68's review of 4b9f4a525).
MAIN_ROOT = main_checkout(REPO_ROOT)
LOG_PATH = MAIN_ROOT / "logs" / "harness" / "signals.jsonl"
WAITERS_DIR = MAIN_ROOT / "logs" / "harness" / "waiters"
RELAYS_FILE = MAIN_ROOT / "logs" / "harness" / "relays.txt"
# One line per skipped timer run (scripts/ops/timer_defer_if_heavy.sh): "<ISO ts> DEFER <unit> <reason>".
TIMER_DEFER_LOG = MAIN_ROOT / "logs" / "lead" / "timer_defer.log"
# chain_state (retro 2026-12-05, accepted by the lead): a chain refusing the heavy slot for this long is stalled; the
# 2026-12-05 audit collision held one idle for 3 h with no signal. The year budget is the plan's time for one year of
# the 5m tier load (2025 took 5,505 s, [initial_estimate]); a year projected or running past twice it is slow. Constants
# in this tool, not APR keys; the chain scripts are never edited.
CHAIN_STALL_AFTER = timedelta(minutes=30)
CHAIN_YEAR_BUDGET_S = 7200
CHAIN_LOG_TAIL = 400  # status lines read from the end of a chain's log
# DIMM state (lead 45, 2026-12-05): the orient step and the lead's owner summaries carry the thermal
# signal without reading the watchdog's logs. Same source the watchdog reads: the spd5118 hwmon inputs
# (millidegrees; both sensors must give a number, like dimm_max_c, so a lost sensor never reads cool).
# The last watchdog event comes from family10_dimm_temp.log, whose lines carry "watchdog STOP at <t>C",
# "watchdog CONT at <t>C", "watchdog STOP: DIMM sensors unreadable" and "ABORT watchdog killed pgid ...".
HWMON_ROOT = Path("/sys/class/hwmon")
# `--lead-idle` lists every firing alert but these, which a todo already tracks: a deny list, so a rule
# added later is seen without an edit here.
ALERTMANAGER_URL = "http://localhost:9093"
QUIET_ALERTS = {"CompressionCoverageGap": "todo 694", "DeadTupleRatioHigh": "a maintenance hint"}
# the weekly todo triage (owner 2026-12-31): the due date is tracked in PRIORITIES.md, moved by each triage
PRIORITIES_FILE = REPO_ROOT / ".planning" / "todos" / "PRIORITIES.md"
TRIAGE_DUE = re.compile(r"^\*\*Weekly triage due:\*\* (\d{4}-\d{2}-\d{2})\b", re.MULTILINE)
TRIAGE_MAX_AHEAD = timedelta(days=14)  # a date further out is a typo that would silence the line
_DIMM_TEMP_LOG = MAIN_ROOT / "logs" / "family10_dimm_temp.log"
_WATCHDOG_EVENT = re.compile(
    r"watchdog (STOP|CONT)(?:: DIMM sensors unreadable| at (\d+)C)|ABORT watchdog killed"
)
_CHAIN_SCRIPT = re.compile(r"(?:^|\s)(\S*/chain-([\w-]+)\.armed\.\d{8}T\d{6}Z\.sh)(?:\s|$)")
_CHAIN_YEAR_LOAD = re.compile(r"^year (\d{4}): load$")
_CHAIN_YEAR_END = re.compile(r"^year (\d{4}) done$")
_LOAD_SPANS = re.compile(r"spans: \{'loaded': (\d+)")
_LOAD_SUMMARY = re.compile(r"\d{4} 5m: \d+ files in (\d+)s .*bars out (\d+)")
# The marker starts a body line (SOP step 5): "fixes <sha>" mid-sentence ("review fixes <sha>")
# names a review round, not an escaped defect, and "<sha>'s neighbour" is not the sha's defect.
# One definition: tools/code_health.py imports it (todo 686 review set the anchoring).
FIXES_MARKER = re.compile(r"^fixes\s+([0-9a-f]{7,40})(?=$|[\s:;,.)])", re.IGNORECASE | re.MULTILINE)
# In the subject line the marker also follows "(", ";", ":", "," or "." or starts the subject ("todo 5: x (fixes <sha>)"),
# but not a bare word before it ("review fixes <sha>" still names a review round).
FIXES_SUBJECT_MARKER = re.compile(
    r"(?:^|[(;:,.])\s*fixes\s+([0-9a-f]{7,40})(?=$|[\s:;,.)])", re.IGNORECASE
)


def fixes_refs(message: str) -> list[str]:
    """The shas a commit message marks as repaired: a body line starting `fixes <sha>`, or the
    marker in the subject line (first line)."""
    subject = message.lstrip().split("\n", 1)[0]
    return list(
        dict.fromkeys(FIXES_MARKER.findall(message) + FIXES_SUBJECT_MARKER.findall(subject))
    )


# Check conclusions that are not a red: a pass, a superseded push, a skipped or informational job.
_NOT_RED = frozenset({"success", "cancelled", "skipped", "neutral"})
_TODO_FILE = re.compile(r"^\.planning/todos/(pending|deferred|completed)/((\d+)-[^/]+\.md)$")


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(UTC)


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        capture_output=True,
        text=True,
        timeout=GIT_TIMEOUT_S,
    ).stdout


def _proc_start(pid: int) -> str | None:
    """The process's start time in clock ticks (field 22 of /proc/<pid>/stat), None when gone."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    return stat.rsplit(")", 1)[1].split()[19]  # fields after the command name, 22nd overall


def _ppid(pid: int) -> int | None:
    """The process's parent pid (field 4 of /proc/<pid>/stat), None when gone."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    return int(stat.rsplit(")", 1)[1].split()[1])


def ancestors(pid: int, parent: Callable[[int], int | None] = _ppid) -> list[int]:
    """`pid` and each ancestor up to init: a parent that is gone, is init or 0, or repeats (a reused
    pid) ends the walk."""
    chain = [pid]
    while (up := parent(chain[-1])) is not None and up > 1 and up not in chain:
        chain.append(up)
    return chain


def worktrees(root: Path) -> list[Path]:
    """Every worktree of this repo (the main checkout first), from git."""
    listing = _git(root, "worktree", "list", "--porcelain")
    prefix = "worktree "
    return [Path(line[len(prefix) :]) for line in listing.splitlines() if line.startswith(prefix)]


def _session(record: Any, proc_start: Callable[[int], str | None]) -> dict[str, Any]:
    """One session's state; raises on a record that lacks a field the summary needs."""
    pid, name, status = record["pid"], record["name"], record["status"]
    if not (isinstance(pid, int) and isinstance(name, str) and isinstance(status, str)):
        raise TypeError("pid, name and status must be an int and two strings")
    since = record.get("statusUpdatedAt")
    return {
        "name": name,
        "pid": pid,
        "status": status,
        "status_since": (
            _iso(datetime.fromtimestamp(since / 1000, UTC))
            if isinstance(since, int | float)
            else None
        ),
        "alive": proc_start(pid) == str(record.get("procStart")),
    }


def sessions(
    sessions_dir: Path,
    project_dirs: Sequence[Path],
    proc_start: Callable[[int], str | None] = _proc_start,
) -> tuple[list[dict[str, Any]], int]:
    """(the sessions whose cwd is one of `project_dirs` or below it, the count of records that
    could not be read): a malformed record is counted, never fatal."""
    roots = [str(p) for p in project_dirs]
    found, unreadable = [], 0
    for path in sorted(sessions_dir.glob("*.json")):
        try:
            record = json.loads(path.read_text())
            cwd = str(record.get("cwd", ""))
            if not any(cwd == r or cwd.startswith(r + "/") for r in roots):
                continue
            found.append(_session(record, proc_start))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            unreadable += 1
    return found, unreadable


def claim_counts(todos_dir: Path, now: datetime) -> dict[str, int]:
    found = todo_claims.claims(todos_dir, now)
    return {"open": len(found), "stale": sum(todo_claims.is_stale(c, now) for c in found)}


def claimable_count(
    todos_dir: Path, now: datetime, built: Callable[[list[int]], set[int]] | None = None
) -> int:
    """Pending todos marked `claimable: true` that no worker holds (no claim lines), that wait for
    no event (`claimable_after:`) and that `built` does not name as closed or built ahead."""
    held = {c.todo for c in todo_claims.claims(todos_dir, now)}
    free: list[int] = []
    for path in sorted((todos_dir / "pending").glob("*.md")):
        fields = dict(todo_claims.frontmatter(path.read_text(encoding="utf-8")))
        match = todo_claims.TODO_NUMBER.match(path.name)
        if (
            match
            and fields.get("claimable", "").lower() == "true"
            and "claimable_after" not in fields
            and f"pending/{path.name}" not in held
        ):
            free.append(int(match[1]))
    done = built(free) if built is not None and free else set()
    return len([n for n in free if n not in done])


def built_numbers(repo: Path) -> Callable[[list[int]], set[int]]:
    """`built` for claimable_count: the todos closed or built ahead (todo_claims --built). Raises
    RuntimeError when git cannot answer."""
    todos_dir = repo / ".planning" / "todos"
    return lambda numbers: {b.number for b in todo_claims.built_elsewhere(todos_dir, repo, numbers)}


def claimable_now(repo: Path, now: datetime) -> tuple[int, str | None]:
    """(the claimable count, None) or, when git cannot say what is built, the count without that
    exclusion and the error: the signal may over-fire, loudly, rather than go quiet."""
    todos = repo / ".planning" / "todos"
    try:
        return claimable_count(todos, now, built_numbers(repo)), None
    except RuntimeError as error:
        return claimable_count(todos, now), str(error)[:200]


def register_waiter(
    waiters_dir: Path,
    session: str,
    pid: int,
    what: str,
    now: datetime,
    proc_start: Callable[[int], str | None] = _proc_start,
) -> Path:
    """Record that `pid` waits on an event for `session`; refuses a pid that is not running."""
    start = proc_start(pid)
    if start is None:
        raise ValueError(f"pid {pid} is not running")
    if not re.fullmatch(r"[a-z0-9-]+", session):
        raise ValueError(f"session {session!r} is not a session name")
    waiters_dir.mkdir(parents=True, exist_ok=True)
    for old in waiters_dir.glob(f"{session}.*.json"):  # prune this session's dead records
        try:
            gone = proc_start(int(json.loads(old.read_text(encoding="utf-8"))["pid"])) is None
        except (OSError, ValueError, KeyError, TypeError):
            gone = True
        if gone:
            old.unlink(missing_ok=True)
    path = waiters_dir / f"{session}.{pid}.json"
    record = {"session": session, "pid": pid, "proc_start": start, "what": what, "since": _iso(now)}
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    return path


def waiting_sessions(
    waiters_dir: Path, proc_start: Callable[[int], str | None] = _proc_start
) -> dict[str, list[str]]:
    """{session: what its live recorded waiters wait for, sorted}. A record whose process is gone
    (pid and start time), or that cannot be read, counts for nothing."""
    live: dict[str, list[str]] = {}
    for path in sorted(waiters_dir.glob("*.json")) if waiters_dir.is_dir() else []:
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            if proc_start(int(record["pid"])) == str(record["proc_start"]):
                live.setdefault(str(record["session"]), []).append(str(record["what"]))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return {session: sorted(whats) for session, whats in live.items()}


def _idle_since(s: Mapping[str, Any]) -> datetime | None:
    """When the session's status grew old enough to be idle (IDLE_AFTER); None when it never is:
    gone, of unknown age, or in a status with no threshold."""
    after = IDLE_AFTER.get(s["status"])
    if not s["alive"] or s["status_since"] is None or after is None:
        return None
    return _parse(s["status_since"]) + after


def _is_idle(s: Mapping[str, Any], now: datetime) -> bool:
    return (since := _idle_since(s)) is not None and since < now


def _long_idle(found: Sequence[Mapping[str, Any]], now: datetime) -> list[str]:
    """Live sessions idle for longer than LEAD_IDLE_AFTER, or in `shell` for longer than
    SHELL_IDLE_AFTER, sorted; a session of unknown age is not counted."""
    return sorted(s["name"] for s in found if _is_idle(s, now))


def _alert(
    idle: list[str], claimable: int, waiting: Mapping[str, list[str]] | None
) -> dict[str, Any]:
    """The firing signal: the idle sessions, the claimable count and, for an idle session with a
    live waiter, what it waits for."""
    alert: dict[str, Any] = {"idle_sessions": idle, "claimable": claimable}
    waits = {name: list((waiting or {})[name]) for name in idle if name in (waiting or {})}
    if waits:
        alert["waiting_on"] = waits
    return alert


def lead_idle(
    found: Sequence[Mapping[str, Any]],
    claimable: int,
    now: datetime,
    waiting: Mapping[str, list[str]] | None = None,
) -> dict[str, Any] | None:
    """The lead_idle signal: LEAD_IDLE_SESSIONS or more live sessions idle for longer than
    LEAD_IDLE_AFTER while a claimable todo exists."""
    idle = _long_idle(found, now)
    if claimable < 1 or len(idle) < LEAD_IDLE_SESSIONS:
        return None
    return _alert(idle, claimable, waiting)


def starved(
    found: Sequence[Mapping[str, Any]],
    claimable: int,
    now: datetime,
    waiting: Mapping[str, list[str]] | None = None,
) -> dict[str, Any] | None:
    """The starved signal (retro 2026-12-02): the same idle sessions as lead_idle but no claimable
    todo, so the queue is the problem, not the lead's assigning. lead_idle cannot see it."""
    idle = _long_idle(found, now)
    if claimable >= 1 or len(idle) < LEAD_IDLE_SESSIONS:
        return None
    return _alert(idle, 0, waiting)


def calling_session(
    sessions_dir: Path,
    pid: int,
    proc_start: Callable[[int], str | None] = _proc_start,
    parent: Callable[[int], int | None] = _ppid,
) -> int | None:
    """The pid of the session this process runs in: the nearest ancestor with a live session record
    (same pid and start time); None when no ancestor is a session."""
    for ancestor in ancestors(pid, parent):
        try:
            record = json.loads((sessions_dir / f"{ancestor}.json").read_text())
        except (OSError, ValueError):
            continue
        if (
            isinstance(record, dict)
            and record.get("pid") == ancestor
            and proc_start(ancestor) == str(record.get("procStart"))
        ):
            return ancestor
    return None


def relay_names(path: Path = RELAYS_FILE) -> list[str]:
    """The relay session names the chief of staff recorded at kickoff (the chief skill): one a line,
    append-only, in file order; a blank line or one starting with `#` counts for nothing, and a
    missing file is no relay."""
    if not path.exists():
        return []
    names: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        name = line.strip()
        if name and not name.startswith("#") and name not in names:
            names.append(name)
    return names


def is_relay(name: str, relays: Sequence[str] = ()) -> bool:
    return name.startswith(RELAY_PREFIX) or name in relays


def _is_worker(s: Mapping[str, Any], caller_pid: int | None, relays: Sequence[str] = ()) -> bool:
    return not is_relay(str(s["name"]), relays) and s["pid"] != caller_pid


def idle_workers(
    found: Sequence[Mapping[str, Any]],
    now: datetime,
    caller_pid: int | None = None,
    relays: Sequence[str] = (),
) -> list[dict[str, Any]]:
    """The live workers idle by the signal's rule (the rule of lead_idle and starved), by name. A
    worker is a session that is neither the owner's relay (a `/chief` name, or one `relays` names)
    nor the calling lead's own session."""
    return sorted(
        (s for s in found if _is_worker(s, caller_pid, relays) and _is_idle(s, now)),
        key=lambda s: s["name"],
    )


def worker_idle(
    found: Sequence[Mapping[str, Any]],
    now: datetime,
    waiting: Mapping[str, list[str]] | None = None,
    caller_pid: int | None = None,
    relays: Sequence[str] = (),
) -> dict[str, Any] | None:
    """The live check of `--lead-idle` (retro 2026-12-20, shape a): the idle workers, whatever the
    claimable count (the lead judges whether critical-path work it could do is open), each
    with what its live waiters wait for; None when no worker is idle."""
    idle = idle_workers(found, now, caller_pid, relays)
    if not idle:
        return None
    names = [s["name"] for s in idle]
    return {
        "workers": idle,
        "waiting_on": {n: list(waiting[n]) for n in names if n in (waiting or {})},
    }


def idle_worker_lines(state: Mapping[str, Any], now: datetime) -> list[str]:
    """One line an idle worker: its status and age, and what it waits on."""
    lines = []
    for session in state["workers"]:
        minutes = int((now - _parse(session["status_since"])).total_seconds() // 60)
        whats = state["waiting_on"].get(session["name"])
        lines.append(
            f"IDLE WORKER {session['name']}: {session['status']} for {minutes} min; "
            + (f"waits on {'; '.join(whats)}" if whats else "no recorded waiter")
        )
    return lines


def alert_lines(alerts: Sequence[Mapping[str, Any]]) -> list[str]:
    """One line an alert, critical first, so a new failure is always a new line; names in QUIET_ALERTS
    are only counted."""
    shown = [
        (
            alert["labels"].get("severity", "none"),
            alert["labels"]["alertname"],
            alert.get("annotations", {}).get("summary", ""),
            f"{_parse(alert['startsAt']):%Y-%m-%dT%H:%MZ}",
        )
        for alert in alerts
        if alert["labels"]["alertname"] not in QUIET_ALERTS
    ]
    shown.sort(key=lambda row: (row[0] != "critical", row[1:]))
    lines = [f"ALERT {sev} {name} since {since}: {text}" for sev, name, text, since in shown]
    return [*lines, f"alerts: {len(lines)} of {len(alerts)} firing listed"]


def firing_alert_lines(url: str | None = None) -> list[str]:
    """`alert_lines` of what Alertmanager holds now; an answer that cannot be read is said, never quiet."""
    url = url or ALERTMANAGER_URL
    query = f"{url}/api/v2/alerts?active=true&silenced=false&inhibited=false"
    try:
        with urllib.request.urlopen(query, timeout=5) as reply:  # noqa: S310 a constant local URL
            return alert_lines(json.load(reply))
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError) as error:
        return [f"ALERTS UNREADABLE: {url}: {error!r}"[:300]]


def triage_due_lines(path: Path, today: date) -> list[str]:
    """One line once the weekly todo triage is due; a date that cannot be read is said, never quiet."""
    try:
        found = TRIAGE_DUE.search(path.read_text(encoding="utf-8"))
        due = date.fromisoformat(found[1]) if found else None
    except (OSError, ValueError):
        due = None
    if due is None or due - today > TRIAGE_MAX_AHEAD:
        return [f"TRIAGE DUE date unreadable or over {TRIAGE_MAX_AHEAD.days} days ahead in {path}"]
    if today < due:
        return []
    return [
        f"TRIAGE DUE since {due}: PLANNING-SYSTEM.md, Removal rule; then move the date in {path.name}"
    ]


def _last_record(path: Path) -> dict[str, Any] | None:
    """The log's last complete line, read from its tail (the log only grows)."""
    if not path.exists():
        return None
    with path.open("rb") as handle:
        handle.seek(0, 2)
        handle.seek(max(handle.tell() - 65536, 0))
        lines = handle.read().decode("utf-8", "replace").splitlines()
    for line in reversed(lines):
        try:
            return json.loads(line)
        except ValueError:
            continue
    return None


def origin_main(
    root: Path,
    fetch_runs: Callable[[str, str], list[dict]],
    previous: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """origin/main's sha (after a fetch) and its CI: the verdict and the checks that finished red.
    A final verdict already logged for the same sha is reused, which saves the shared GitHub
    quota; an API error is recorded, not raised."""
    try:
        subprocess.run(
            ["git", "-C", str(root), "fetch", "-q", "origin"],
            check=True,
            capture_output=True,
            timeout=GIT_TIMEOUT_S,
        )
        fetched = True
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
        fetched = False
    sha = _git(root, "rev-parse", "origin/main").strip()
    known = (previous or {}).get("origin_main") or {}
    # reuse a pass, or a fail with a named red; a fail from a cancelled check alone (no red) can
    # still turn red later on the same sha, so it is read again
    settled = known.get("ci") == "pass" or (
        known.get("ci") == "fail" and known.get("failed_checks")
    )
    if known.get("sha") == sha and settled:
        return {**known, "fetch_ok": fetched}
    try:
        repo = ci_status.repo_of(_git(root, "remote", "get-url", "origin"))
        runs = fetch_runs(repo, sha)
    except (ci_status.ApiError, subprocess.SubprocessError, OSError) as error:
        return {"sha": sha, "ci": "error", "error": str(error)[:200], "fetch_ok": fetched}
    red = sorted(
        r["name"]
        for r in runs
        if r.get("status") == "completed" and r.get("conclusion") not in _NOT_RED
    )
    return {"sha": sha, "ci": ci_status.verdict(runs), "failed_checks": red, "fetch_ok": fetched}


def timer_defers(
    path: Path, now: datetime, window: timedelta = timedelta(hours=24)
) -> dict[str, int]:
    """{unit: skipped runs in the window}: a nightly the heavy-slot guard deferred is visible, not silent. A missing
    log is no skips; a line that does not parse is ignored."""
    counts: dict[str, int] = {}
    for line in path.read_text().splitlines() if path.is_file() else []:
        parts = line.split(" ", 3)
        if len(parts) < 3 or parts[1] != "DEFER":
            continue
        try:
            when = _parse(parts[0])
        except ValueError:
            continue
        if now - window <= when <= now:
            counts[parts[2]] = counts.get(parts[2], 0) + 1
    return counts


def _chain_log_times(lines: Sequence[str]) -> list[tuple[datetime, str]]:
    out = []
    for line in lines:
        head, _, rest = line.partition(" ")
        try:
            out.append((_parse(head), rest))
        except ValueError:
            continue
    return out


def _year_load_facts(state_dir: Path, year: str) -> tuple[int | None, int | None, int | None]:
    """(loaded spans, seconds, bars out) from the loader's stdout for a year: the spans line is printed at its start,
    the summary line only when the year completes."""
    try:
        text = (state_dir / f"load_{year}.out").read_text()
    except OSError:
        return None, None, None
    spans = _LOAD_SPANS.search(text)
    done = _LOAD_SUMMARY.search(text)
    return (
        int(spans.group(1)) if spans else None,
        int(done.group(1)) if done else None,
        int(done.group(2)) if done else None,
    )


def dimm_max_c(hwmon_root: Path | None = None) -> int | None:
    """The hottest spd5118 DIMM in whole degrees C, or None unless both sensors give a number (the
    watchdog's own rule, guarded_run_common.sh dimm_max_c: a lost sensor can never read as cool).
    `hwmon_root` replaces /sys/class/hwmon for tests."""
    hwmon = hwmon_root if hwmon_root is not None else HWMON_ROOT
    readings: list[int] = []
    for hwm in sorted(hwmon.glob("hwmon*")):
        try:
            if (hwm / "name").read_text().strip() != "spd5118":
                continue
            for f in hwm.glob("temp*_input"):
                text = f.read_text().strip()
                if text.isdigit():
                    readings.append(int(text))
        except OSError:
            continue
    return max(readings) // 1000 if len(readings) >= 2 else None


def last_watchdog_event(log: Path) -> dict[str, Any] | None:
    """The newest watchdog event from the DIMM temp log (read only): {"event": "stop"|"cont"|"kill",
    "at_c": int | None, "age_s": int}. None when the log is absent or holds no event."""
    try:
        lines = log.read_text(errors="ignore").splitlines()[-2000:]
    except OSError:
        return None
    for line in reversed(lines):
        m = _WATCHDOG_EVENT.search(line)
        if m is None:
            continue
        kind = "kill" if m.group(0).startswith("ABORT") else m.group(1).lower()
        ts_match = re.match(r"(\d{4}-\d{2}-\d{2}T[\d:]+Z?)", line)
        age = None
        if ts_match:
            try:
                ts = datetime.fromisoformat(ts_match.group(1).replace("Z", "+00:00"))
                age = int(abs((datetime.now(UTC) - ts).total_seconds()))
            except ValueError:
                pass
        return {"event": kind, "at_c": int(m.group(2)) if m.group(2) else None, "age_s": age}
    return None


def dimm_state(hwmon_root: Path | None = None, log: Path | None = None) -> dict[str, Any]:
    """The thermal signal for the snapshot: pure reads of sysfs and the watchdog's own temp log.
    `hwmon_root` replaces /sys/class/hwmon for tests."""
    event = last_watchdog_event(log or _DIMM_TEMP_LOG)
    return {
        "max_c": dimm_max_c(hwmon_root),
        "last_watchdog_event": event,
    }


def chain_state(name: str, script: Path, out: Path, now: datetime, root: Path) -> dict[str, Any]:
    """One armed chain's state from its status log (read only): the age of its last line, the minutes it has been
    refused the heavy slot, and for the 5m tier load a projected finish for the current year scaled from the last
    completed year (the loader prints no mid-year progress, so a projection is all there is until it does).
    """
    try:
        lines = out.read_text().splitlines()[-CHAIN_LOG_TAIL:]
    except OSError:
        lines = []
    timed = _chain_log_times(lines)
    state: dict[str, Any] = {
        "chain": name,
        "last_line_age_s": None,
        "refused_minutes": 0.0,
        "stalled": False,
    }
    if timed:
        state["last_line_age_s"] = int((now - timed[-1][0]).total_seconds())
        run = []
        for when, text in reversed(timed):
            if "host gate refused" not in text:
                break
            run.append(when)
        if run:
            state["refused_minutes"] = round((now - run[-1]).total_seconds() / 60, 1)
            state["last_refusal_age_s"] = int((now - run[0]).total_seconds())
            state["stalled"] = now - run[-1] >= CHAIN_STALL_AFTER
    found = re.search(r"^ST=(\S+)", script.read_text(), re.MULTILINE) if script.is_file() else None
    started: datetime | None = None
    year = ""
    done_years: list[str] = []
    for (
        when,
        text,
    ) in timed:  # the newest "year Y: load" with no "year Y done" after it is the load running now
        if m := _CHAIN_YEAR_LOAD.match(text):
            started, year = when, m.group(1)
        elif m := _CHAIN_YEAR_END.match(text):
            done_years.append(m.group(1))
            if m.group(1) == year:
                started = None
    if found is None or started is None or not done_years:
        return state
    state_dir = root / found.group(1)
    spans, _, _ = _year_load_facts(state_dir, year)
    prev_spans, prev_s, prev_bars = _year_load_facts(state_dir, done_years[-1])
    if not (spans and prev_spans and prev_s and prev_bars):
        return state
    projected_s = prev_s * spans / prev_spans
    elapsed_s = (now - started).total_seconds()
    state |= {
        "year": year,
        "rows_per_s": round(prev_bars / prev_s),
        "projected_finish": _iso(started + timedelta(seconds=projected_s)),
        "slow": projected_s > 2 * CHAIN_YEAR_BUDGET_S or elapsed_s > 2 * CHAIN_YEAR_BUDGET_S,
    }
    return state


def armed_chains(
    root: Path, now: datetime, procs: Mapping[int, Any] | None = None
) -> list[dict[str, Any]]:
    """chain_state for every live `bash logs/lead/chain-<name>.armed.<stamp>.sh`; its status log is chain-<name>.out
    beside the script."""
    from tools import proc

    found = []
    for p in (proc.snapshot() if procs is None else procs).values():
        words = p.cmdline.split()
        match = _CHAIN_SCRIPT.search(p.cmdline)
        if match is None or not words or Path(words[0]).name != "bash":
            continue
        script = Path(match.group(1))
        script = script if script.is_absolute() else root / script
        found.append(
            chain_state(
                match.group(2), script, script.parent / f"chain-{match.group(2)}.out", now, root
            )
            | {"pid": p.pid}
        )
    return sorted(found, key=lambda c: c["pid"])


def snapshot(
    now: datetime,
    sessions_dir: Path,
    root: Path,
    fetch_runs: Callable[[str, str], list[dict]] = ci_status.fetch_runs,
    previous: Mapping[str, Any] | None = None,
    waiters_dir: Path = WAITERS_DIR,
    defer_log: Path = TIMER_DEFER_LOG,
    chains: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    found, unreadable = sessions(sessions_dir, worktrees(root))
    todos = root / ".planning" / "todos"
    claimable, built_error = claimable_now(root, now)
    waiting = waiting_sessions(waiters_dir)
    return {
        "kind": "snapshot",
        "ts": _iso(now),
        "sessions": found,
        "sessions_unreadable": unreadable,
        "claims": claim_counts(todos, now),
        "claimable": claimable,
        "built_check_error": built_error,
        "waiting": waiting,
        "lead_idle": lead_idle(found, claimable, now, waiting),
        "starved": starved(found, claimable, now, waiting),
        "origin_main": origin_main(root, fetch_runs, previous),
        "timer_defers_24h": timer_defers(defer_log, now),
        "chain_state": list(armed_chains(root, now) if chains is None else chains),
        "dimm": dimm_state(),
    }


def note(now: datetime, note_class: str, text: str) -> dict[str, Any]:
    if note_class not in NOTE_CLASSES:
        raise ValueError(f"note class {note_class!r} is not one of {NOTE_CLASSES}")
    return {"kind": "note", "ts": _iso(now), "class": note_class, "text": text}


def append(path: Path, record: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def read_log(path: Path) -> tuple[list[dict[str, Any]], int]:
    """(the records, the count of lines that could not be parsed, such as a torn last write)."""
    if not path.exists():
        return [], 0
    records, torn = [], 0
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except ValueError:
            torn += 1
    return records, torn


# ---------------------------------------------------------------------------
# The summary (pure over the log and the git facts it is given)
# ---------------------------------------------------------------------------


def _spells(
    snapshots: Sequence[Mapping[str, Any]], start: datetime, end: datetime
) -> Iterator[tuple[Mapping[str, Any], datetime, datetime]]:
    """(snapshot, lo, hi) for the part of each snapshot's hold inside [start, end]. A snapshot's
    state holds until the next snapshot or for HOLD, whichever is first: the rest of a longer gap is
    the timer being off and covers nothing. A snapshot taken before `start` counts for its part
    inside the window."""
    ordered = sorted(snapshots, key=lambda s: s["ts"])
    for index, snap in enumerate(ordered):
        begin = _parse(snap["ts"])
        stop = begin + HOLD  # the last snapshot, or one before a gap, holds for HOLD only
        if index + 1 < len(ordered):
            stop = min(stop, _parse(ordered[index + 1]["ts"]))
        lo, hi = max(begin, start), min(stop, end)
        if hi > lo:
            yield snap, lo, hi


def credited(
    snapshots: Sequence[Mapping[str, Any]], start: datetime, end: datetime
) -> tuple[dict[str, dict[str, float]], float]:
    """({session: {status: minutes}}, covered minutes) inside [start, end], over `_spells`; a gone
    session credits nothing."""
    out: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    covered = 0.0
    for snap, lo, hi in _spells(snapshots, start, end):
        minutes = (hi - lo).total_seconds() / 60
        covered += minutes
        for session in snap["sessions"]:
            if session["alive"]:
                out[session["name"]][session["status"]] += minutes
    return {name: dict(by_status) for name, by_status in out.items()}, covered


def idle_minutes(
    snapshots: Sequence[Mapping[str, Any]], start: datetime, end: datetime
) -> dict[str, float]:
    """{session: idle minutes} inside [start, end] by the signal's own rule (retro 2026-12-20, shape
    c): the minutes at which a live session's status had lasted longer than IDLE_AFTER says for it,
    counted from the status's own start, so a spell that began before the window counts from where
    it grew old enough. A session of unknown age, or gone, is never idle."""
    out: dict[str, float] = defaultdict(float)
    for snap, lo, hi in _spells(snapshots, start, end):
        for session in snap["sessions"]:
            since = _idle_since(session)
            if since is None:
                continue
            begin = max(lo, since)
            if hi > begin:
                out[session["name"]] += (hi - begin).total_seconds() / 60
    return dict(out)


def fixes_sha_commits(
    messages: Sequence[tuple[datetime, str]], start: datetime, end: datetime
) -> int:
    """Commits in [start, end] whose message has a `fixes <sha>` marker, on a body line or in the subject (the SOP's marker for a
    commit repairing an earlier landing): the repair signal, counted from git."""
    return sum(bool(fixes_refs(t)) for when, t in messages if start <= when <= end)


def multi_idle_minutes(
    snapshots: Sequence[Mapping[str, Any]],
    start: datetime,
    end: datetime,
    relays: Sequence[str] = (),
    at_least: int = 2,
) -> float:
    """Minutes inside [start, end] during which `at_least` workers were idle at once, by
    idle_minutes' rule, while a claimable todo was open (key result K3.2, owner 2026-12-31: idle
    with nothing to do is no failure). A proxy: a snapshot records no other open work, and a
    claimable todo need not be critical path."""
    total = 0.0
    for snap, lo, hi in _spells(snapshots, start, end):
        if snap.get("claimable", 0) < 1 or snap.get("built_check_error"):
            continue
        begins = sorted(
            max(lo, since)
            for session in snap["sessions"]
            if not is_relay(session["name"], relays)
            and (since := _idle_since(session)) is not None
            and since < hi
        )
        if len(begins) >= at_least:
            total += (hi - begins[at_least - 1]).total_seconds() / 60
    return total


def summarize(
    records: Sequence[Mapping[str, Any]],
    commits: Sequence[datetime],
    closed: Sequence[Mapping[str, Any]],
    now: datetime,
    days: int,
    messages: Sequence[tuple[datetime, str]] = (),
    relays: Sequence[str] = (),
) -> dict[str, Any]:
    """The retro's input for the window [now - days, now]: activity paired with outcome, and how
    much of the window the snapshots cover. `relays` are relay names beyond the `/chief` prefix
    (`relay_names`); the idle rate counts workers only."""
    if days < 1:
        raise ValueError("a summary covers at least one day")
    start = now - timedelta(days=days)
    snaps = [r for r in records if r["kind"] == "snapshot" and _parse(r["ts"]) <= now]
    minutes, covered = credited(snaps, start, now)
    by_status: Counter[str] = Counter()
    for per_session in minutes.values():
        by_status.update(per_session)
    inside = [r for r in records if start <= _parse(r["ts"]) <= now]
    in_snaps = [r for r in inside if r["kind"] == "snapshot"]
    last = max((_parse(s["ts"]) for s in snaps), default=None)
    covered_hours = covered / 60
    reds = sorted(
        {s["origin_main"]["sha"] for s in in_snaps if s["origin_main"].get("failed_checks")}
    )
    landed = [c for c in commits if start <= c <= now]
    closed_in = [c for c in closed if start <= c["closed_at"] <= now]
    lead_days = [
        (c["closed_at"].date() - c["filed"]).days for c in closed_in if c.get("filed") is not None
    ]
    idle_by_session = idle_minutes(snaps, start, now)
    worker_idle_total = sum(m for name, m in idle_by_session.items() if not is_relay(name, relays))
    repairs = fixes_sha_commits(messages, start, now)
    return {
        "window": {"start": _iso(start), "end": _iso(now), "days": days},
        "coverage": {
            "snapshots": len(in_snaps),
            "covered_share": round(covered / (days * 24 * 60), 3),
            "last_snapshot_age_minutes": (
                round((now - last).total_seconds() / 60, 1) if last else None
            ),
            "sessions_unreadable": sum(s.get("sessions_unreadable", 0) for s in in_snaps),
        },
        "activity": {
            "minutes_by_status": {k: round(v, 1) for k, v in sorted(by_status.items())},
            # a rate needs at least one cadence of coverage: seconds of it would read as noise;
            # workers only: a relay is never given a lane, so its idle time is no signal
            "idle_minutes_per_covered_hour": (
                round(worker_idle_total / covered_hours, 2)
                if covered >= CADENCE.total_seconds() / 60
                else None
            ),
            "hours_two_or_more_idle_with_work_per_day": (
                round(multi_idle_minutes(snaps, start, now, relays) / covered * 24, 2)
                if covered >= CADENCE.total_seconds() / 60
                else None
            ),
            # every session by name, the relay included, each by the signal's rule
            "idle_minutes_by_session": {
                name: round(idle_by_session.get(name, 0.0), 1) for name in sorted(minutes)
            },
            # a snapshot whose built check failed over-counts claimable on purpose (loud live), so
            # it is counted apart and never in the headline the retro judges (68's review F1)
            "lead_idle_snapshots": sum(
                bool(s.get("lead_idle")) and not s.get("built_check_error") for s in in_snaps
            ),
            "starved_snapshots": sum(
                bool(s.get("starved")) and not s.get("built_check_error") for s in in_snaps
            ),
            "idle_signal_snapshots_unverified": sum(
                bool(s.get("lead_idle") or s.get("starved")) and bool(s.get("built_check_error"))
                for s in in_snaps
            ),
        },
        "outcome": {
            "landings": len(landed),
            "landings_per_day": round(len(landed) / days, 2),
            "todos_closed": len(closed_in),
            "p0_p1_closed": sum(c.get("priority") in ("P0", "P1") for c in closed_in),
            "filed_to_closed_days_median": statistics.median(lead_days) if lead_days else None,
            "fixes_sha_commits": repairs,
            "fixes_sha_per_commit": round(repairs / len(landed), 3) if landed else None,
        },
        "ci_red_commits": reds,
        "notes": dict(sorted(Counter(r["class"] for r in inside if r["kind"] == "note").items())),
    }


# ---------------------------------------------------------------------------
# Git facts for the summary (read-only)
# ---------------------------------------------------------------------------


def commit_messages(root: Path, since: datetime) -> list[tuple[datetime, str]]:
    """(commit time, full message) of every commit on origin/main since `since`."""
    log = _git(root, "log", "origin/main", f"--since={_iso(since)}", "--format=%x1e%cI%x1f%B")
    out = []
    for entry in log.split("\x1e")[1:]:
        when, text = entry.split("\x1f", 1)
        out.append((_parse(when), text))
    return out


def git_facts(root: Path, since: datetime) -> tuple[list[datetime], list[dict[str, Any]]]:
    """Commits on origin/main since `since`, and each todo closed there: entered completed/, or
    deleted from pending/ or deferred/ with its number filed nowhere else by the same commit (a move
    is no closure). Each carries its closing commit time, and its `filed` date and priority as the
    file last read."""
    log = _git(
        root,
        "log",
        "origin/main",
        f"--since={_iso(since)}",
        "--no-renames",
        "--format=@%H %cI",
        "--name-status",
    )
    commits: list[datetime] = []
    closed: list[dict[str, Any]] = []
    for block in ("\n" + log).split("\n@")[1:]:
        head, *lines = block.splitlines()
        sha, when = head.split(" ", 1)
        commits.append(_parse(when))
        changes = [
            (parts[0], match)
            for parts in (line.split("\t") for line in lines)
            if (match := _TODO_FILE.match(parts[-1]))
        ]
        added = {int(match[3]) for status, match in changes if status == "A"}
        for status, match in changes:
            if status == "A" and match[1] == "completed":
                rev = sha
            elif status == "D" and match[1] != "completed" and int(match[3]) not in added:
                rev = f"{sha}^"
            else:
                continue
            fields = dict(todo_claims.frontmatter(_git(root, "show", f"{rev}:{match[0]}")))
            try:
                filed = date.fromisoformat(fields.get("filed", ""))
            except ValueError:
                filed = None
            closed.append(
                {
                    "todo": match[2],
                    "closed_at": commits[-1],
                    "filed": filed,
                    "priority": fields.get("priority"),
                }
            )
    return commits, closed


def _days(value: str) -> int:
    days = int(value)
    if days < 1:
        raise argparse.ArgumentTypeError("a summary covers at least one day")
    return days


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Harness signals logger (todo 685)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--note", nargs=2, metavar=("CLASS", "TEXT"), help=f"one of {NOTE_CLASSES}")
    mode.add_argument(
        "--lead-idle",
        action="store_true",
        help="the live check: one line an idle worker, exit 1 when there is one; then the live "
        "lead_idle and starved signals, the firing alerts and a due weekly triage",
    )
    mode.add_argument("--summary", type=_days, metavar="DAYS", help="print the retro summary")
    mode.add_argument(
        "--waiter",
        nargs=3,
        metavar=("SESSION", "PID", "WHAT"),
        help="record that PID waits on an event for SESSION (counts while PID lives)",
    )
    parser.add_argument(
        "--relay",
        action="append",
        default=[],
        metavar="NAME",
        help="with --lead-idle: one more session that is never a worker; repeatable. The relays "
        "file and a `/chief` name are relays without this",
    )
    parser.add_argument("--log", type=Path, default=LOG_PATH)
    args = parser.parse_args(argv)
    now = datetime.now(UTC)
    if args.summary is not None:
        records, torn = read_log(args.log)
        commits, closed = git_facts(REPO_ROOT, now - timedelta(days=args.summary))
        since = now - timedelta(days=args.summary)
        out = summarize(
            records,
            commits,
            closed,
            now,
            args.summary,
            commit_messages(REPO_ROOT, since),
            relay_names(RELAYS_FILE),
        )
        out["coverage"]["log_lines_unreadable"] = torn
        print(json.dumps(out, indent=2))
        return 0
    if args.note is not None:
        append(args.log, note(now, *args.note))
        return 0
    if args.waiter is not None:
        session, pid, what = args.waiter
        print(register_waiter(WAITERS_DIR, session, int(pid), what, now))
        return 0
    if args.lead_idle:
        found, _ = sessions(SESSIONS_DIR, worktrees(REPO_ROOT))
        claimable, built_error = claimable_now(REPO_ROOT, now)
        if built_error:
            print(f"WARN built check failed, built todos counted as claimable: {built_error}")
        waiting = waiting_sessions(WAITERS_DIR)
        idle = worker_idle(
            found,
            now,
            waiting,
            calling_session(SESSIONS_DIR, os.getpid()),
            [*relay_names(RELAYS_FILE), *args.relay],
        )
        for line in idle_worker_lines(idle, now) if idle else ["idle workers: none"]:
            print(line)
        states = {
            "lead_idle": lead_idle(found, claimable, now, waiting),
            "starved": starved(found, claimable, now, waiting),
        }
        for name, state in states.items():
            print(f"{name}: {json.dumps(state)}" if state else f"{name}: no")
        for line in [*firing_alert_lines(), *triage_due_lines(PRIORITIES_FILE, now.date())]:
            print(line)
        return int(idle is not None)
    return snapshot_job(args.log, now, SESSIONS_DIR)


def snapshot_job(log_path: Path, now: datetime, sessions_dir: Path) -> int:
    """One snapshot, with the oneshot's job_completed_total and structlog line."""
    import structlog

    from src.core.service_utils import setup_service_logging
    from src.observability.metrics import JOB_COMPLETED_TOTAL, flush_and_shutdown_metrics
    from src.observability.otel import OTelInitError, init_otel_providers

    setup_service_logging(str(REPO_ROOT / "logs" / "harness_signals.log"))
    logger = structlog.get_logger("harness_signals")
    try:
        init_otel_providers(service_name=JOB)
    except OTelInitError as error:
        logger.warning("harness_signals.otel_init_failed", error=str(error))
    status = "success"
    try:
        record = snapshot(now, sessions_dir, REPO_ROOT, previous=_last_record(log_path))
        append(log_path, record)
        if record["lead_idle"]:
            logger.warning("harness_signals.lead_idle", **record["lead_idle"])
        if record["starved"]:
            logger.warning("harness_signals.starved", **record["starved"])
        for chain in record["chain_state"]:
            if chain["stalled"] or chain.get("slow"):
                logger.warning("harness_signals.chain_stalled", **chain)
        logger.info(
            "harness_signals.snapshot",
            sessions=len(record["sessions"]),
            unreadable=record["sessions_unreadable"],
            ci=record["origin_main"]["ci"],
        )
    except Exception as error:
        status = "failure"
        logger.error("harness_signals.fatal_error", error=str(error))
        raise
    finally:
        JOB_COMPLETED_TOTAL.add(1, {"job": JOB, "status": status})
        flush_and_shutdown_metrics()
    return 0


if __name__ == "__main__":
    sys.exit(main())

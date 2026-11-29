#!/usr/bin/env python3
"""Code health report (todo 686): the code loop's signals in one place, read-only, no database.

The harness improvement SOP (docs/foundation/harness-improvement-sop.md, "The code loop") drives
refinement by measured hotspots and recurring defects. This report gives them:

- Hotspots: per file under src/, services/, scripts/ and tools/ over the last N days, the churn
  (commits touching the file), the escaped defects attributed to it and its current lines, ranked
  by score = churn x (1 + escaped) x ln(lines). Escaped defects come from fixing commits with a body
  line that starts `fixes <sha>` (SOP step 5); each counts against the files the ORIGINAL sha touched, the landing that let
  the defect through, never the files the fix touched. Two kinds of commit are not churn: a pure
  rename (git's rename detection, no line changed), and a sweep that touches more than --sweep
  files at once (a reformat or mass rename), which is reported as a count instead.
- Ratchets: the size of every baseline that may only shrink (.mypy-baseline.txt,
  tools/vulture_whitelist.py, tools/glossary_baseline.json, tools/duplicate_test_allowlist.txt,
  the complexity census's TEMPORARY allow-list entries), plus skipped tests and unit-suite wall
  time from the last tools/gate.py run when one is recorded (omitted otherwise, never guessed).
  tests/unit/test_code_health_ratchets.py holds each baseline at its committed number.
- Escaped defects: every `fixes <sha>` pair in the window with its days to escape.

Usage:
  .venv/bin/python tools/code_health.py                  # table on stdout
  .venv/bin/python tools/code_health.py --days 180 --top 20
  .venv/bin/python tools/code_health.py --jsonl          # also append one record to
                                                         # logs/harness/code_health.jsonl
Logs are the primary checkout's (tools/gate.py writes its runs there), so a run from a worktree
reads the same gate figures and appends where todo 685's signals live. The only write is that
append, and only under logs/harness/.

Known limits, disclosed rather than corrected: renames are followed only inside the window (an
original fixed long after a move outside it keeps its old path); a re-landed duplicate patch counts
twice (28 of 3,820 commits on 2026-11-29, one branch, no top-15 file); skipped tests and unit wall
time are report-only, never held by a test, and the skip count depends on which checkout the gate
ran in. The window is the checked-out HEAD's history (harness_signals reads origin/main): run it
on a checkout at origin/main for the landed truth.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:  # run as a script: import the census beside it
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ops.ops_complexity_census import ALLOW_LIST_GLOBS, temporary_entries  # noqa: E402
from tools.gate import main_checkout  # noqa: E402
from tools.harness_signals import append  # noqa: E402

SCOPE = ("src/", "services/", "scripts/", "tools/")
# The ratchet files are data the code loop measures, not code it refactors: never hotspots.
RATCHET_FILES = frozenset(
    {
        ".mypy-baseline.txt",
        "tools/vulture_whitelist.py",
        "tools/glossary_baseline.json",
        "tools/duplicate_test_allowlist.txt",
    }
)
# The marker starts a body line (SOP step 5): "fixes <sha>" mid-sentence ("review fixes <sha>")
# names a review round, not an escaped defect, and "<sha>'s neighbour" is not the sha's defect.
_FIXES = re.compile(r"^fixes\s+([0-9a-f]{7,40})(?=$|[\s:;,.)])", re.IGNORECASE | re.MULTILINE)
_SKIPPED = re.compile(r"^SKIPPED \[(\d+)\]", re.MULTILINE)
_COMMIT = "\x1e"  # separates commits in the git log stream
_FIELD = "\x1f"  # separates a commit's header fields
_HARNESS_LOG = Path("harness/code_health.jsonl")  # under logs/, beside todo 685's signals


# ---------------------------------------------------------------------------------------------
# git history


@dataclass(frozen=True)
class Commit:
    sha: str
    epoch: int
    body: str
    files: tuple[str, ...]  # files whose lines changed (a pure rename is not listed)
    renames: tuple[tuple[str, str], ...] = ()  # (old, new) for every rename in the commit


def parse_log(stream: str) -> list[Commit]:
    """Commits from `git log --format=<RS>%H<US>%ct<US>%B<US> --numstat -M`. A numstat line of a
    pure rename (0 added and 0 deleted, or `-` for a binary file, `old => new`) changed no line
    and is not a touch; every rename is kept so earlier churn can follow the file."""
    commits = []
    for chunk in stream.split(_COMMIT)[1:]:
        sha, epoch, body, numstat = chunk.split(_FIELD, 3)
        files, renames = [], []
        for line in numstat.strip().splitlines():
            added, deleted, path = line.split("\t", 2)
            if "=>" in path:
                renames.append((_renamed_from(path), _renamed_to(path)))
                if added == deleted and added in ("0", "-"):
                    continue
            files.append(_renamed_to(path))
        commits.append(Commit(sha, int(epoch), body.strip(), tuple(files), tuple(renames)))
    return commits


def _renamed(path: str, side: int) -> str:
    """One side (0 old, 1 new) of a numstat rename (`a/{b => c}/d` or `old => new`)."""
    if "{" in path:
        head, rest = path.split("{", 1)
        inner, tail = rest.split("}", 1)
        return (head + inner.split("=>")[side].strip() + tail).replace("//", "/")
    return path.split("=>")[side].strip()


def _renamed_from(path: str) -> str:
    return _renamed(path, 0)


def _renamed_to(path: str) -> str:
    """The new path of a numstat rename; a plain path as is."""
    return _renamed(path, 1) if "=>" in path else path


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        cwd=repo,
        check=True,
        capture_output=True,
        text=True,
    ).stdout


def read_log(repo: Path, days: int) -> list[Commit]:
    fmt = f"--format={_COMMIT}%H{_FIELD}%ct{_FIELD}%B{_FIELD}"
    return parse_log(
        _git(repo, "log", "--no-merges", "-M", f"--since={days}.days", fmt, "--numstat")
    )


def read_commit(repo: Path, sha: str) -> Commit | None:
    """One commit by any unambiguous prefix, or None when the sha does not resolve."""
    try:
        full = _git(repo, "rev-parse", "--verify", "--quiet", f"{sha}^{{commit}}").strip()
    except subprocess.CalledProcessError:
        return None
    fmt = f"--format={_COMMIT}%H{_FIELD}%ct{_FIELD}%B{_FIELD}"
    commits = parse_log(_git(repo, "show", "-M", fmt, "--numstat", full))
    return commits[0] if commits else None


# ---------------------------------------------------------------------------------------------
# escaped defects and hotspots


@dataclass(frozen=True)
class EscapedDefect:
    fix: str
    original: str
    days_to_escape: float | None  # None when the original sha does not resolve
    files: tuple[str, ...]  # in-scope files the original touched


def escaped_defects(commits: Sequence[Commit], lookup) -> list[EscapedDefect]:
    """Every `fixes <sha>` in a window commit's body, attributed to the original's files.
    `lookup(sha)` returns the original Commit or None (a sha that no longer resolves is listed,
    with no files and no age, rather than dropped)."""
    found = []
    for commit in commits:
        for ref in dict.fromkeys(_FIXES.findall(commit.body)):  # one count per original per fix
            original = lookup(ref)
            if original is None:
                # An all-letter hex word ("fixes defaced") is prose, not a sha; a sha with a
                # digit that no longer resolves is listed with no files and no age.
                if any(ch.isdigit() for ch in ref):
                    found.append(EscapedDefect(commit.sha, ref, None, ()))
                continue
            found.append(
                EscapedDefect(
                    commit.sha,
                    original.sha,
                    round((commit.epoch - original.epoch) / 86400, 1),
                    tuple(f for f in original.files if f.startswith(SCOPE)),
                )
            )
    return found


@dataclass
class Hotspot:
    path: str
    churn: int
    escaped: int
    lines: int
    score: float = field(init=False)

    def __post_init__(self) -> None:
        self.score = round(self.churn * (1 + self.escaped) * math.log(max(self.lines, 1)), 1)


def hotspots(
    commits: Sequence[Commit],
    defects: Iterable[EscapedDefect],
    line_counts: Mapping[str, int],
    sweep: int,
) -> tuple[list[Hotspot], int]:
    """Ranked hotspots over files that exist now (`line_counts`), and the number of sweep commits
    left out of churn (more than `sweep` in-scope files changed at once). `commits` are newest
    first, as git log gives them, so every earlier path is followed through the window's renames to
    the file it is today. An escaped defect whose original was itself a sweep is listed but not
    spread over its files."""
    current: dict[str, str] = {}  # old path -> the path it was renamed to (newer commits first)

    def today(path: str) -> str:
        seen = set()
        while path in current and path not in seen:
            seen.add(path)
            path = current[path]
        return path

    # A defect's files map only through renames newer than its original: resolved when the walk
    # reaches the original (if it is in the window), else through every window rename after.
    pending = {d.original: d for d in defects if len(d.files) <= sweep}
    defect_files: dict[str, set[str]] = {}
    churn: Counter[str] = Counter()
    sweeps = 0
    for commit in commits:
        if commit.sha in pending:
            defect_files[commit.sha] = {today(f) for f in pending[commit.sha].files}
        touched = {today(f) for f in commit.files}
        for old, new in commit.renames:
            current[old] = today(new)
        touched = [f for f in touched if f.startswith(SCOPE) and f not in RATCHET_FILES]
        if len(touched) > sweep:
            sweeps += 1
            continue
        churn.update(touched)
    escaped: Counter[str] = Counter()
    for d in defects:
        if d.original in pending:  # one count per fix, on the files as they are today
            files = defect_files.get(d.original) or {today(f) for f in d.files}
            escaped.update(f for f in files if f not in RATCHET_FILES)
    ranked = [
        Hotspot(path, churn[path], escaped[path], line_counts[path])
        for path in set(churn) | set(escaped)
        if path in line_counts
    ]
    ranked.sort(key=lambda h: (-h.score, -h.escaped, -h.churn, h.path))
    return ranked, sweeps


def line_counts(repo: Path) -> dict[str, int]:
    """Lines of every tracked in-scope file that exists now."""
    counts = {}
    for path in _git(repo, "ls-files", *SCOPE).splitlines():
        file = repo / path
        if file.is_file():
            with file.open("rb") as handle:
                counts[path] = sum(1 for _ in handle)
    return counts


# ---------------------------------------------------------------------------------------------
# ratchets


def _entries(text: str) -> int:
    """Non-blank lines that are not comments."""
    return sum(
        1 for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")
    )


def ratchets(repo: Path) -> dict[str, int]:
    """The size of every baseline that may only shrink, measured the same way the no-growth test
    measures it (tests/unit/test_code_health_ratchets.py)."""
    glossary = json.loads((repo / "tools/glossary_baseline.json").read_text())["counts"]
    allow_lists = {
        str(path.relative_to(repo)): path.read_text()
        for pattern in ALLOW_LIST_GLOBS
        for path in sorted((repo / "tests/unit").glob(pattern))
    }
    return {
        "mypy_baseline": _entries((repo / ".mypy-baseline.txt").read_text()),
        "vulture_whitelist": _entries((repo / "tools/vulture_whitelist.py").read_text()),
        "glossary_baseline": sum(sum(terms.values()) for terms in glossary.values()),
        "duplicate_test_allowlist": _entries(
            (repo / "tools/duplicate_test_allowlist.txt").read_text()
        ),
        "temporary_allow_list_entries": len(temporary_entries(allow_lists)),
    }


def last_gate_run(logs: Path) -> dict[str, float | int | str] | None:
    """Unit-suite wall time and skipped tests from the newest tools/gate.py record whose unit
    step ran; None when no such record exists."""
    for record in sorted(logs.glob("gate/*/result.json"), reverse=True):
        result = json.loads(record.read_text())
        unit = next((r for r in result.get("results", []) if r.get("step") == "unit"), None)
        if unit is None or not unit.get("ok"):
            continue
        log = Path(unit["log"])
        found = {"gate_run": record.parent.name, "unit_seconds": unit["seconds"]}
        if log.is_file():
            found["skipped_tests"] = sum(int(n) for n in _SKIPPED.findall(log.read_text()))
        return found
    return None


# ---------------------------------------------------------------------------------------------
# report


def build_report(repo: Path, logs: Path, days: int, top: int, sweep: int) -> dict:
    commits = read_log(repo, days)
    cache: dict[str, Commit | None] = {}

    def lookup(sha: str) -> Commit | None:
        if sha not in cache:
            cache[sha] = read_commit(repo, sha)
        return cache[sha]

    defects = escaped_defects(commits, lookup)
    ranked, sweeps = hotspots(commits, defects, line_counts(repo), sweep)
    return {
        "kind": "code_health",
        "ts": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "head": _git(repo, "rev-parse", "HEAD").strip(),
        "window_days": days,
        "commits": len(commits),
        "sweeps_excluded": sweeps,
        "ratchets": ratchets(repo),
        "gate": last_gate_run(logs),
        "hotspots": [asdict(h) for h in ranked[:top]],
        "escaped_defects": [{**asdict(d), "files": list(d.files)} for d in defects],
    }


def render(report: Mapping) -> str:
    out = [
        f"code health at {report['head'][:9]}: {report['commits']} commits in {report['window_days']} "
        f"days, {report['sweeps_excluded']} sweep commits left out of churn",
        "",
        "ratchets (may only shrink)",
    ]
    out += [f"  {name:<30} {size:>7}" for name, size in report["ratchets"].items()]
    gate = report["gate"]
    if gate:
        out += [f"  {name:<30} {value:>7}" for name, value in gate.items() if name != "gate_run"]
        out.append(f"  (unit figures from gate run {gate['gate_run']})")
    else:
        out.append("  unit wall time and skipped tests: no gate run recorded")
    out += ["", "hotspots (score = churn x (1 + escaped) x ln(lines))"]
    out.append(f"  {'score':>8} {'churn':>5} {'esc':>3} {'lines':>6}  path")
    out += [
        f"  {h['score']:>8} {h['churn']:>5} {h['escaped']:>3} {h['lines']:>6}  {h['path']}"
        for h in report["hotspots"]
    ]
    defects = report["escaped_defects"]
    out += ["", f"escaped defects ({len(defects)})"]
    for d in defects:
        age = "unresolved" if d["days_to_escape"] is None else f"{d['days_to_escape']} days"
        out.append(
            f"  {d['fix'][:9]} fixes {d['original'][:9]} after {age}: {', '.join(d['files']) or '-'}"
        )
    return "\n".join(out) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--days", type=int, default=90, help="history window (default 90)")
    parser.add_argument("--top", type=int, default=15, help="hotspots listed (default 15)")
    parser.add_argument(
        "--sweep",
        type=int,
        default=40,
        help="a commit changing more in-scope files is a sweep (default 40)",
    )
    parser.add_argument(
        "--repo", type=Path, default=REPO_ROOT, help="repository (default this one)"
    )
    parser.add_argument(
        "--logs",
        type=Path,
        default=None,
        help="logs dir (default the primary checkout's logs/, where gate runs and signals live)",
    )
    parser.add_argument(
        "--jsonl", action="store_true", help=f"append the record to logs/{_HARNESS_LOG}"
    )
    args = parser.parse_args(argv)
    logs = args.logs or main_checkout(args.repo) / "logs"
    report = build_report(args.repo, logs, args.days, args.top, args.sweep)
    sys.stdout.write(render(report))
    if args.jsonl:  # the report's only write
        append(logs / _HARNESS_LOG, report)
        print(f"appended to {logs / _HARNESS_LOG}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
